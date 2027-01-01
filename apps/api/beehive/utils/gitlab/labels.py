# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
The part of the sync that keeps labels the same on both sides.

Every label GitLab has for the mapping has a row, which remembers what each side held after its last sync. Issues
remember the ids of their labels, so that renaming a label is no edit of the issues it is on. A label stays one label
in Beehive however many GitLab projects have one of that name.
"""

# Python imports
import re

# Django imports
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

# Module imports
from beehive.db.models import GitlabIssueSync, GitlabLabelSync, IssueLabel, Label
from beehive.utils.cache import invalidate_cache_directly
from beehive.utils.gitlab.client import GitlabError
from beehive.utils.gitlab.common import FATAL, collect_errors

# Labels that say which GitLab project a new work item goes to. They stay in Beehive.
ROUTING_PREFIX = "gitlab:"
DEFAULT_COLOR = "#6b7280"
COLOR = re.compile(r"\A#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})\Z")


def gitlab_label_name(name):
    """The name a label gets in GitLab, which separates labels by commas"""
    return name.replace(",", " ").strip()[:255] or "-"


def gitlab_color(color):
    return color if COLOR.match(color or "") else DEFAULT_COLOR


class LabelsMixin:
    # ---- What is known of GitLab's labels

    @property
    def label_rows(self):
        """{GitLab label id: GitlabLabelSync}"""
        if self._label_rows is None:
            rows = GitlabLabelSync.objects.filter(project_sync=self.sync).select_related("label")
            self._label_rows = {row.gitlab_label_id: row for row in rows}
        return self._label_rows

    def _is_reserved(self, name):
        """Whether a label of this name is not one for people to put on work items"""
        return name.startswith(ROUTING_PREFIX) or name in self.states.reserved

    def _label_of(self, gitlab_label_id):
        """The Beehive label that a GitLab label is shown as, or None"""
        row = self.label_rows.get(gitlab_label_id)
        if row is None or row.is_status or self._is_reserved(row.gitlab_name):
            return None
        return row.label if row.label and row.label.deleted_at is None else None

    def _labels_of(self, gitlab_label_ids):
        """The ids of the Beehive labels that GitLab labels are shown as"""
        return {str(label.id) for label in map(self._label_of, gitlab_label_ids) if label}

    def _plane_label_ids(self, issue):
        """The labels of a work item that GitLab is told of"""
        labels = IssueLabel.objects.filter(issue=issue, label__deleted_at__isnull=True)
        found = labels.values_list("label_id", "label__name")
        return sorted({str(label_id) for label_id, name in found if not self._is_reserved(gitlab_label_name(name))})

    def _still_labels(self, label_ids):
        """Those of a snapshot, without what was deleted since or became a state's label: neither edits a work item"""
        found = Label.objects.filter(pk__in=label_ids).values_list("id", "name") if label_ids else ()
        return {str(label_id) for label_id, name in found if not self._is_reserved(gitlab_label_name(name))}

    def _know_labels(self, gitlab_issue):
        """Have a row for every label of an issue"""

        def unknown():
            return [
                label
                for label in gitlab_issue["labels"]
                if label["id"] not in self.label_rows and not label["name"].startswith(ROUTING_PREFIX)
            ]

        if unknown():
            with collect_errors(self._label_errors, "labels"):
                self.sync_labels()
        for label in unknown():
            # GitLab does not list it. Without an owner it is never changed there.
            self._add_label({**label, "is_inherited": True})

    # ---- Reading

    def labels_changed_in_plane(self):
        """Whether a label or state was edited in Beehive, or a choice of state labels, since labels were last synced"""
        rows = GitlabLabelSync.objects.filter(project_sync=self.sync, is_dismissed=False).exclude(
            # At rest, and so is the label
            Q(owner_type="project") & ~Q(owner_id__in=list(self.projects))
        )
        edited = Q(label__isnull=True) | Q(label__deleted_at__isnull=False) | ~Q(label__name=F("plane_name"))
        edited |= Q(label__project__isnull=False) & ~Q(label__color=F("plane_color"))
        if rows.filter(edited, is_status=False).exists():
            return True
        names = rows.values_list("gitlab_name", "is_status")
        return bool(self.states.renamed) or any(self._is_reserved(name) != is_status for name, is_status in names)

    def sync_labels(self):
        """
        Bring the labels of the source to both sides. Failures of single labels go to _label_errors. GitLab gives labels
        no date, so all of them are read; that is why this is not part of every sync.
        """
        self._are_labels_read = True
        ours, inherited = self.client.labels(self.sync.source_type, self.sync.source_id)
        remote = {label["id"]: {**label, "is_inherited": False} for label in ours}
        remote.update({label["id"]: {**label, "is_inherited": True} for label in inherited})
        # Also what issues were found with: those have a row by now, or must not get one
        remote = {label_id: label for label_id, label in remote.items() if not label["name"].startswith(ROUTING_PREFIX)}
        self._find_owners(remote)
        self._label_rows = None
        self._usable_labels.clear()
        self.sync_state_labels(remote)

        errors = self._label_errors
        self._unrenamed = set()
        for label_id, row in sorted(self.label_rows.items(), key=self._renaming_order):
            if label_id in remote:
                with collect_errors(errors, f"label {row.gitlab_name}"):
                    self._sync_label(row, remote[label_id], remote)
        for label_id, label in remote.items():
            if label_id not in self.label_rows:
                with collect_errors(errors, f"label {label['name']}"):
                    self._add_label(label)
        # Last, as what looks missing may have been replaced: GitLab gives a promoted label a new id
        for label_id, row in list(self.label_rows.items()):
            if label_id not in remote:
                with collect_errors(errors, f"label {row.gitlab_name}"):
                    self._sync_missing_label(row, remote)
        if self._are_labels_changed:
            self._are_labels_changed = False
            path = f"/api/workspaces/{self.project.workspace.slug}/labels/"
            invalidate_cache_directly(path=path, user=False, multiple=True)

    def _depth(self, owner_type, owner_id):
        """How far down the owner of a label is. GitLab refuses a label the name that one further up has."""
        if owner_type != "group":
            return 1000
        if owner_id == self.sync.source_id:
            return 0
        if (owner_type, owner_id) not in self._depths:
            try:
                depth = self.client.source("group", owner_id)["full_path"].count("/")
            except FATAL:
                raise
            except GitlabError:
                depth = 1
            self._depths[(owner_type, owner_id)] = depth
        return self._depths[(owner_type, owner_id)]

    def _renaming_order(self, item):
        """Of several labels with one name, those further down are renamed first"""
        _, row = item
        is_renamed = row.label and row.label.name != row.plane_name and self._siblings(row)
        return -self._depth(row.owner_type, row.owner_id) if is_renamed else 0

    def _find_owners(self, remote):
        """Set the owner of the labels whose owner is not known yet, as far as it can be found"""
        known = {label_id: row for label_id, row in self.label_rows.items() if row.owner_type}
        for label_id, label in remote.items():
            if "owner" not in label and label_id in known:
                label["owner"] = (known[label_id].owner_type, known[label_id].owner_id)
        missing = [label_id for label_id, label in remote.items() if "owner" not in label]
        try:
            if any(not remote[label_id]["is_inherited"] for label_id in missing):
                self._set_owners(remote, missing, self.client.label_owners(self._source_path()))
            if any(remote[label_id]["is_inherited"] for label_id in missing):
                for group_id in self._groups_above():
                    found = self.client.own_group_labels(group_id)
                    self._set_owners(remote, missing, {label["id"]: ("group", group_id) for label in found})
        except FATAL:
            raise
        except GitlabError as e:
            # They can be used all the same
            self._label_errors.append(("owners of labels", e))

    @staticmethod
    def _set_owners(remote, label_ids, owners):
        for label_id in label_ids:
            if label_id in owners:
                remote[label_id]["owner"] = owners[label_id]

    def _groups_above(self):
        """The ids of the groups the source is in, from the nearest"""
        source = self.client.source(self.sync.source_type, self.sync.source_id)
        namespace = source.get("namespace") or {}
        parent = namespace.get("id") if namespace.get("kind") == "group" else source.get("parent_id")
        found = []
        while parent and parent not in found:
            found.append(parent)
            try:
                parent = self.client.source("group", parent).get("parent_id")
            except GitlabError as e:
                if e.status_code not in (403, 404):
                    raise
                # Its labels can be used without access to the group
                return found[:-1]
        return found

    # ---- One label

    def _save_row(self, row, seen=None, /, **values):
        """Remember what both sides hold. seen is the label as GitLab gives it."""
        if seen:
            values.update(
                gitlab_name=seen["name"],
                gitlab_color=seen.get("color") or "",
                gitlab_description=seen.get("description") or "",
            )
            if "is_inherited" in seen:
                values["is_inherited"] = seen["is_inherited"]
            if "owner" in seen:
                values["owner_type"], values["owner_id"] = seen["owner"]
        shown = values.get("label", row.label)
        if shown and shown.deleted_at is None:
            values.update(plane_name=shown.name, plane_color=shown.color)
        if row._state.adding or any(getattr(row, key) != value for key, value in values.items()):
            for key, value in values.items():
                setattr(row, key, value)
            if row._state.adding:
                row.save(created_by_id=self.bot_id)
            else:
                row.save(disable_auto_set_user=True, update_fields=[*values, "updated_at"])

    @staticmethod
    def _save_values(row, **values):
        for key, value in values.items():
            setattr(row, key, value)
        GitlabLabelSync.objects.filter(pk=row.pk).update(**values, updated_at=timezone.now())

    def _drop_row(self, row):
        """Forget a label GitLab no longer has"""
        for link in self._links_with(row):
            labels = [label_id for label_id in link.snapshot["gitlab"]["labels"] if label_id != row.gitlab_label_id]
            self._update_snapshot(link, {}, {"labels": labels})
        row.delete(soft=False)
        self.label_rows.pop(row.gitlab_label_id, None)

    def _siblings(self, row):
        """The other GitLab labels that are the same label in Beehive"""
        if row.label_id is None:
            return []
        return [other for other in self.label_rows.values() if other is not row and other.label_id == row.label_id]

    def _links_with(self, row):
        """The links of issues that had a label at their last sync"""
        links = GitlabIssueSync.objects.filter(project_sync=self.sync, issue__isnull=False)
        return list(links.filter(snapshot__gitlab__labels__contains=[row.gitlab_label_id]))

    def _named_label(self, name):
        """The Beehive label of a name. One of the workspace also counts, but one of the project is preferred."""
        of_workspace = Q(project__isnull=True, workspace_id=self.project.workspace_id)
        labels = Label.objects.filter(Q(project=self.project) | of_workspace, name=name)
        return labels.order_by(F("project").asc(nulls_last=True)).first()

    def _create_label(self, name, color, description):
        label = Label(
            name=name,
            color=color or DEFAULT_COLOR,
            description=description or "",
            project=self.project,
            workspace_id=self.project.workspace_id,
        )
        label.save(created_by_id=self.bot_id)
        self._are_labels_changed = True
        return label

    def _edit_label(self, label, **values):
        """Change a label in Beehive, and what is known of it: the other GitLab labels it stands for are no edits"""
        changed = {key: value for key, value in values.items() if getattr(label, key) != value}
        if not changed:
            return
        with transaction.atomic():
            for key, value in changed.items():
                setattr(label, key, value)
            label.save(disable_auto_set_user=True, update_fields=[*changed, "updated_at"])
            for row in self.label_rows.values():
                if row.label_id == label.id:
                    for key, value in changed.items():
                        setattr(row.label, key, value)
                    seen = {f"plane_{key}": value for key, value in changed.items() if key != "description"}
                    self._save_values(row, **seen)
        self._are_labels_changed = True

    def _add_label(self, label):
        """Bring in a label of GitLab. Returns its row."""
        row = GitlabLabelSync(project=self.project, project_sync=self.sync, gitlab_label_id=label["id"])
        with transaction.atomic():
            if self._is_reserved(label["name"]):
                self._save_row(row, label, is_status=True)
                if (known := self._named_label(label["name"])) and known.project_id:
                    # From before the name was one of a state
                    self._retire_label(known)
            else:
                self._show_label(row, label)
        self.label_rows[row.gitlab_label_id] = row
        return row

    def _show_label(self, row, label):
        """Link a label of GitLab to the Beehive label of its name, which is created if there is none"""
        found = self._named_label(label["name"])
        is_new_to_gitlab = found and not any(
            other.label_id == found.id for other in self.label_rows.values() if other is not row
        )
        if found is None:
            found = self._create_label(label["name"], label.get("color"), label.get("description"))
        elif is_new_to_gitlab and found.project_id:
            values = {"color": label["color"]} if label.get("color") else {}
            self._edit_label(found, **values, description=label.get("description") or found.description)
        self._save_row(row, label, label=found, is_status=False, is_dismissed=False)

    def _put_on_work_items(self, row, old=None):
        """
        Have the work items of the issues with a label wear the label it is now shown as, rather than old. That is no
        edit of them.
        """
        for link in self._links_with(row):
            shown = self._labels_of(link.snapshot["gitlab"]["labels"])
            labels = IssueLabel.objects.filter(issue_id=link.issue_id)
            snapshot = set(link.snapshot["plane"].get("labels") or [])
            with transaction.atomic():
                if old and str(old.id) not in shown:
                    labels.filter(label=old).delete()
                    snapshot.discard(str(old.id))
                if row.label and not labels.filter(label=row.label).exists():
                    IssueLabel(issue_id=link.issue_id, label=row.label, project=self.project).save(
                        created_by_id=self.bot_id
                    )
                if row.label:
                    snapshot.add(str(row.label_id))
                self._update_snapshot(link, {"labels": sorted(snapshot)}, {})

    def _drop_label_unless_used(self, label):
        """Delete a Beehive label that GitLab no longer has, unless a work item has it that GitLab does not know"""
        if label.project_id and not IssueLabel.objects.filter(label=label, issue__deleted_at__isnull=True).exists():
            label.delete()
            self._are_labels_changed = True

    def _retire_label(self, label):
        """A label that now stands for a state leaves the work items it is on"""
        if label and label.deleted_at is None:
            IssueLabel.objects.filter(label=label, project=self.project).delete()
            if label.project_id:
                label.delete()
            self._are_labels_changed = True

    def _sync_label(self, row, label, remote):
        """Sync a label that GitLab has. remote are all it has."""
        if self._is_reserved(label["name"]):
            if not row.is_status:
                self._retire_label(row.label)
            self._save_row(row, label, label=None, is_status=True, is_dismissed=False)
            return
        if row.is_status:
            # No longer of a state. The issues are relabelled, so it is not put on their work items.
            self._show_label(row, label)
            return
        if row.is_dismissed:
            self._save_row(row, label)
            return
        held = (row.gitlab_name, row.gitlab_color, row.gitlab_description)
        is_edited = held != (label["name"], label.get("color") or "", label.get("description") or "")
        if row.label is None or row.label.deleted_at:
            if label["is_inherited"]:
                self._save_row(row, label, label=None, is_dismissed=True)
            elif is_edited:
                # An edit beats a deletion
                row.label = None
                self._show_label(row, label)
                self._put_on_work_items(row)
            else:
                self._delete_in_gitlab(row, label)
                if row.gitlab_label_id not in self.label_rows:
                    del remote[row.gitlab_label_id]
            return
        if row.label.project_id is None:
            # Labels of the workspace are matched by their names, and left alone
            if row.label.name != label["name"]:
                old = row.label
                self._show_label(row, label)
                self._put_on_work_items(row, old)
            else:
                self._save_row(row, label)
            return
        self._sync_name_and_color(row, label, remote)

    def _sync_name_and_color(self, row, label, remote):
        shown = row.label
        is_renamed = shown.name != row.plane_name
        is_recolored = shown.color != row.plane_color
        # GitLab wins when both were changed
        if label["name"] != row.gitlab_name:
            if label["name"] != shown.name:
                self._rename_in_plane(row, label, remote)
                shown = row.label
            is_renamed = False
        if label.get("color") != row.gitlab_color:
            self._edit_label(shown, color=label["color"])
            is_recolored = False
        if (label.get("description") or "") != row.gitlab_description:
            self._edit_label(shown, description=label.get("description") or "")
        if label["is_inherited"]:
            # One that is also ours took the change along, and this one is a label of its own again
            is_shared = any(not other.is_inherited for other in self._siblings(row))
            if is_renamed:
                self._rename_in_plane(row, label, remote, is_split=is_shared)
            if is_recolored and not is_shared:
                self._edit_label(row.label, color=label["color"])
        elif is_renamed or is_recolored:
            label = self._edit_in_gitlab(row, label, remote, is_renamed, is_recolored)
        self._save_row(row, label)

    def _rename_in_plane(self, row, label, remote, is_split=False):
        """Give the Beehive label the name it has in GitLab. With is_split only for this GitLab label."""
        old, name = row.label, label["name"]
        target = self._named_label(name)
        # Those that did not get the new name stay the label they are
        others = [
            other for other in self._siblings(row) if remote.get(other.gitlab_label_id, {}).get("name", name) != name
        ]
        if target is None and not others and not is_split:
            self._edit_label(old, name=name)
            return
        if target is None:
            target = self._create_label(name, label.get("color"), label.get("description"))
        self._save_row(row, label=target)
        self._put_on_work_items(row, old)
        if not any(other.label_id == old.id for other in self.label_rows.values()):
            self._drop_label_unless_used(old)

    def _edit_in_gitlab(self, row, label, remote, is_renamed, is_recolored):
        """Bring a new name or colour from Beehive to GitLab. Returns the label as GitLab now has it."""
        if not row.owner_type and "owner" not in label:
            raise GitlabError("GitLab did not say which project the label belongs to, so it was not changed")
        owner = label.get("owner") or (row.owner_type, row.owner_id)
        if is_renamed and row.label_id in self._unrenamed:
            raise GitlabError("Not renamed before the label of that name further down is")
        data = {}
        name = gitlab_label_name(row.label.name)
        if is_renamed and self._is_reserved(name):
            # Not a name for an ordinary label
            self._restore_name(row, label)
        elif is_renamed and name != label["name"]:
            data["new_name"] = name
        if is_recolored and COLOR.match(row.label.color or "") and row.label.color != label["color"]:
            data["color"] = row.label.color
        if not data:
            return label
        try:
            answer = self.client.update_label(*owner, row.gitlab_label_id, data)
        except GitlabError as e:
            if "new_name" in data:
                self._unrenamed.add(row.label_id)
            if e.status_code in (400, 409, 422):
                if any(other.gitlab_name == data.get("new_name") for other in self._siblings(row)):
                    # One further up has the name already, so this one can only be a label of its own
                    self._rename_in_plane(row, label, remote, is_split=True)
                    return label
                # Refused for what it is, so it would be refused again
                self._restore_name(row, label)
                self._edit_label(row.label, color=label["color"])
                self._save_row(row, label)
            raise
        if answer is None:
            raise GitlabError("The label is gone")
        return {**label, **{key: answer[key] for key in ("name", "color", "description")}}

    def _restore_name(self, row, label):
        if self._named_label(label["name"]) is None:
            self._edit_label(row.label, name=label["name"])

    def _delete_in_gitlab(self, row, label):
        # Deleting the Beehive project, or the workspace, deletes its labels as well
        in_use = self._settings_unchanged().filter(
            project__deleted_at__isnull=True, project__archived_at__isnull=True, workspace__deleted_at__isnull=True
        )
        if not in_use.exists():
            return
        owner = label.get("owner") or (row.owner_type and (row.owner_type, row.owner_id))
        if not owner:
            raise GitlabError("GitLab did not say which project the label belongs to, so it was not deleted")
        self.client.delete_label(*owner, row.gitlab_label_id)
        self._drop_row(row)

    # ---- Labels that are no longer in GitLab

    def _is_gone(self, row):
        """Whether GitLab deleted a label, rather than being unable to show it"""
        if row.owner_type == "project":
            if row.owner_id not in self.projects:
                return False
        elif not row.owner_type:
            return False
        if self.client.label(row.owner_type, row.owner_id, row.gitlab_label_id):
            return False
        # Read after the label: it would also be missing without access to its owner
        try:
            owner = self.client.source(row.owner_type, row.owner_id)
        except GitlabError as e:
            if e.status_code in (403, 404):
                return False
            raise
        if owner.get("archived") or owner.get("issues_enabled") is False:
            return False
        if row.owner_type == "project":
            return True
        # Another source may have been chosen, or the source moved
        path, source_path = f"{owner['full_path']}/", f"{self._source_path()}/"
        return path.startswith(source_path) or source_path.startswith(path)

    def _sync_missing_label(self, row, remote):
        if any(other.gitlab_label_id in remote for other in self._siblings(row)):
            # Still a label in Beehive, and issues tell for themselves that they no longer have this one
            if not self._links_with(row) and self._is_gone(row):
                self._drop_row(row)
            return
        if not self._is_gone(row):
            return
        label = row.label if row.label and row.label.deleted_at is None and not row.is_status else None
        if label is None:
            self._drop_row(row)
            return
        links = self._links_with(row)
        is_edited = label.project_id and (label.name, label.color) != (row.plane_name, row.plane_color)
        for link in links:
            labels = [label_id for label_id in link.snapshot["plane"].get("labels") or [] if label_id != str(label.id)]
            if is_edited:
                # An edit beats a deletion: it is created again for the issues that had it
                self._save_link(link, synced_at=None)
            else:
                IssueLabel.objects.filter(issue_id=link.issue_id, label=label).delete()
            self._update_snapshot(link, {"labels": labels}, {})
        self._drop_row(row)
        if not is_edited:
            self._drop_label_unless_used(label)

    # ---- Putting labels on issues

    def _usable_label(self, row, gitlab_project_id):
        """The label as an issue of the project can have it, or None"""
        key = (gitlab_project_id, row.gitlab_label_id)
        if key not in self._usable_labels:
            self._usable_labels[key] = self.client.label("project", gitlab_project_id, row.gitlab_label_id)
        return self._usable_labels[key]

    def _gitlab_label(self, rows, name, color, gitlab_project_id, description=""):
        """
        A label for an issue of a project: one of rows, or the one of that name, or a new one in the source.
        GitLab would create an unknown one on its own, but in the project and in a colour of its choice.
        """
        for row in sorted(rows, key=lambda row: (row.owner_type == "project", row.gitlab_label_id)):
            if label := self._usable_label(row, gitlab_project_id):
                return label
        label = self.client.find_label("project", gitlab_project_id, name)
        if label is None:
            owner = (self.sync.source_type, self.sync.source_id)
            data = {"name": name, "color": gitlab_color(color)}
            if description:
                data["description"] = description
            try:
                label = {**self.client.create_label(*owner, data), "owner": owner, "is_inherited": False}
            except GitlabError as e:
                if e.status_code != 409:
                    raise
                # Made meanwhile
                label = self.client.find_label("project", gitlab_project_id, name)
                if label is None:
                    raise
        self._usable_labels[(gitlab_project_id, label["id"])] = label
        if label["id"] not in self.label_rows:
            if "owner" not in label and label.get("is_project_label"):
                label = {**label, "owner": ("project", gitlab_project_id), "is_inherited": False}
            # The owner of others is found when labels are read the next time
            self._add_label({"is_inherited": True, **label})
        return label

    def _label_for_gitlab(self, label_id, gitlab_project_id):
        """GitLab's label for a Beehive label on an issue of the project"""
        label = Label.objects.get(pk=label_id)
        rows = [row for row in self.label_rows.values() if row.label_id == label.id]
        found = self._gitlab_label(
            rows, gitlab_label_name(label.name), label.color, gitlab_project_id, label.description
        )
        row = self.label_rows[found["id"]]
        if row.label_id != label.id and not self._is_reserved(found["name"]):
            # Dismissed before, or it goes by another name in Beehive
            replaced = row.label if row.label and row.label.deleted_at is None else None
            self._save_row(row, label=label, is_dismissed=False)
            self._put_on_work_items(row, replaced)
            if replaced and not any(other.label_id == replaced.id for other in self.label_rows.values()):
                self._drop_label_unless_used(replaced)
        return found

    def _label_changes(self, label_ids, gitlab_issue, gitlab_project_id):
        """(labels to add to an issue, labels to take off) for it to have the Beehive labels label_ids"""
        present = {label["id"]: label for label in gitlab_issue["labels"]}
        shown = self._labels_of(present)
        add = [self._label_for_gitlab(label_id, gitlab_project_id) for label_id in label_ids if label_id not in shown]
        # Those that Beehive does not show are not Beehive's to remove
        remove = [
            label
            for label in present.values()
            if (known := self._label_of(label["id"])) and str(known.id) not in label_ids
        ]
        return add, remove

    def _set_labels(self, issue, gitlab_label_ids):
        """Have a work item wear what its issue does"""
        wanted = {label.id for label in map(self._label_of, gitlab_label_ids) if label}
        current = IssueLabel.objects.filter(issue=issue, label__deleted_at__isnull=True)
        for label_id, name in list(current.values_list("label_id", "label__name")):
            if label_id not in wanted and not self._is_reserved(gitlab_label_name(name)):
                current.filter(label_id=label_id).delete()
        for label_id in wanted - set(current.values_list("label_id", flat=True)):
            IssueLabel(issue=issue, label_id=label_id, project=self.project).save(created_by_id=self.bot_id)
