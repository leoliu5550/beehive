# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Two-way sync of work items with GitLab issues.

Every linked pair remembers what each side held after its last sync. A field that
differs from its own side's past was edited there, and is written to the other side;
when both were edited, the side edited last wins. Running it again changes nothing,
so it does not matter how often, or from where, a pair is synced.
"""

# Python imports
import json
import logging
import mimetypes
import re
import uuid
from contextlib import contextmanager
from datetime import timedelta
from urllib.parse import unquote

# Django imports
from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.html import escape, strip_tags

# Third party imports
from bs4 import BeautifulSoup

# Module imports
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.bgtasks.issue_description_version_task import issue_description_version_task
from beehive.db.models import (
    FileAsset,
    GitlabAttachmentSync,
    GitlabCommentSync,
    GitlabIssueSwitch,
    GitlabIssueSync,
    GitlabProjectSync,
    Issue,
    IssueAssignee,
    IssueComment,
    IssueDescriptionVersion,
    IssueLabel,
    Label,
    Module,
    ModuleIssue,
    ProjectMember,
    User,
)
from beehive.db.models.project import ROLE
from beehive.license.utils.encryption import decrypt_data
from beehive.utils.gitlab.client import GitlabClient, GitlabError, GitlabUnsupported
from beehive.utils.gitlab.common import (
    APP_NAME,
    APP_NAMES,
    EXTERNAL_SOURCE,
    FATAL,
    FORMER_APP_NAME,
    SwitchedOff,
    collect_errors,
)
from beehive.utils.gitlab.extras import ExtrasMixin
from beehive.utils.gitlab.labels import ROUTING_PREFIX, LabelsMixin
from beehive.utils.gitlab.markdown import (
    html_to_markdown,
    is_same_content,
    keep_source,
    markdown_to_html,
    upload_markdown_path,
)
from beehive.utils.gitlab.states import StatesMixin

logger = logging.getLogger("beehive.worker")

IMAGE_TYPES = ("image/png", "image/jpeg", "image/gif", "image/webp")

# GitLab leaves an issue's updated_at alone when it was already updated within the last minute, so
# a comment made then does not show. An issue is read again until this long after its last update.
SETTLED_AFTER = timedelta(minutes=2)
# How far the list of changed issues reaches back, to still hold those
OVERLAP = timedelta(minutes=3)
# A work item is saved before its labels, one of which says where it goes. The push that follows a
# change waits for them on its own; the poll leaves alone what is newer than this.
QUIET_PERIOD = timedelta(seconds=10)

# Who wrote a comment, when it had to be posted by the bot
NOTE_AUTHOR = re.compile(rf"\A\*\*[^\n]*\*\* \({APP_NAMES}\)\n\n")
COMMENT_AUTHOR = re.compile(r"\A<p[^>]*><strong[^>]*>[^<]*</strong> \(GitLab\)</p>")

# GitLab's types of work items that are not issues, but behave like them
ISSUE_TYPES = ("issue", "incident", "task")


def routing_label(gitlab_project):
    return f"{ROUTING_PREFIX}{gitlab_project['path_with_namespace']}"[:255]


def former_note_body(body):
    """How a comment's note was written before the app was named Beehive"""
    signature, newline, text = body.partition("\n")
    if signature.endswith(f" ({APP_NAME})"):
        signature = f"{signature.removesuffix(f'({APP_NAME})')}({FORMER_APP_NAME})"
    return f"{signature}{newline}{text}"


def describe_error(error):
    # Other messages may hold anything, and project members can read these
    return str(error) if isinstance(error, GitlabError) else f"Unexpected error ({type(error).__name__})"


