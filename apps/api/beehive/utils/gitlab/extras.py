# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
The part of the sync that goes beyond an issue's fields and comments: attachments, relations, reactions and parents.

Everything that is synced has a row that links its two sides. What has no row is new, and a row that misses a side
tells that it was deleted there. That is also how a change in Beehive is found, however it was made: none of these
reliably touch the work item's updated_at.
"""

# Python imports
import logging
import mimetypes
import re
import uuid
from io import BytesIO
from urllib.parse import unquote

# Django imports
from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, Q

# Module imports
from beehive.db.models import (
    CommentReaction,
    FileAsset,
    GitlabAttachmentSync,
    GitlabCommentSync,
    GitlabIssueSwitch,
    GitlabIssueSync,
    GitlabReactionSync,
    GitlabRelationSync,
    GitlabStateNote,
    Issue,
    IssueReaction,
    IssueRelation,
)
from beehive.db.models.issue import IssueRelationChoices
from beehive.settings.storage import S3Storage
from beehive.utils.gitlab.client import GitlabError, GitlabTooLarge
from beehive.utils.gitlab.common import (
    APP_NAME,
    APP_NAMES,
    EXTERNAL_SOURCE,
    FATAL,
    collect_errors,
    plain_text,
    server_of,
)
from beehive.utils.gitlab.emoji import emoji_code, emoji_name
from beehive.utils.gitlab.markdown import linked_uploads, upload_markdown_path
from beehive.utils.path_validator import sanitize_filename

logger = logging.getLogger("beehive.worker")

ATTACHMENT = FileAsset.EntityTypeContext.ISSUE_ATTACHMENT
RELATES_TO = IssueRelationChoices.RELATES_TO.value

# The note that stands for an attachment of Beehive
ATTACHMENT_NOTE = re.compile(
    rf"\A\*\*[^\n]*\*\* \({APP_NAMES}\) attached \[[^\n]*\]\(/uploads/(?P<secret>[0-9a-f]{{32}})/[^\n]*\)\Z"
)


class ExtrasMixin:
    # ---- What is linked, and what has yet to be sent

    def _reachable(self):
        """Links with an issue on both sides that is within reach"""
        return GitlabIssueSync.objects.filter(
            project_sync=self.sync,
            gitlab_project_id__in=list(self.projects),
            is_deleted_in_gitlab=False,
            issue__isnull=False,
            issue__deleted_at__isnull=True,
        )

    def _linked(self):
        """Those that are synced: both sides of one that is switched off stay as they are"""
        return self._reachable().filter(~Exists(self._switched_off().filter(issue=OuterRef("issue"))))

    @staticmethod
    def _switched_off():
        return GitlabIssueSwitch.objects.filter(is_enabled=False)

    def _is_switched_off(self, gitlab_issue_id):
        """Whether a GitLab issue is linked to a work item whose sync is off"""
        links = GitlabIssueSync.objects.filter(project_sync=self.sync, gitlab_issue_id=gitlab_issue_id)
        return self._switched_off().filter(issue__in=links.values("issue")).exists()

    def _visible(self):
        """Without those that turned confidential, which are left as they are"""
        return self._linked() if self.sync.include_confidential else self._linked().filter(is_confidential=False)

    def unsent_extras(self):
        """Condition for work items with an attachment, relation, reaction or state's note that GitLab lacks yet"""
        links = self._visible()

        attachments = GitlabAttachmentSync.objects.filter(issue_sync__project_sync=self.sync)
        new_attachments = FileAsset.objects.filter(
            ~Exists(attachments.filter(asset=OuterRef("pk"))),
            issue=OuterRef("pk"),
            entity_type=ATTACHMENT,
            is_uploaded=True,
        )
        changed_attachments = attachments.filter(
            Q(note_id__isnull=True) | Q(asset__isnull=True) | Q(asset__deleted_at__isnull=False),
            issue_sync__issue=OuterRef("pk"),
            is_from_plane=True,
        ).exclude(upload="")

        # Found from one of the two work items, which is enough
        relations = GitlabRelationSync.objects.filter(issue_sync__project_sync=self.sync)
        # Beehive can hold the same relation once each way round
        same_pair = Q(issue_sync__issue=OuterRef("issue"), related_issue_sync__issue=OuterRef("related_issue")) | Q(
            issue_sync__issue=OuterRef("related_issue"), related_issue_sync__issue=OuterRef("issue")
        )
        new_relations = IssueRelation.objects.filter(
            ~Exists(relations.filter(same_pair, relation__isnull=False, relation__deleted_at__isnull=True)),
            Exists(links.filter(issue=OuterRef("related_issue"))),
            issue=OuterRef("pk"),
            relation_type=RELATES_TO,
        ).exclude(related_issue=OuterRef("pk"))
        deleted_relations = relations.filter(
            Q(relation__isnull=True) | Q(relation__deleted_at__isnull=False),
            Exists(links.filter(pk=OuterRef("related_issue_sync"))),
            issue_sync__issue=OuterRef("pk"),
            link_id__isnull=False,
        )

        reactions = GitlabReactionSync.objects.filter(issue_sync__project_sync=self.sync)
        is_new = ~Exists(reactions.filter(reaction_id=OuterRef("pk")))
        new_reactions = IssueReaction.objects.filter(is_new, issue=OuterRef("pk"))
        new_comment_reactions = CommentReaction.objects.filter(
            is_new,
            Exists(GitlabCommentSync.objects.filter(issue_sync__project_sync=self.sync, comment=OuterRef("comment"))),
            comment__issue=OuterRef("pk"),
            comment__deleted_at__isnull=True,
        )
        deleted_reactions = reactions.filter(
            ~Exists(IssueReaction.objects.filter(pk=OuterRef("reaction_id"))),
            ~Exists(CommentReaction.objects.filter(pk=OuterRef("reaction_id"))),
            # With a comment that is gone, nothing is left to withdraw
            Q(comment_sync__isnull=True)
            | Q(comment_sync__comment__isnull=False, comment_sync__comment__deleted_at__isnull=True),
            issue_sync__issue=OuterRef("pk"),
            gitlab_user_id__isnull=True,
        ).exclude(name="")

        state_notes = GitlabStateNote.objects.filter(
            issue_sync__project_sync=self.sync, issue_sync__issue=OuterRef("pk"), note_id__isnull=True
        )

        return Exists(links.filter(issue=OuterRef("pk"))) & (
            Exists(new_attachments)
            | Exists(changed_attachments)
            | Exists(new_relations)
            | Exists(deleted_relations)
            | Exists(new_reactions)
            | Exists(new_comment_reactions)
            | Exists(deleted_reactions)
            | Exists(state_notes)
        )

    def _has_unsent_extras(self, link):
        return Issue.objects.filter(self.unsent_extras(), pk=link.issue_id).exists()

    # ---- Attachments

    @staticmethod
    def _read_asset(asset):
        """The stored file, or None when it is not there"""
        storage = S3Storage()
        try:
            stored = storage.s3_client.get_object(Bucket=storage.aws_storage_bucket_name, Key=asset.asset.name)
        except storage.s3_client.exceptions.NoSuchKey:
            return None
        return stored["Body"].read()

    @staticmethod
    def _attachment_notes(link, notes):
        """
        The ids of the notes that stand for an attachment of Beehive, and are not comments. Also those of another
        mapping, and those whose id is unknown as GitLab's answer was lost: the file is known before the note.
        """
        rows = GitlabAttachmentSync.objects.filter(
            is_from_plane=True, issue_sync__gitlab_issue_id=link.gitlab_issue_id
        ).exclude(upload="")
        known, secrets = set(), set()
        for note_id, upload in rows.values_list("note_id", "upload"):
            known.add(note_id)
            secrets.add(upload.split("/")[1])
        found = set()
        for note_id, note in notes.items():
            match = ATTACHMENT_NOTE.match(note["body"])
            if note_id in known or (match and match["secret"] in secrets):
                found.add(note_id)
        return found

    def _sync_attachments(self, link, gitlab_issue, notes):
        """notes are all that may be shown in Beehive, those that stand for an attachment included"""
        rows = list(GitlabAttachmentSync.objects.filter(issue_sync=link))
        assets = FileAsset.objects.filter(issue_id=link.issue_id, entity_type=ATTACHMENT, is_uploaded=True)
        assets = {asset.id: asset for asset in assets.select_related("created_by").order_by("created_at")}
        errors = []

        for row in rows:
            if not row.is_from_plane or not row.upload or (row.note_id and row.asset_id in assets):
                continue
            with collect_errors(errors, f"attachment {row.upload}"):
                self._finish_attachment(link, row, assets.get(row.asset_id), notes)
        linked = {row.asset_id for row in rows}
        for asset in assets.values():
            if asset.id not in linked:
                with collect_errors(errors, f"attachment {asset.id}"):
                    self._send_attachment(link, asset)

        known = {row.upload for row in rows}
        project_url = (self.projects.get(link.gitlab_project_id) or {}).get("web_url", "")
        for text in (gitlab_issue.get("description"), *(note["body"] for note in notes.values())):
            for secret, filename in linked_uploads(
                text, project_url, f"{self.connection.url}/-/project/{link.gitlab_project_id}"
            ):
                upload = f"{link.gitlab_project_id}/{secret}/{filename}"
                if upload not in known:
                    known.add(upload)
                    with collect_errors(errors, f"upload {upload}"):
                        self._receive_attachment(link, upload, secret, filename)
        if errors:
            raise errors[0][1]

    def _send_attachment(self, link, asset):
        name = asset.attributes.get("name") or "file"
        row = GitlabAttachmentSync(project=self.project, issue_sync=link, asset=asset, is_from_plane=True)
        content = None if asset.size > settings.FILE_SIZE_LIMIT else self._read_asset(asset)
        if asset.size > settings.FILE_SIZE_LIMIT or (content and len(content) > settings.FILE_SIZE_LIMIT):
            row.message = f"{name} is too large to be sent to GitLab"
        elif content is None:
            row.message = f"{name} is not in the storage, so it was not sent to GitLab"
        else:
            content_type = asset.attributes.get("type") or "application/octet-stream"
            try:
                uploaded = self.client.upload(link.gitlab_project_id, name, content, content_type)
                row.upload = f"{link.gitlab_project_id}/{unquote(uploaded['url'].removeprefix('/uploads/'))}"
            except GitlabError as e:
                # Refused for what it is, so it would be refused again
                if e.status_code not in (400, 413, 422):
                    raise
                row.message = f"{name} was refused by GitLab ({e.status_code})"
        # Before the note is posted, so that it is recognised if the answer to that is lost
        row.save(created_by_id=self.bot_id)
        if row.upload:
            self._finish_attachment(link, row, asset, {})

    def _finish_attachment(self, link, row, asset, notes):
        """Post the note of an attachment, or delete it when the attachment is gone"""
        secret = row.upload.split("/")[1]
        found = (note_id for note_id, note in notes.items() if self._shows_upload(note, secret))
        note_id = row.note_id or next(found, None)
        if asset is None:
            if note_id:
                try:
                    self.client.delete_note(link.gitlab_project_id, link.gitlab_iid, note_id)
                except GitlabError as e:
                    # Deleted in GitLab as well
                    if e.status_code != 404:
                        raise
            row.delete(soft=False)
            return
        if note_id is None:
            _, _, path = row.upload.partition("/")
            body = (
                f"**{self._author_name(asset.created_by)}** ({APP_NAME}) attached "
                f"[{plain_text(asset.attributes.get('name')) or 'file'}]({upload_markdown_path(path)})"
            )
            note_id = self.client.create_note(link.gitlab_project_id, link.gitlab_iid, body)["id"]
        self._save_link(row, note_id=note_id)

    def _shows_upload(self, note, secret):
        match = ATTACHMENT_NOTE.match(note["body"])
        return bool(match) and match["secret"] == secret and note["author"]["id"] == self.connection.gitlab_user_id

    @staticmethod
    def _author_name(user):
        return plain_text((user.display_name or user.first_name) if user else "") or APP_NAME

    def _receive_attachment(self, link, upload, secret, filename):
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        # Images are shown in the text; see _import_upload
        if content_type.startswith("image/"):
            return
        row = GitlabAttachmentSync(project=self.project, issue_sync=link, is_from_plane=False, upload=upload)
        name = sanitize_filename(filename) or "file"
        try:
            content = self.client.download_upload(
                link.gitlab_project_id, secret, filename, max_bytes=settings.FILE_SIZE_LIMIT
            )
        except GitlabTooLarge:
            row.message = f"{name} is too large to be brought to {APP_NAME}"
            row.save(created_by_id=self.bot_id)
            return
        except FATAL:
            raise
        except GitlabError as e:
            if e.status_code not in (403, 404):
                raise
            # Not there, or GitLab is older than 17.4 and cannot serve it. The text has its link.
            logger.warning(f"GitLab sync: file not imported: {e}")
            return
        if content_type not in settings.ATTACHMENT_MIME_TYPES:
            content_type = "application/octet-stream"
        with transaction.atomic():
            row.asset = self._store_asset(link.issue, ATTACHMENT, name, content_type, content, upload)
            row.save(created_by_id=self.bot_id)

    def _store_asset(self, issue, entity_type, filename, content_type, content, external_id):
        """Save a file of GitLab as an asset"""
        self._check_switches()
        name = f"{self.project.workspace_id}/{uuid.uuid4().hex}"
        if not S3Storage().upload_file(BytesIO(content), name, content_type, extra_args={}):
            raise GitlabError("A file could not be stored")
        asset = FileAsset(
            attributes={"name": filename, "type": content_type, "size": len(content)},
            asset=name,
            size=len(content),
            workspace_id=self.project.workspace_id,
            project=self.project,
            issue=issue,
            entity_type=entity_type,
            is_uploaded=True,
            external_source=EXTERNAL_SOURCE,
            external_id=external_id if len(external_id) <= 255 else None,
        )
        asset.save(created_by_id=self.bot_id)
        return asset

    def _report_skipped_files(self):
        """What to tell about files that were skipped since the last time"""
        rows = GitlabAttachmentSync.objects.filter(issue_sync__project_sync=self.sync).exclude(message="")
        messages = [f"{row.issue_sync.url}: {row.message}" for row in rows.select_related("issue_sync")]
        if messages:
            rows.update(message="")
        return messages

    # ---- Relations

    def _sync_relations(self, link):
        remote = {}
        for issue in self.client.links(link.gitlab_project_id, link.gitlab_iid):
            remote[issue["id"]] = issue
        rows = GitlabRelationSync.objects.filter(Q(issue_sync=link) | Q(related_issue_sync=link))
        rows = {row.related_issue_sync_id if row.issue_sync_id == link.pk else row.issue_sync_id: row for row in rows}
        relations = {}
        for relation in IssueRelation.objects.filter(
            Q(issue_id=link.issue_id) | Q(related_issue_id=link.issue_id)
        ).order_by("created_at"):
            other = relation.related_issue_id if relation.issue_id == link.issue_id else relation.issue_id
            relations.setdefault(other, []).append(relation)

        partners = self._visible().filter(
            Q(gitlab_issue_id__in=list(remote)) | Q(pk__in=list(rows)) | Q(issue_id__in=list(relations))
        )
        errors = []
        for partner in partners.exclude(pk=link.pk):
            with collect_errors(errors, f"relation with {partner.url}"), self._while_on(partner.issue_id):
                self._sync_relation(
                    link,
                    partner,
                    rows.get(partner.pk),
                    remote.get(partner.gitlab_issue_id),
                    relations.get(partner.issue_id, []),
                )
        if errors:
            raise errors[0][1]

    def _sync_relation(self, link, partner, row, remote, relations):
        self._check_switches()
        # GitLab's other kind of link, which is not in Free, is left alone
        there = remote if remote and remote.get("link_type", "relates_to") == "relates_to" else None
        here = next((relation for relation in relations if relation.relation_type == RELATES_TO), None)
        if row and row.link_id and not there:
            try:
                self.client.issue(partner.gitlab_project_id, partner.gitlab_iid)
            except GitlabError as e:
                # The link went with the other issue, whose work item stays, and so does the relation
                if e.status_code == 404:
                    return
                raise
            # Removed in GitLab
            self._check_switches()
            for relation in relations:
                if relation.relation_type == RELATES_TO:
                    relation.delete()
            row.delete(soft=False)
        elif row and not here:
            # Removed in Beehive
            if row.link_id:
                self.client.delete_link(link.gitlab_project_id, link.gitlab_iid, there["issue_link_id"])
            row.delete(soft=False)
        elif there or here:
            if here is None:
                # The two are already related in another way, and Beehive keeps one relation between them
                if relations:
                    return
            link_id = there["issue_link_id"] if there else row.link_id if row else None
            if not there and not row and not remote:
                link_id = self.client.create_link(
                    link.gitlab_project_id, link.gitlab_iid, partner.gitlab_project_id, partner.gitlab_iid
                )
            with transaction.atomic():
                if here is None:
                    here = IssueRelation(
                        issue_id=link.issue_id,
                        related_issue_id=partner.issue_id,
                        relation_type=RELATES_TO,
                        project=self.project,
                    )
                    here.save(created_by_id=self.bot_id)
                if row is None:
                    # The way round the relation has, as that is how a change to it is found
                    first, second = (link, partner) if here.issue_id == link.issue_id else (partner, link)
                    GitlabRelationSync(
                        project=self.project,
                        issue_sync=first,
                        related_issue_sync=second,
                        relation=here,
                        link_id=link_id,
                    ).save(created_by_id=self.bot_id)
                elif (row.relation_id, row.link_id) != (here.pk, link_id):
                    self._save_link(row, relation=here, link_id=link_id)

    # ---- Reactions

    def _sync_reactions(self, link, details, hidden):
        """hidden are the ids of the notes that may not be shown in Beehive"""
        rows = list(GitlabReactionSync.objects.filter(issue_sync=link))
        comment_links = list(
            GitlabCommentSync.objects.filter(issue_sync=link, comment__isnull=False, comment__deleted_at__isnull=True)
        )
        reactions = {None: list(IssueReaction.objects.filter(issue_id=link.issue_id).order_by("created_at"))}
        for reaction in CommentReaction.objects.filter(
            comment_id__in=[comment_link.comment_id for comment_link in comment_links]
        ).order_by("created_at"):
            reactions.setdefault(reaction.comment_id, []).append(reaction)
        errors = []
        for comment_link in (None, *comment_links):
            awards = details.get("awards", [])
            if comment_link:
                awards = details.get("notes", {}).get(str(comment_link.note_id), [])
            live = reactions.get(comment_link.comment_id if comment_link else None, [])
            own_rows = [row for row in rows if row.comment_sync_id == (comment_link.pk if comment_link else None)]
            if not (awards or live or own_rows):
                continue
            with collect_errors(errors, f"reactions to {comment_link or link}"):
                if comment_link and comment_link.note_id in hidden:
                    # Left as it is in GitLab, and not looked at again
                    linked = {row.reaction_id for row in own_rows}
                    for row in own_rows:
                        if row.gitlab_user_id is None and row.reaction_id not in {reaction.id for reaction in live}:
                            row.delete(soft=False)
                    for reaction in live:
                        if reaction.id not in linked:
                            self._link_reaction(link, comment_link, reaction, "")
                else:
                    awards = self._sync_reactions_to(link, comment_link, live, own_rows, awards)
                    # What was awarded and withdrawn here is not news at the next sync
                    self._put_awards(details, comment_link, awards)
        if errors:
            raise errors[0][1]

    @staticmethod
    def _put_awards(details, comment_link, awards):
        if comment_link is None:
            target, key = details, "awards"
        else:
            target, key = details.setdefault("notes", {}), str(comment_link.note_id)
        if awards:
            target[key] = awards
        else:
            target.pop(key, None)
        if not details.get("notes", True):
            del details["notes"]

    def _link_reaction(self, link, comment_link, reaction, name, gitlab_user_id=None):
        row = GitlabReactionSync(
            project=self.project,
            issue_sync=link,
            comment_sync=comment_link,
            reaction_id=reaction.id,
            name=name,
            gitlab_user_id=gitlab_user_id,
        )
        row.save(created_by_id=self.bot_id)
        return row

    def _create_reaction(self, link, comment_link, actor_id, code):
        values = {"project": self.project, "actor_id": actor_id, "reaction": code}
        if comment_link:
            reaction = CommentReaction(comment_id=comment_link.comment_id, **values)
        else:
            reaction = IssueReaction(issue_id=link.issue_id, **values)
        reaction.save(created_by_id=actor_id)
        return reaction

    def _sync_reactions_to(self, link, comment_link, live, rows, awards):
        """
        One issue or comment. live are its reactions in Beehive, awards those in GitLab. Returns the awards it has now.
        """
        self._check_switches()
        token_user = self.connection.gitlab_user_id
        note_id = comment_link.note_id if comment_link else None
        target = (link.gitlab_project_id, link.gitlab_iid, note_id)
        there = {(user_id, name) for user_id, name in awards}
        live = {reaction.id: reaction for reaction in live}
        names = {reaction.id: emoji_name(reaction.reaction) for reaction in live.values()}
        # Of people in GitLab, and of people in Beehive, for whom the token's user awards
        received = {(row.gitlab_user_id, row.name): row for row in rows if row.gitlab_user_id is not None}
        sent = {row.reaction_id: row for row in rows if row.gitlab_user_id is None}
        ours = {row.name for row in sent.values() if row.name}
        linked = {row.reaction_id for row in rows}
        new = {reaction_id for reaction_id in live if reaction_id not in linked}
        # Without a row yet when the answer to an award was lost
        ours_now = ours | {names[reaction_id] for reaction_id in new}

        # Withdrawn in GitLab
        for key in [key for key in received if key not in there]:
            row = received.pop(key)
            shared = any(other.reaction_id == row.reaction_id for other in received.values())
            if row.reaction_id in live and not shared:
                reaction = live.pop(row.reaction_id)
                type(reaction).objects.filter(pk=reaction.pk).delete()
            row.delete(soft=False)

        # Awarded in GitLab
        for user_id, name in sorted(there - set(received)):
            code = emoji_code(name)
            if code is None or (user_id == token_user and name in ours_now):
                continue
            actor_id = self._plane_user_id(link.gitlab_project_id, {"id": user_id}) or self.bot_id
            same = (
                reaction
                for reaction in live.values()
                if str(reaction.actor_id) == str(actor_id) and names[reaction.id] == name
            )
            reaction = next(same, None)
            with transaction.atomic():
                if reaction is None:
                    reaction = self._create_reaction(link, comment_link, actor_id, code)
                elif reaction.id in sent:
                    # They reacted on both sides. GitLab now shows it in their name.
                    sent.pop(reaction.id).delete(soft=False)
                received[(user_id, name)] = self._link_reaction(link, comment_link, reaction, name, user_id)
            live[reaction.id], names[reaction.id] = reaction, name
            new.discard(reaction.id)

        # Taken back in Beehive and made again, while GitLab has it all along
        for (user_id, name), row in received.items():
            if row.reaction_id not in live:
                actor_id = self._plane_user_id(link.gitlab_project_id, {"id": user_id})
                again = (key for key in new if names[key] == name and str(live[key].actor_id) == str(actor_id))
                if reaction_id := next(again, None):
                    self._save_link(row, reaction_id=reaction_id)
                    new.discard(reaction_id)

        # Made in Beehive
        wanted = {names[reaction_id] for reaction_id in {*new, *sent} if names.get(reaction_id)}
        wanted -= {names[row.reaction_id] for row in sent.values() if row.reaction_id in live and not row.name}
        missing = sorted(name for name in wanted if (token_user, name) not in there)
        unknown = {name for name in missing if not self.client.add_award(*target, name)}
        there |= {(token_user, name) for name in missing if name not in unknown}
        for reaction_id in new:
            name = names[reaction_id]
            self._link_reaction(link, comment_link, live[reaction_id], "" if name in unknown else name)

        # Withdrawn in Beehive by everyone who had it
        for name in sorted(ours - wanted):
            if (token_user, name) in there and (token_user, name) not in received:
                if not self._wanted_by_another_mapping(link, note_id, name):
                    self.client.remove_award(*target, name, token_user)
                    there.remove((token_user, name))
        for row in sent.values():
            if row.reaction_id not in live and row.name:
                row.delete(soft=False)
        return sorted([user_id, name] for user_id, name in there)

    def _wanted_by_another_mapping(self, link, note_id, name):
        """Whether the same award also stands for someone of another Beehive project"""
        # Each project has a connection of its own, but they can be with the same user of the same server
        urls = (
            GitlabReactionSync.objects.filter(
                workspace_id=link.workspace_id,
                issue_sync__gitlab_issue_id=link.gitlab_issue_id,
                issue_sync__project_sync__connection__gitlab_user_id=self.connection.gitlab_user_id,
                issue_sync__project_sync__is_active=True,
                comment_sync__note_id=note_id,
                name=name,
                gitlab_user_id__isnull=True,
            )
            .exclude(issue_sync=link)
            .values_list("issue_sync__project_sync__connection__url", flat=True)
        )
        return any(server_of(url) == server_of(self.connection.url) for url in urls)

    # ---- Parents of tasks

    def _known_details(self, link, details):
        """Details as they are stored, where a parent that is not in Beehive is none"""
        parent = details.get("parent")
        known = {key: value for key, value in details.items() if key != "parent"}
        stored = link.gitlab_details.get("parent")
        if parent:
            parent_link = self._reachable().filter(gitlab_issue_id=parent).first()
            if parent_link is None:
                # It may still come later in this run
                self._orphans.append((link, details))
                parent = None
            elif parent_link.is_confidential and not self.sync.include_confidential:
                parent = stored
        # One whose sync is off is neither set nor taken away. That is caught up on once it is on again.
        if (parent or stored) and self._is_switched_off(parent or stored):
            parent = stored
        if parent:
            known["parent"] = parent
        return known

    def _sync_parent(self, link, parent):
        """Make the parent GitLab names the parent in Beehive, if that changed since the last sync"""
        old = link.gitlab_details.get("parent")
        if parent == old:
            return
        self._check_switches()
        parents = self._linked().filter(gitlab_issue_id__in=[parent, old])
        issue_ids = dict(parents.values_list("gitlab_issue_id", "issue_id"))
        issue = Issue.objects.select_related("state").get(pk=link.issue_id)
        before = self._activity_values(issue)
        parent_id = issue_ids.get(parent)
        # Without a parent in GitLab, only the one that came from there goes
        applies = issue.parent_id != parent_id and (parent_id or issue.parent_id == issue_ids.get(old))
        with transaction.atomic():
            if applies and not self._is_below(parent_id, issue.pk):
                issue.parent_id = parent_id
                issue.updated_by_id = self.bot_id
                issue.save(disable_auto_set_user=True, update_fields=["parent", "updated_by", "updated_at"])
            details = {key: value for key, value in link.gitlab_details.items() if key != "parent"}
            self._save_link(link, gitlab_details={**details, "parent": parent} if parent else details)
        self._record_activity(issue, before)

    @staticmethod
    def _is_below(issue_id, ancestor_id):
        """Whether a work item is, or descends from, another one"""
        seen = set()
        while issue_id and issue_id not in seen:
            if issue_id == ancestor_id:
                return True
            seen.add(issue_id)
            issue_id = Issue.objects.filter(pk=issue_id).values_list("parent_id", flat=True).first()
        return False