class GitlabSyncer(LabelsMixin, StatesMixin, ExtrasMixin):
    def __init__(self, project_sync, before_request=None):
        self.sync = project_sync
        self.project = project_sync.project
        self.connection = project_sync.connection
        self._renew_lock = before_request
        # Work items that are being synced, which ends when one is switched off
        self._syncing = []
        self.client = GitlabClient(self.connection.url, decrypt_data(self.connection.token), self._before_request)
        self.bot_id = self.connection.actor_id
        self._projects = None
        self._users = {}
        self._milestones = {}
        self._label_rows = None
        # {(project id, label id): label or None}, as GitLab gave them
        self._usable_labels = {}
        self._are_labels_changed = False
        # {(owner type, owner id): how far down it is}
        self._depths = {}
        # Of single labels, for the run to report
        self._label_errors = []
        self._are_labels_read = False
        self._states = None
        # Rows of notes that were never posted, so that there is no point in looking for them
        self._new_state_notes = set()
        # Issues whose parent was not in Beehive when they were synced
        self._orphans = []
        self._unsupported = None
        # Nothing GitLab said in this sync is older than this
        self._reading_since = timezone.now()

    # ---- Work items that are switched off meanwhile

    def _before_request(self):
        if self._renew_lock:
            self._renew_lock()
        self._check_switches()

    def _check_switches(self):
        """
        Raises SwitchedOff if what is being synced was switched off since. Checked before every request, and before
        anything is written in Beehive after one: a sync can take minutes, and must not write to it after that.
        """
        if self._syncing:
            off = self._switched_off().filter(issue__in=self._syncing).values_list("issue_id", flat=True).first()
            if off:
                raise SwitchedOff(off)

    @contextmanager
    def _while_on(self, issue_id):
        """
        Sync a work item for as long as it is switched on. Where that ends does not matter: like after a failure, the
        next sync carries on from what is linked by then.
        """
        self._syncing.append(issue_id)
        try:
            yield
        except SwitchedOff as e:
            if e.issue_id != issue_id or issue_id in self._syncing[:-1]:
                raise
        finally:
            self._syncing.pop()

    def _is_resumed(self, link):
        """Whether it was switched on again after its last sync"""
        return GitlabIssueSwitch.objects.filter(
            issue=link.issue_id, is_enabled=True, changed_at__gt=link.synced_at
        ).exists()

    # ---- Lookups

    def _source_path(self):
        if self.sync.source_type == GitlabProjectSync.SourceType.GROUP:
            # It may have been renamed
            return self.client.source("group", self.sync.source_id)["full_path"]
        if self.sync.source_id in self.projects:
            return self.projects[self.sync.source_id]["path_with_namespace"]
        return self.sync.source_path

    @property
    def projects(self):
        """{gitlab project id: project}, of the projects in the mapping"""
        if self._projects is None:
            found = self.client.projects(self.sync.source_type, self.sync.source_id)
            self._projects = {project["id"]: project for project in found}
        return self._projects

    def users(self, gitlab_project_id):
        """{plane user id: gitlab user}, of those who are members of both projects"""
        if gitlab_project_id not in self._users:
            gitlab_users = self.client.members(gitlab_project_id)
            by_email = {user["public_email"].lower(): user for user in gitlab_users if user.get("public_email")}
            by_username = {user["username"].lower(): user for user in gitlab_users}
            members = [
                (str(user_id), (email or "").lower())
                for user_id, email in ProjectMember.objects.filter(
                    project=self.project, is_active=True, member__is_bot=False
                )
                .order_by("created_at")
                .values_list("member_id", "member__email")
            ]
            found = {}
            taken = set()
            # The address says more than the name, so everyone's address goes first
            for known, key in ((by_email, lambda email: email), (by_username, lambda email: email.split("@")[0])):
                for user_id, email in members:
                    match = known.get(key(email))
                    if match and user_id not in found and match["id"] not in taken:
                        found[user_id] = match
                        taken.add(match["id"])
            self._users[gitlab_project_id] = found
        return self._users[gitlab_project_id]

    def _plane_user_id(self, gitlab_project_id, gitlab_user):
        gitlab_id = (gitlab_user or {}).get("id")
        users = self.users(gitlab_project_id)
        return next((user_id for user_id, user in users.items() if user["id"] == gitlab_id), None)

    def _milestone_id(self, gitlab_project_id, title):
        if gitlab_project_id not in self._milestones:
            self._milestones[gitlab_project_id] = {
                milestone["title"]: milestone["id"] for milestone in self.client.milestones(gitlab_project_id)
            }
        known = self._milestones[gitlab_project_id]
        if title not in known:
            module = Module.objects.filter(project=self.project, name=title).first()
            data = {"title": title}
            if module and module.start_date:
                data["start_date"] = module.start_date.isoformat()
            if module and module.target_date:
                data["due_date"] = module.target_date.isoformat()
            known[title] = self.client.create_milestone(gitlab_project_id, data)["id"]
        return known[title]

    # ---- What each side holds. Values are plain JSON, so they compare equal to a stored snapshot.

    def plane_values(self, issue, gitlab_milestone=None):
        assignees = IssueAssignee.objects.filter(issue=issue).order_by("created_at", "id")
        modules = ModuleIssue.objects.filter(issue=issue, module__deleted_at__isnull=True)
        titles = list(modules.order_by("created_at", "id").values_list("module__name", flat=True))
        # A work item can be in many modules, an issue in one milestone: that one, as long as it is there
        kept = (gitlab_milestone or "")[:255]
        return {
            "title": issue.name,
            "description": issue.description_html,
            "state": str(issue.state_id) if issue.state_id else "",
            "due_date": issue.target_date.isoformat() if issue.target_date else None,
            "labels": self._plane_label_ids(issue),
            "assignees": [str(user_id) for user_id in assignees.values_list("assignee_id", flat=True)],
            "milestone": kept if kept in titles else next(iter(titles), None),
        }

    @staticmethod
    def gitlab_values(gitlab_issue):
        """The answer to a change only names the labels, and is not good for those"""
        labels = [label for label in gitlab_issue.get("labels") or [] if isinstance(label, dict)]
        return {
            "title": gitlab_issue["title"],
            "description": gitlab_issue.get("description") or "",
            "state": gitlab_issue["state"],
            "due_date": gitlab_issue.get("due_date"),
            "labels": sorted(label["id"] for label in labels if not label["name"].startswith(ROUTING_PREFIX)),
            "assignees": [user["id"] for user in gitlab_issue.get("assignees") or []],
            "milestone": (gitlab_issue.get("milestone") or {}).get("title"),
        }

    # ---- Files in descriptions and comments

    def _import_upload(self, gitlab_project_id, issue, entity_type):
        def import_upload(secret, filename):
            content_type = mimetypes.guess_type(filename)[0]
            external_id = f"{gitlab_project_id}/{secret}/{filename}"
            if content_type not in IMAGE_TYPES or len(external_id) > 255:
                return None
            known = FileAsset.objects.filter(
                Q(issue=issue) | Q(issue__isnull=True),
                project=self.project,
                external_source=EXTERNAL_SOURCE,
                external_id=external_id,
            ).first()
            if known:
                return known.id
            try:
                content = self.client.download_upload(gitlab_project_id, secret, filename)
            except FATAL:
                raise
            except GitlabError as e:
                # GitLab before 17.4 cannot serve uploads to a token; the link to GitLab is kept
                logger.warning(f"GitLab sync: image not imported: {e}")
                return None
            if len(content) > settings.FILE_SIZE_LIMIT:
                return None
            return self._store_asset(issue, entity_type, filename, content_type, content, external_id).id

        return import_upload

    def _upload_asset(self, gitlab_project_id):
        def upload_asset(asset_id):
            try:
                asset = FileAsset.objects.filter(pk=uuid.UUID(asset_id), project=self.project).first()
            except ValueError:
                return None
            if asset is None or asset.size > settings.FILE_SIZE_LIMIT:
                return None
            # An image that is already in this GitLab project goes back as the same file
            if asset.external_source == EXTERNAL_SOURCE and asset.external_id:
                owner, _, path = asset.external_id.partition("/")
                if owner == str(gitlab_project_id):
                    return upload_markdown_path(path)
            content = self._read_asset(asset)
            if content is None:
                return None
            uploaded = self.client.upload(
                gitlab_project_id,
                asset.attributes.get("name") or "file",
                content,
                asset.attributes.get("type") or "application/octet-stream",
            )
            path = unquote(uploaded["url"].removeprefix("/uploads/"))
            external_id = f"{gitlab_project_id}/{path}"
            if not asset.external_source and len(external_id) <= 255:
                FileAsset.objects.filter(pk=asset.pk).update(external_source=EXTERNAL_SOURCE, external_id=external_id)
            return upload_markdown_path(path)

        return upload_asset

    def _to_html(self, markdown, gitlab_project_id, issue, entity_type):
        """issue is None for one yet to be created; see _bind_images"""
        return markdown_to_html(
            markdown,
            import_upload=self._import_upload(gitlab_project_id, issue, entity_type),
            project_url=self._project_url(gitlab_project_id),
        )

    def _project_url(self, gitlab_project_id):
        return (self.projects.get(gitlab_project_id) or {}).get("web_url", "")

    def _bind_images(self, issue):
        """Give a new work item the images imported before it existed"""
        images = BeautifulSoup(issue.description_html, "html.parser").find_all("image-component")
        FileAsset.objects.filter(
            pk__in=[image["src"] for image in images],
            project=self.project,
            external_source=EXTERNAL_SOURCE,
            issue__isnull=True,
        ).update(issue=issue)

    def _to_markdown(self, html, gitlab_project_id):
        def mention(user_id):
            gitlab_user = self.users(gitlab_project_id).get(user_id)
            if gitlab_user:
                return f"@{gitlab_user['username']}"
            # Without the @, which would address whoever has that name in GitLab
            try:
                name = User.objects.filter(pk=uuid.UUID(user_id)).values_list("display_name", flat=True).first()
            except ValueError:
                return None
            return (name or "").replace("@", " ").strip()

        return html_to_markdown(
            html,
            upload_asset=self._upload_asset(gitlab_project_id),
            mention=mention,
            project_url=self._project_url(gitlab_project_id),
        )

    # ---- Writing to GitLab

    def _gitlab_payload(self, values, gitlab_project_id, old_values, gitlab_issue):
        """values are the fields to write; old_values is what Beehive held at the last sync"""
        payload = {}
        if "title" in values:
            payload["title"] = values["title"]
        if "description" in values:
            payload["description"] = keep_source(
                gitlab_issue.get("description"),
                self._to_markdown(values["description"], gitlab_project_id),
                self._project_url(gitlab_project_id),
            )
        if "due_date" in values:
            payload["due_date"] = values["due_date"] or ""
        if "assignees" in values:
            payload["assignee_ids"] = self._gitlab_assignees(
                values["assignees"],
                old_values.get("assignees", []),
                [user["id"] for user in gitlab_issue.get("assignees") or []],
                gitlab_project_id,
            ) or [0]
        if "milestone" in values:
            title = values["milestone"]
            payload["milestone_id"] = self._milestone_id(gitlab_project_id, title) if title else 0
        return payload

    def _gitlab_assignees(self, new, old, current, gitlab_project_id):
        """
        Apply what changed in Beehive to GitLab's assignees, so that people unknown to Beehive stay.
        GitLab Free takes only the first one, hence the order.
        """
        ids = {user_id: user["id"] for user_id, user in self.users(gitlab_project_id).items()}
        added = [ids[user_id] for user_id in new if user_id in ids and user_id not in old]
        removed = {ids[user_id] for user_id in old if user_id in ids and user_id not in new}
        stay = [gitlab_id for gitlab_id in current if gitlab_id not in removed]
        others = [ids[user_id] for user_id in new if user_id in ids]
        return list(dict.fromkeys(added + stay + others))

    def _target_project_id(self, issue):
        """The project a new work item goes to: its routing label, or else the default"""
        chosen = set(
            IssueLabel.objects.filter(issue=issue, label__name__startswith=ROUTING_PREFIX).values_list(
                "label__name", flat=True
            )
        )
        for gitlab_project_id, project in self.projects.items():
            if routing_label(project) in chosen:
                return gitlab_project_id
        if self.sync.default_gitlab_project_id not in self.projects:
            raise GitlabError("The default GitLab project is archived, has issues turned off or left the group")
        return self.sync.default_gitlab_project_id

    def _already_created(self, issue, gitlab_project_id):
        """The GitLab issue of an earlier attempt that failed before the link was saved"""
        # The clocks of the two servers may differ
        for gitlab_issue in self.client.own_issues(gitlab_project_id, issue.created_at - timedelta(minutes=5)):
            if (
                gitlab_issue["title"] == issue.name.strip()
                and not GitlabIssueSync.objects.filter(gitlab_issue_id=gitlab_issue["id"]).exists()
            ):
                return gitlab_issue
        return None

    def _create_gitlab_issue(self, issue):
        values = self.plane_values(issue)
        gitlab_project_id = self._target_project_id(issue)
        filled = {key: value for key, value in values.items() if value and key not in ("state", "labels")}
        payload = self._gitlab_payload(filled, gitlab_project_id, {}, {})
        labels = [self._label_for_gitlab(label_id, gitlab_project_id) for label_id in values["labels"]]
        if issue.state_id in self.states.labels:
            labels.append(self._state_label(issue.state, gitlab_project_id))
        if labels:
            payload["labels"] = ",".join(label["name"] for label in labels)
        gitlab_issue = self._already_created(issue, gitlab_project_id)
        if gitlab_issue:
            gitlab_issue = self.client.update_issue(gitlab_project_id, gitlab_issue["iid"], payload)
        else:
            gitlab_issue = self.client.create_issue(gitlab_project_id, payload)
        # Linked at once, so that a failure further on cannot create it a second time. An issue is
        # always created open; closing it is a change like any other.
        gitlab_issue = {**gitlab_issue, "labels": labels}
        link = self._link(issue, gitlab_issue, values, self.gitlab_values(gitlab_issue))
        if not self._shows_state(link, gitlab_issue):
            self._reconcile(link, gitlab_issue)
        return link, gitlab_issue

    # ---- Writing to Beehive

    def _set_assignees(self, issue, new, old, gitlab_project_id):
        """Apply what changed in GitLab, so that people GitLab does not know or have room for stay"""
        users = {user["id"]: user_id for user_id, user in self.users(gitlab_project_id).items()}
        removed = {users[gitlab_id] for gitlab_id in old if gitlab_id in users and gitlab_id not in new}
        added = {users[gitlab_id] for gitlab_id in new if gitlab_id in users}
        current = IssueAssignee.objects.filter(issue=issue)
        current.filter(assignee_id__in=removed).delete()
        # Beehive does not assign work items to guests
        allowed = ProjectMember.objects.filter(
            project=self.project, member_id__in=added, is_active=True, role__gte=ROLE.MEMBER.value
        ).exclude(member_id__in=current.values("assignee_id"))
        for user_id in allowed.values_list("member_id", flat=True):
            IssueAssignee(issue=issue, assignee_id=user_id, project=self.project).save(created_by_id=self.bot_id)

    def _set_milestone(self, issue, milestone, replaced):
        """Move the work item to a milestone's module, out of the module named replaced"""
        title = milestone["title"][:255] if milestone else None
        if replaced and replaced != title:
            ModuleIssue.objects.filter(issue=issue, module__name=replaced).delete()
        if not milestone:
            return
        module = Module.objects.filter(project=self.project, name=title).first()
        if module is None:
            module = Module(
                name=title,
                description=milestone.get("description") or "",
                start_date=parse_date(milestone.get("start_date") or ""),
                target_date=parse_date(milestone.get("due_date") or ""),
                project=self.project,
                external_source=EXTERNAL_SOURCE,
                external_id=str(milestone["id"]),
            )
            module.save(created_by_id=self.bot_id)
            type(self.project).objects.filter(pk=self.project.pk, module_view=False).update(module_view=True)
        if not ModuleIssue.objects.filter(issue=issue, module=module).exists():
            ModuleIssue(issue=issue, module=module, project=self.project).save(created_by_id=self.bot_id)

    def _set_fields(self, issue, values, description_html, state):
        """Set the work item's own columns. state is the one that GitLab's asks for. Returns their names."""
        fields = []
        if "title" in values:
            issue.name = values["title"][:255]
            fields.append("name")
        if "state" in values:
            issue.state = state
            fields.append("state")
        if "due_date" in values:
            issue.target_date = parse_date(values["due_date"]) if values["due_date"] else None
            fields.append("target_date")
        if "description" in values:
            issue.description_html = description_html
            # The editor rebuilds both from the HTML
            issue.description_json = {}
            issue.description_binary = None
            fields += ["description_html", "description_json", "description_binary", "description_stripped"]
        return fields

    def _create_plane_issue(self, gitlab_issue):
        values = self.gitlab_values(gitlab_issue)
        project_id = gitlab_issue["project_id"]
        author = self._plane_user_id(project_id, gitlab_issue.get("author"))
        # Before the transaction, which keeps others from creating work items: this fetches images
        html = self._to_html(values["description"], project_id, None, FileAsset.EntityTypeContext.ISSUE_DESCRIPTION)
        state = self._state_of_new(gitlab_issue)
        with transaction.atomic():
            issue = Issue(
                project=self.project,
                workspace_id=self.project.workspace_id,
                external_source=EXTERNAL_SOURCE,
                external_id=str(gitlab_issue["id"]),
            )
            self._set_fields(issue, values, html, state)
            issue.save(created_by_id=author or self.bot_id, gitlab_sync=True)
            self._bind_images(issue)
            self._set_labels(issue, values["labels"])
            self._set_assignees(issue, values["assignees"], [], project_id)
            self._set_milestone(issue, gitlab_issue.get("milestone"), None)
            return self._link(issue, gitlab_issue, self.plane_values(issue, values["milestone"]), values)

    def _update_plane_issue(self, issue, values, gitlab_issue, link, replaced_milestone, state=None, state_author=None):
        """state is what GitLab's asks for, and state_author who changed it there, if known"""
        project_id = gitlab_issue["project_id"]
        html = None
        if "description" in values:
            html = self._to_html(
                values["description"], project_id, issue, FileAsset.EntityTypeContext.ISSUE_DESCRIPTION
            )
        if "assignees" in values:
            # Fetched now, rather than inside the transaction
            self.users(project_id)
        before = {**self._activity_values(issue), "edited_by": issue.updated_by_id}
        self._check_switches()
        with transaction.atomic():
            # Only what changed: someone may have edited the rest since the work item was read
            fields = self._set_fields(issue, values, html, state)
            issue.updated_by_id = self.bot_id
            # The automatic user would clear created_by in a background task
            issue.save(disable_auto_set_user=True, update_fields=[*fields, "updated_by", "updated_at"])
            if "labels" in values:
                self._set_labels(issue, values["labels"])
            if "assignees" in values:
                old = link.snapshot["gitlab"].get("assignees") or []
                self._set_assignees(issue, values["assignees"], old, project_id)
            if "milestone" in values:
                self._set_milestone(issue, gitlab_issue.get("milestone"), replaced_milestone)
            # Saved with the edit, which would otherwise look like one made in Beehive
            written = self.plane_values(issue, self.gitlab_values(gitlab_issue)["milestone"])
            self._update_snapshot(link, {key: written[key] for key in values}, values)
        self._record_activity(issue, before, state_author)
        if html is not None:
            self._record_version(issue, before)

    def _record_version(self, issue, before):
        """Keep the new description as a version of the bot's, and the one it replaced as its author's"""
        old = before["description_html"]
        if old == issue.description_html:
            return
        author_id = before["edited_by"] or issue.created_by_id
        versions = IssueDescriptionVersion.objects.filter(issue=issue)
        # Not every edit leaves a version: those through the external API do not, nor does an import. Not needed
        # for a text of the bot's, which GitLab has in its history.
        if author_id not in (None, self.bot_id) and not versions.filter(description_html=old).exists():
            replaced = Issue(
                pk=issue.pk,
                workspace_id=issue.workspace_id,
                project_id=issue.project_id,
                description_html=old,
                description_stripped=strip_tags(old),
            )
            IssueDescriptionVersion.log_issue_description_version(replaced, author_id)
        issue_description_version_task.delay(
            updated_issue=json.dumps({"description_html": old}), issue_id=str(issue.id), user_id=str(self.bot_id)
        )

    def _activity_values(self, issue):
        """What the activity log compares to describe a change"""
        return {
            "name": issue.name,
            "description_html": issue.description_html,
            "state_id": str(issue.state_id) if issue.state_id else None,
            "target_date": issue.target_date.isoformat() if issue.target_date else None,
            "parent_id": str(issue.parent_id) if issue.parent_id else None,
            "label_ids": sorted(
                str(pk) for pk in IssueLabel.objects.filter(issue=issue).values_list("label_id", flat=True)
            ),
            "assignee_ids": sorted(
                str(pk) for pk in IssueAssignee.objects.filter(issue=issue).values_list("assignee_id", flat=True)
            ),
        }

    def _record_activity(self, issue, before, state_author=None):
        """state_author is who changed the state in GitLab: (Beehive user id or None, name)"""
        after = self._activity_values(issue)
        changed = {key: value for key, value in after.items() if value != before[key]}
        user_id, name = state_author or (None, None)
        actors = [(self.bot_id, changed, None if user_id else name)]
        if user_id and "state_id" in changed:
            actors.append((user_id, {"state_id": changed.pop("state_id")}, None))
        for actor_id, values, gitlab_name in actors:
            if values:
                issue_activity.delay(
                    type="issue.activity.updated",
                    requested_data=json.dumps(values),
                    current_instance=json.dumps({key: before[key] for key in after}),
                    issue_id=str(issue.id),
                    actor_id=str(actor_id),
                    project_id=str(self.project.id),
                    epoch=int(timezone.now().timestamp()),
                    subscriber=False,
                    notification=True,
                    from_gitlab=True,
                    gitlab_name=gitlab_name,
                )

    # ---- Links

    def _link(self, issue, gitlab_issue, plane, gitlab):
        link = GitlabIssueSync(
            project=self.project,
            project_sync=self.sync,
            issue=issue,
            gitlab_issue_id=gitlab_issue["id"],
            gitlab_project_id=gitlab_issue["project_id"],
            gitlab_iid=gitlab_issue["iid"],
            url=gitlab_issue["web_url"],
            snapshot={"plane": plane, "gitlab": gitlab},
        )
        link.save(created_by_id=self.bot_id)
        return link

    @staticmethod
    def _save_link(link, **values):
        # Not all of it: deleting the work item meanwhile clears link.issue
        for key, value in values.items():
            setattr(link, key, value)
        link.save(disable_auto_set_user=True, update_fields=[*values, "updated_at"])

    def _update_snapshot(self, link, plane, gitlab, **others):
        self._save_link(
            link,
            snapshot={
                **link.snapshot,
                **others,
                "plane": {**link.snapshot["plane"], **plane},
                "gitlab": {**link.snapshot["gitlab"], **gitlab},
            },
        )

    def _mark_synced(self, link, gitlab_issue, read_at, details=None):
        """details are None when they were not read"""
        self._check_switches()
        self._store_time(link, gitlab_issue)
        self._save_link(
            link,
            synced_at=read_at,
            gitlab_updated_at=parse_datetime(gitlab_issue["updated_at"]),
            gitlab_notes_count=gitlab_issue.get("user_notes_count") or 0,
            is_deleted_in_gitlab=False,
            is_confidential=bool(gitlab_issue.get("confidential")),
            **({} if details is None else {"gitlab_details": details}),
        )

    @staticmethod
    def _time_values(gitlab_issue):
        stats = gitlab_issue.get("time_stats") or {}
        return stats.get("time_estimate") or 0, stats.get("total_time_spent") or 0

    def _store_time(self, link, gitlab_issue):
        time_estimate, time_spent = self._time_values(gitlab_issue)
        if (link.time_estimate, link.time_spent) == (time_estimate, time_spent):
            return
        # Not over what someone entered in Beehive after the issue was read. The next sync stores what came after.
        up_to_date = Q(time_written_at__isnull=True) | Q(time_written_at__lt=self._reading_since)
        GitlabIssueSync.objects.filter(up_to_date, pk=link.pk).update(
            time_estimate=time_estimate, time_spent=time_spent
        )

    def _is_settled(self, link, gitlab_issue, details):
        """Whether GitLab's side is as it was at the last sync, as far as its lists can tell"""
        updated_at = parse_datetime(gitlab_issue["updated_at"])
        return (
            link.synced_at is not None
            and link.gitlab_updated_at == updated_at
            and link.synced_at > updated_at + SETTLED_AFTER
            and link.gitlab_notes_count == (gitlab_issue.get("user_notes_count") or 0)
            and link.snapshot["gitlab"] == self.gitlab_values(gitlab_issue)
            and link.is_confidential == bool(gitlab_issue.get("confidential"))
            and (link.time_estimate, link.time_spent) == self._time_values(gitlab_issue)
            and (details is None or link.gitlab_details == details)
        )

    # ---- Syncing one pair

    def _reconcile(self, link, gitlab_issue):
        issue = Issue.objects.select_related("state").get(pk=link.issue_id)
        old_plane, old_gitlab = link.snapshot["plane"], link.snapshot["gitlab"]
        plane = self.plane_values(issue, old_gitlab.get("milestone"))
        gitlab = self.gitlab_values(gitlab_issue)
        gitlab_is_newer = parse_datetime(gitlab_issue["updated_at"]) > issue.updated_at

        pull, push = {}, {}
        for field in plane:
            if field in ("labels", "state"):
                continue
            plane_changed = plane[field] != old_plane.get(field)
            if plane_changed and field == "description":
                # The editor rewrites the HTML of a text without anyone editing it
                plane_changed = not is_same_content(old_plane.get(field), plane[field])
            gitlab_changed = gitlab[field] != old_gitlab.get(field)
            if gitlab_changed and (gitlab_is_newer or not plane_changed):
                pull[field] = gitlab[field]
            elif plane_changed:
                push[field] = plane[field]

        plane_changed = set(plane["labels"]) != self._still_labels(old_plane["labels"])
        gitlab_changed = self._labels_of(gitlab["labels"]) != self._labels_of(old_gitlab["labels"])
        if gitlab_changed and (gitlab_is_newer or not plane_changed):
            pull["labels"] = gitlab["labels"]
        elif plane_changed:
            push["labels"] = plane["labels"]
        state, author, note = self._reconcile_state(link, issue, plane, gitlab_issue, gitlab_is_newer)
        if state:
            pull["state"] = gitlab["state"]

        if pull:
            self._update_plane_issue(issue, pull, gitlab_issue, link, plane["milestone"], state, author)
        self._write_to_gitlab(link, issue, push, old_plane, gitlab_issue, note)

    def _reconcile_state(self, link, issue, plane, gitlab_issue, gitlab_is_newer):
        """
        Returns the state to take from GitLab or None, who changed it there if known, and the note for a
        change in Beehive or None
        """
        old = link.snapshot["plane"]["state"]
        plane_changed = plane["state"] != old
        change = self._state_change(link.snapshot["gitlab"], gitlab_issue, issue.state, plane_changed)
        state, reasons = change or (None, [])
        if state and state.id != issue.state_id and (gitlab_is_newer or not plane_changed):
            return state, self._who_changed_state(reasons, gitlab_issue), None
        # Also when GitLab already shows it, as after an answer that was lost
        return None, None, self._state_note(issue, old) if plane_changed else None

    def _write_to_gitlab(self, link, issue, push, old_plane, gitlab_issue, note):
        """Write the fields in push, and whatever the issue lacks to show its state. Then remember both sides."""
        project_id = link.gitlab_project_id
        gitlab = self.gitlab_values(gitlab_issue)
        payload = self._gitlab_payload(push, project_id, old_plane, gitlab_issue)
        add, remove = [], []
        if "labels" in push:
            add, remove = self._label_changes(push["labels"], gitlab_issue, project_id)
        former = link.snapshot.get("status") or []
        missing, wrong, event = self._state_form(issue.state, gitlab_issue, former)
        if missing:
            add.append(self._state_label(issue.state, project_id))
        remove += [label for label in wrong if label not in remove]
        if add:
            payload["add_labels"] = ",".join(label["name"] for label in add)
        if remove:
            payload["remove_labels"] = ",".join(label["name"] for label in remove)
        if event:
            payload["state_event"] = event
        written = gitlab
        if payload:
            answer = self.client.update_issue(project_id, link.gitlab_iid, payload)
            if any(label["name"] not in answer["labels"] for label in add):
                raise GitlabError(f"GitLab did not put a label on {link.url}")
            written = self.gitlab_values(answer)

        # Only what was written: an edit made meanwhile must still look like one next time
        removed = {label["id"] for label in remove}
        labels = sorted({*gitlab["labels"], *(label["id"] for label in add)} - removed)
        state = {"close": "closed", "reopen": "opened"}.get(event, gitlab["state"])
        snapshot = {
            **link.snapshot,
            "plane": {**link.snapshot["plane"], **push, "state": str(issue.state_id or "")},
            "gitlab": {
                **link.snapshot["gitlab"],
                **{field: written[field] for field in push if field != "labels"},
                "labels": labels,
                "state": state,
            },
            "status": sorted(self._statuses(labels)),
        }
        with transaction.atomic():
            if snapshot != link.snapshot or getattr(link, "is_upgraded", False):
                self._save_link(link, snapshot=snapshot)
            if note:
                self._add_state_note(link, note)

    # ---- Comments

    def _note_body(self, comment, gitlab_project_id):
        # A GitLab author's name was only added because the bot had to write for them
        body = self._to_markdown(COMMENT_AUTHOR.sub("", comment.comment_html), gitlab_project_id)
        author = comment.actor
        if author is None or author.is_bot or comment.external_source == EXTERNAL_SOURCE:
            # GitLab refuses an empty note
            return body or "-"
        return f"**{self._author_name(author)}** ({APP_NAME})\n\n{body}".strip()

    def _comment_html(self, body, link):
        return self._to_html(body, link.gitlab_project_id, link.issue, FileAsset.EntityTypeContext.COMMENT_DESCRIPTION)

    def _read_notes(self, link, gitlab_issue):
        """The notes of an issue that are not of the system. Not asked for when there can be none."""
        if not (
            gitlab_issue.get("user_notes_count")
            or GitlabCommentSync.objects.filter(issue_sync=link).exists()
            or GitlabAttachmentSync.objects.filter(issue_sync=link, is_from_plane=True).exists()
        ):
            return {}
        notes = self.client.notes(link.gitlab_project_id, link.gitlab_iid)
        return {note["id"]: note for note in notes if not note["system"]}

    def _hidden_notes(self, notes):
        if self.sync.include_confidential:
            return set()
        return {note_id for note_id, note in notes.items() if note.get("internal") or note.get("confidential")}

    def _sync_comments(self, link, notes, hidden):
        """notes are the ones that are comments, hidden the ids of those that may not be shown in Beehive"""
        comments = {
            comment.id: comment
            for comment in IssueComment.objects.filter(issue_id=link.issue_id)
            .select_related("actor")
            .order_by("created_at")
        }
        comment_links = list(GitlabCommentSync.objects.filter(issue_sync=link))
        project_id, iid = link.gitlab_project_id, link.gitlab_iid
        errors = []

        for comment_link in comment_links:
            if comment_link.note_id in hidden:
                continue
            note, comment = notes.get(comment_link.note_id), comments.get(comment_link.comment_id)
            with collect_errors(errors, f"comment {comment_link.note_id}"):
                self._check_switches()
                if note and comment:
                    self._reconcile_comment(link, comment_link, comment, note)
                    continue
                # Deleted on one side
                if note:
                    self.client.delete_note(project_id, iid, comment_link.note_id)
                elif comment:
                    comment.delete()
                comment_link.delete(soft=False)

        linked_notes = {comment_link.note_id for comment_link in comment_links} | hidden
        new_notes = {note_id: note for note_id, note in notes.items() if note_id not in linked_notes}
        linked_comments = {comment_link.comment_id for comment_link in comment_links}
        # First, as a note among the new ones may be from an attempt that failed before it was linked
        for comment_id, comment in comments.items():
            if comment_id not in linked_comments:
                with collect_errors(errors, f"comment {comment_id}"):
                    body = self._note_body(comment, project_id)
                    bodies = (body, former_note_body(body))
                    note = next(
                        (
                            note
                            for note in new_notes.values()
                            if note["body"] in bodies and note["author"]["id"] == self.connection.gitlab_user_id
                        ),
                        None,
                    )
                    if note:
                        del new_notes[note["id"]]
                    else:
                        note = self.client.create_note(project_id, iid, body)
                    self._link_comment(link, comment, note)
        for note in new_notes.values():
            with collect_errors(errors, f"comment {note['id']}"):
                self._create_comment(link, note)
        if errors:
            raise errors[0][1]

    def _create_comment(self, link, note):
        author = self._plane_user_id(link.gitlab_project_id, note.get("author"))
        html = self._comment_html(note["body"], link)
        if author is None:
            html = f"<p><strong>{escape(note['author']['name'])}</strong> (GitLab)</p>{html}"
        self._check_switches()
        with transaction.atomic():
            comment = IssueComment(
                issue_id=link.issue_id,
                project=self.project,
                actor_id=author or self.bot_id,
                comment_html=html,
                external_source=EXTERNAL_SOURCE,
                external_id=str(note["id"]),
            )
            comment.save(created_by_id=author or self.bot_id)
            self._link_comment(link, comment, note)

    def _link_comment(self, link, comment, note):
        GitlabCommentSync(
            issue_sync=link,
            comment=comment,
            project=self.project,
            note_id=note["id"],
            plane_html=comment.comment_html,
            gitlab_body=note["body"],
        ).save(created_by_id=self.bot_id)

    def _reconcile_comment(self, link, comment_link, comment, note):
        plane_changed = comment.comment_html != comment_link.plane_html
        gitlab_changed = note["body"] != comment_link.gitlab_body
        if not plane_changed and not gitlab_changed:
            return
        if gitlab_changed and (not plane_changed or parse_datetime(note["updated_at"]) > comment.updated_at):
            prefix = COMMENT_AUTHOR.match(comment.comment_html)
            body = note["body"]
            if comment.external_source != EXTERNAL_SOURCE:
                body = NOTE_AUTHOR.sub("", body)
            comment.comment_html = f"{prefix[0] if prefix else ''}{self._comment_html(body, link)}"
            comment.comment_json = {}
            comment.edited_at = timezone.now()
            comment.save(
                disable_auto_set_user=True,
                update_fields=["comment_html", "comment_json", "comment_stripped", "edited_at", "updated_at"],
            )
        else:
            body = self._note_body(comment, link.gitlab_project_id)
            note = self.client.update_note(link.gitlab_project_id, link.gitlab_iid, comment_link.note_id, body)
        self._save_link(comment_link, plane_html=comment.comment_html, gitlab_body=note["body"])

    # ---- Entry points

    def _read_details(self, link):
        """What only GraphQL tells of an issue, or None when this GitLab cannot"""
        project = self.projects.get(link.gitlab_project_id)
        if self._unsupported or not project:
            return None
        try:
            return self.client.issue_details(project["path_with_namespace"], link.gitlab_iid)
        except GitlabUnsupported as e:
            self._unsupported = e
            return None

    def _sync_beyond_fields(self, link, gitlab_issue, details):
        """
        Sync comments, attachments, relations, reactions and the parent. One that fails does not hold up the others.
        details are those of all issues if they were read. Returns the ones now synced, or None.
        """
        errors = []
        notes = self._read_notes(link, gitlab_issue)
        hidden = self._hidden_notes(notes)
        attachment_notes = self._attachment_notes(link, notes)
        state_notes = self._state_notes(link, notes)
        with collect_errors(errors, "note of a state"):
            self._send_state_notes(link, state_notes)
        with collect_errors(errors, "comments"):
            others = {*attachment_notes, *state_notes}
            comments = {note_id: note for note_id, note in notes.items() if note_id not in others}
            self._sync_comments(link, comments, hidden)
        with collect_errors(errors, "attachments"):
            visible = {note_id: note for note_id, note in notes.items() if note_id not in hidden}
            self._sync_attachments(link, gitlab_issue, visible)
        with collect_errors(errors, "relations"):
            self._sync_relations(link)
        with collect_errors(errors, "reactions"):
            if details is None or details != link.gitlab_details or self._has_unsent_extras(link):
                # Read again: writing after an outdated answer would undo what was done since
                read = self._read_details(link)
                details = None if read is None else self._known_details(link, read)
                if details is not None:
                    self._sync_parent(link, details.get("parent"))
                    self._sync_reactions(link, details, hidden)
        if errors:
            raise errors[0][1]
        return details

    def sync_gitlab_issue(self, gitlab_issue, details=None):
        """Bring in one issue as GitLab lists it. details are what read_all_details had for it."""
        if self._is_switched_off(gitlab_issue["id"]):
            return
        is_hidden = gitlab_issue.get("confidential") and not self.sync.include_confidential
        if not is_hidden:
            # First, as this may change the links
            self._know_labels(gitlab_issue)
        link = (
            GitlabIssueSync.objects.filter(project_sync=self.sync, gitlab_issue_id=gitlab_issue["id"])
            .select_related("issue__state")
            .first()
        )
        if link and not Issue.objects.filter(pk=link.issue_id).exists():
            # Deleted in Beehive: the issue does not come back
            return
        read_at = timezone.now()
        if is_hidden:
            if link:
                self._mark_synced(link, gitlab_issue, read_at)
            return
        is_new = link is None
        if is_new:
            if gitlab_issue.get("issue_type", "issue") not in ISSUE_TYPES:
                return
            link = self._create_plane_issue(gitlab_issue)
        with self._while_on(link.issue_id):
            self._sync_pair(link, gitlab_issue, details, read_at, is_new)

    def _sync_pair(self, link, gitlab_issue, details, read_at, is_new):
        if is_new:
            if not self._shows_state(link, gitlab_issue):
                self._reconcile(link, gitlab_issue)
            read_at = timezone.now()
            details = None if details is None else self._known_details(link, details)
        else:
            details = None if details is None else self._known_details(link, details)
            link.is_upgraded = self._upgrade_snapshot(link, gitlab_issue)
            is_settled = (
                self._is_settled(link, gitlab_issue, details)
                and link.issue.updated_at <= link.synced_at
                and not self._is_resumed(link)
                and not self._has_unsent_extras(link)
            )
            if is_settled and not link.is_upgraded and self._shows_state(link, gitlab_issue):
                return
            self._reconcile(link, gitlab_issue)
            if is_settled:
                # Only its state was not shown yet: nothing else has to be read
                return
        details = self._sync_beyond_fields(link, gitlab_issue, details)
        self._mark_synced(link, gitlab_issue, read_at, details)

    def sync_work_item(self, issue_id):
        """Bring one work item to GitLab, if it has changed"""
        issue = self.changed_work_items().filter(pk=issue_id).select_related("state").first()
        if issue is None:
            return
        read_at = self._reading_since = timezone.now()
        if not self._are_labels_read and self.labels_changed_in_plane():
            with collect_errors(self._label_errors, "labels"):
                self.sync_labels()
        link = GitlabIssueSync.objects.filter(project_sync=self.sync, issue=issue).first()
        if link is None:
            with self._while_on(issue.id):
                link, gitlab_issue = self._create_gitlab_issue(issue)
                # Nobody has reacted to it yet
                details = self._sync_beyond_fields(link, gitlab_issue, {})
                self._mark_synced(link, gitlab_issue, read_at, details)
            return
        gitlab_issue = None
        with self._while_on(issue.id):
            try:
                gitlab_issue = self.client.issue_with_labels(link.gitlab_project_id, link.gitlab_iid)
            except GitlabError as e:
                # The project is still in the mapping, so the issue itself is gone
                if e.status_code != 404:
                    raise
                self._save_link(link, is_deleted_in_gitlab=True)
                return
        if gitlab_issue:
            self.sync_gitlab_issue(gitlab_issue)

    def sync_work_items(self, issue_ids):
        """The same for several. One that fails is left to the next sync, which reports it."""
        for issue_id in issue_ids:
            if not self._settings_unchanged().exists():
                return
            with collect_errors([], f"work item {issue_id}"):
                self.sync_work_item(issue_id)

    def changed_work_items(self):
        """
        Work items not yet in GitLab, or edited or switched on since they were last synced, or with something yet to be
        sent. GitlabIssueSwitch.is_on tells which ones are synced at all.
        """
        links = GitlabIssueSync.objects.filter(project_sync=self.sync, issue=OuterRef("pk"))
        # Links of a project that is archived, or belonged to an earlier choice of source, are at rest
        active = links.filter(gitlab_project_id__in=list(self.projects), is_deleted_in_gitlab=False)
        switched_on = GitlabIssueSwitch.objects.filter(is_enabled=True)
        resumed = switched_on.filter(issue=OuterRef("issue"), changed_at__gt=OuterRef("synced_at"))
        edited = active.filter(
            Q(synced_at__isnull=True) | Q(synced_at__lt=OuterRef("updated_at")) | Exists(resumed),
        )
        # What was there before the mapping stays in Beehive, unless someone wanted it in this one
        chosen = switched_on.filter(issue=OuterRef("pk"), changed_at__gte=self.sync.created_at)
        belongs = Q(created_at__gte=self.sync.created_at) | Exists(chosen)
        return (
            Issue.issue_objects.filter(project=self.project)
            .filter(~Exists(self._switched_off().filter(issue=OuterRef("pk"))))
            .filter((belongs & ~Exists(links)) | Exists(edited) | self.unsent_extras())
            .order_by("created_at")
        )

    def _settings_unchanged(self):
        """The mapping, unless it was turned off or edited since this sync began"""
        fields = ("source_type", "source_id", "default_gitlab_project_id", "include_confidential")
        return GitlabProjectSync.objects.filter(
            pk=self.sync.pk, is_active=True, **{field: getattr(self.sync, field) for field in fields}
        )

    def read_all_details(self):
        """
        Reactions and parents of every issue, for a full run. Only read to be compared, so it needs no lock and does
        not hold up other syncs. Raises GitlabError.
        """
        return self.client.all_issue_details(self.sync.source_type, self._source_path())

    def run(self, full=False, details=None):
        """
        Sync everything that changed on either side. Returns the errors of single issues.

        full reads every GitLab issue instead of the recently updated ones. It finds what GitLab gives
        no date to: deleted comments, and issues that came with a project moved into the group. With details,
        from read_all_details, also reactions.
        """
        errors = []
        create_routing_labels(self.sync, self.projects.values())
        self._settings_unchanged().update(gitlab_project_ids=list(self.projects))

        # First, as it is not an edit of the work items a label is on
        if full or self.sync.applied_state_labels is None or self.labels_changed_in_plane():
            with collect_errors(self._label_errors, "labels"):
                self.sync_labels()
        # Another choice of labels for states, or a mapping from before there were any, concerns every issue
        state_labels = self.states.signature
        full = full or self.sync.applied_state_labels != state_labels

        # Before reading GitLab's issues, so that one left behind by a failed attempt is recognised
        waiting = self.changed_work_items().filter(updated_at__lt=timezone.now() - QUIET_PERIOD)
        for issue_id, sequence_id in list(waiting.values_list("id", "sequence_id")):
            if not self._settings_unchanged().exists():
                return []
            with collect_errors(errors, f"{self.project.identifier}-{sequence_id}"):
                self.sync_work_item(issue_id)

        reached = self.sync.cursor
        after = reached - OVERLAP if reached and not full else None
        failed_before = len(errors)
        self._reading_since = timezone.now()
        try:
            for gitlab_issue in self.client.issues(self.sync.source_type, self.sync.source_id, after):
                if not self._settings_unchanged().exists():
                    return []
                with collect_errors(errors, gitlab_issue["web_url"]):
                    self.sync_gitlab_issue(gitlab_issue, (details or {}).get(gitlab_issue["id"]))
                # Stops at the first failure, so that it is read again next time
                if len(errors) == failed_before:
                    updated_at = parse_datetime(gitlab_issue["updated_at"])
                    reached = max(reached, updated_at) if reached else updated_at
            self._settings_unchanged().update(applied_state_labels=state_labels)
        finally:
            self._settings_unchanged().update(cursor=reached)
        for link, known in list(self._orphans):
            # A task can come before its parent
            with collect_errors(errors, link.url), self._while_on(link.issue_id):
                self._sync_parent(link, self._known_details(link, known).get("parent"))
        messages = [f"{subject}: {describe_error(error)}" for subject, error in [*self._label_errors, *errors]]
        if self._unsupported:
            messages.append(f"This GitLab is too old to sync reactions and parents. {self._unsupported}")
        return messages + self._report_skipped_files()


def create_routing_labels(project_sync, gitlab_projects):
    """A label for each GitLab project of a group, to pick where a new work item goes"""
    if project_sync.source_type != GitlabProjectSync.SourceType.GROUP:
        return
    names = {routing_label(gitlab_project) for gitlab_project in gitlab_projects}
    known = Label.objects.filter(project_id=project_sync.project_id, name__in=names).values_list("name", flat=True)
    for name in sorted(names - set(known)):
        Label.objects.get_or_create(
            project_id=project_sync.project_id,
            name=name,
            defaults={"workspace_id": project_sync.workspace_id, "color": "#fc6d26"},
        )
