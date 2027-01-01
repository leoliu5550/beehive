# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
The part of the sync that shows a work item's state in GitLab, and takes it from there.

GitLab Free only knows open and closed, so a label stands for the state. An issue therefore has a form its state asks
for: open or closed, with one label or none. Whatever the reason an issue is not in the form of its state, it is put
in it; only what a person changed in GitLab since the last sync changes the state in Beehive.
"""

# Python imports
import logging

# Module imports
from beehive.db.models import GitlabStateLabel, GitlabStateNote, IssueActivity, Label, State
from beehive.utils.gitlab.client import GitlabError
from beehive.utils.gitlab.common import APP_NAME, collect_errors, plain_text
from beehive.utils.gitlab.labels import gitlab_label_name

logger = logging.getLogger("beehive.worker")

CLOSED_GROUPS = ("completed", "cancelled")
STATUS_PREFIX = "status::"


def is_closed(state):
    return state.group in CLOSED_GROUPS


def default_label(state):
    return gitlab_label_name(f"{STATUS_PREFIX}{state.name}")


class StateLabels:
    """Which GitLab label stands for which state of a project"""

    def __init__(self, project_sync, choices=None):
        """choices are {state id: label or None} to be made, on top of those that are stored"""
        self.states = list(State.objects.filter(project_id=project_sync.project_id).order_by("sequence"))
        rows = list(GitlabStateLabel.objects.filter(project_sync=project_sync))
        self.rows = {row.state_id: row for row in rows if row.state_id}
        choices = choices or {}

        # Open and closed say as much as a label would
        plain = {next((state.id for state in self.states if state.default and not is_closed(state)), None)}
        plain.add(next((state.id for state in self.states if state.group == "completed"), None))
        wanted, self.chosen = {}, set()
        for state in self.states:
            row = self.rows.get(state.id)
            chosen = choices.get(state.id) if state.id in choices else row and row.is_chosen and row.label
            if chosen and (chosen != default_label(state) or state.id in plain):
                self.chosen.add(state.id)
                wanted[state.id] = chosen
            elif state.id not in plain:
                named = row.label if row and not row.is_chosen else None
                wanted[state.id] = named or default_label(state)

        # Those that were chosen go first, should two be the same
        self.labels, self.shared = {}, None
        for state in sorted(self.states, key=lambda state: state.id not in self.chosen):
            label = wanted.get(state.id)
            if label in self.labels.values():
                self.shared = label
            elif label:
                self.labels[state.id] = label
        self.by_label = {self.labels[state.id]: state for state in self.states if state.id in self.labels}
        # Not for people to put on work items, also when no longer in use
        self.reserved = {*self.by_label, *(default_label(state) for state in self.states)}
        self.reserved |= {row.label for row in rows if row.label and not row.is_chosen}

    @property
    def renamed(self):
        """States with a label that still has their former name"""
        rows = ((state, self.rows.get(state.id)) for state in self.states)
        return [
            (state, row)
            for state, row in rows
            if row and not row.is_chosen and row.label and row.state_name != state.name
        ]

    @property
    def signature(self):
        return {str(state.id): self.labels.get(state.id) for state in self.states}

    def default(self, closed):
        """The state of an issue that has no label for one, or None"""
        fitting = [state for state in self.states if is_closed(state) == closed]
        first = (state for state in fitting if (state.group == "completed" if closed else state.default))
        return next(first, None) or next(iter(fitting), None)


class StatesMixin:
    @property
    def states(self):
        if self._states is None:
            self._states = StateLabels(self.sync)
        return self._states

    # ---- The labels

    def _save_state_label(self, state, row, **values):
        if row is None:
            GitlabStateLabel.objects.get_or_create(
                project=self.project, project_sync=self.sync, state=state, defaults=values
            )
            return
        # Unless an admin has chosen another one meanwhile
        GitlabStateLabel.objects.filter(pk=row.pk, label=row.label, is_chosen=row.is_chosen).update(**values)

    def sync_state_labels(self, remote):
        """Follow renamed states and renamed labels. remote are the labels GitLab has, by id, and is updated."""
        names = {label["name"] for label in remote.values()}
        for row in self.label_rows.values():
            name = remote.get(row.gitlab_label_id, {}).get("name", row.gitlab_name)
            state = self.states.by_label.get(row.gitlab_name)
            if state and name != row.gitlab_name and row.gitlab_name not in names and name not in self.states.by_label:
                # Renamed in GitLab
                self._save_state_label(state, self.states.rows.get(state.id), label=name, state_name=state.name)
                self._states = None
        for state, row in self.states.renamed:
            with collect_errors(self._label_errors, f"label {row.label}"):
                name = default_label(state)
                if self.states.by_label.get(name, state).id != state.id:
                    # Taken by the choice for another state
                    name = ""
                old = [label for label in remote.values() if label["name"] == row.label and not label["is_inherited"]]
                for label in sorted(old, key=lambda label: -self._depth(*label.get("owner", ("", None)))):
                    if name and name != row.label:
                        self._rename_state_label(label, name)
                self._save_state_label(state, row, label=name, state_name=state.name)
        self._states = None
        for state in self.states.states:
            if state.id in self.states.labels and state.id not in self.states.rows:
                self._save_state_label(state, None, label=self.states.labels[state.id], state_name=state.name)
            elif state.id in self.states.labels and not self.states.rows[state.id].label:
                self._save_state_label(
                    state,
                    self.states.rows[state.id],
                    label=self.states.labels[state.id],
                    state_name=state.name,
                )
        self._states = None

    def _rename_state_label(self, label, name):
        if "owner" not in label:
            raise GitlabError("GitLab did not say which project the label belongs to, so it was not renamed")
        try:
            answer = self.client.update_label(*label["owner"], label["id"], {"new_name": name})
        except GitlabError as e:
            if e.status_code not in (400, 409, 422):
                raise
            # There is one of that name, which is used instead
            return
        if answer:
            label["name"] = answer["name"]

    # ---- The state GitLab shows

    def _statuses(self, gitlab_label_ids):
        """{label id: state} of the labels that stand for a state"""
        found = {}
        for label_id in gitlab_label_ids:
            row = self.label_rows.get(label_id)
            if row and (state := self.states.by_label.get(row.gitlab_name)):
                found[label_id] = state
        return found

    def _latest(self, statuses, gitlab_issue):
        """The one of several labels that was added last"""
        if len(statuses) > 1:
            for event in reversed(self._events(self.client.label_events, gitlab_issue)):
                if event["action"] == "add" and (event.get("label") or {}).get("id") in statuses:
                    return event["label"]["id"]
        return min(statuses, key=lambda label_id: statuses[label_id].sequence)

    @staticmethod
    def _events(read, gitlab_issue):
        try:
            return read(gitlab_issue["project_id"], gitlab_issue["iid"])
        except GitlabError as e:
            # The state is synced without them
            logger.warning(f"GitLab sync: the events of an issue were not read: {e}")
            return []

    def _state_of_new(self, gitlab_issue):
        """The state for an issue that is new to Beehive"""
        closed = gitlab_issue["state"] == "closed"
        statuses = self._statuses(self.gitlab_values(gitlab_issue)["labels"])
        fitting = {label_id: state for label_id, state in statuses.items() if is_closed(state) == closed}
        return fitting[self._latest(fitting, gitlab_issue)] if fitting else self.states.default(closed)

    def _state_change(self, old, gitlab_issue, current, is_changed_in_plane):
        """
        What a person did to the state in GitLab since the last sync: (the state it asks for, what tells who it was),
        or None. old is what GitLab held then, current the state in Beehive.
        """
        closed = gitlab_issue["state"] == "closed"
        before, now = self._statuses(old["labels"]), self._statuses(self.gitlab_values(gitlab_issue)["labels"])
        is_flipped = old["state"] != gitlab_issue["state"]
        added, removed = now.keys() - before.keys(), before.keys() - now.keys()
        # Open or closed beats a label that contradicts it
        fitting = {label_id: state for label_id, state in now.items() if is_closed(state) == closed}
        flip = [("state", closed)] if is_flipped else []
        # Except one just put on an issue that was open all along, as a board does: it asks to close the issue
        asking = fitting if closed or is_flipped else now
        if new := {label_id: state for label_id, state in asking.items() if label_id in added}:
            label_id = self._latest(new, gitlab_issue)
            return new[label_id], [("add", {label_id}), *flip]
        kept = current if current and is_closed(current) == closed else None
        if is_flipped:
            if fitting:
                return fitting[self._latest(fitting, gitlab_issue)], flip
            # Changed on both sides, to the same as far as GitLab can tell
            return (kept if is_changed_in_plane and kept else self.states.default(closed)), flip
        if added:
            return kept or self.states.default(closed), []
        if removed:
            if fitting:
                return fitting[self._latest(fitting, gitlab_issue)], [("remove", removed)]
            # Deleting a label takes it off every issue, and says nothing about any of them
            removed = {
                label_id for label_id in removed if self.client.label("project", gitlab_issue["project_id"], label_id)
            }
            if removed:
                return self.states.default(closed), [("remove", removed)]
        return None

    def _state_form(self, state, gitlab_issue, former):
        """
        What an issue lacks to show a state: (name of the label to add or None, labels to take off, state event or
        None). former are the ids of the labels that last stood for its state, if the choice of labels has changed.
        """
        if state is None:
            return None, [], None
        wanted = self.states.labels.get(state.id)
        present = {label["id"]: label for label in gitlab_issue["labels"]}
        statuses = self._statuses(present)
        right = {label_id for label_id, shown in statuses.items() if shown.id == state.id}
        wrong = [label for label_id, label in present.items() if label_id in {*statuses, *former} - right]
        event = None
        if is_closed(state) != (gitlab_issue["state"] == "closed"):
            event = "close" if is_closed(state) else "reopen"
        return (wanted if not right else None), wrong, event

    def _shows_state(self, link, gitlab_issue):
        return self._state_form(link.issue.state, gitlab_issue, link.snapshot.get("status") or []) == (None, [], None)

    def _state_label(self, state, gitlab_project_id):
        name = self.states.labels[state.id]
        rows = [row for row in self.label_rows.values() if row.gitlab_name == name]
        return self._gitlab_label(rows, name, state.color, gitlab_project_id)

    # ---- Who changed it in GitLab

    def _who_changed_state(self, reasons, gitlab_issue):
        """Who made the change _state_change found: (Beehive user id or None, name in GitLab), or None when unknown"""
        for kind, what in reasons:
            if kind == "state":
                events = self._events(self.client.state_events, gitlab_issue)
                matching = [event for event in events if event["state"] == ("closed" if what else "reopened")]
            else:
                events = self._events(self.client.label_events, gitlab_issue)
                matching = [
                    event
                    for event in events
                    if event["action"] == kind and (event.get("label") or {}).get("id") in what
                ]
            if matching and (user := matching[-1].get("user")):
                try:
                    user_id = self._plane_user_id(gitlab_issue["project_id"], user)
                except GitlabError as e:
                    logger.warning(f"GitLab sync: the members of a project were not read: {e}")
                    user_id = None
                return user_id, user["name"]
        return None

    # ---- Who changed it in Beehive

    def _state_note(self, issue, old_state_id):
        """What to tell GitLab of a state changed in Beehive, or None"""
        old = State.all_state_objects.filter(pk=old_state_id, project=self.project).first() if old_state_id else None
        if old is None or issue.state is None:
            return None
        activities = IssueActivity.objects.filter(issue=issue, field="state").select_related("actor")
        last = activities.order_by("-created_at").first()
        # It can come later than the change
        author = last.actor if last and last.new_identifier == issue.state_id else None
        if author is None and issue.updated_by and not issue.updated_by.is_bot:
            author = issue.updated_by
        names = [plain_text(state.name) or "-" for state in (old, issue.state)]
        return f"**{self._author_name(author)}** ({APP_NAME}) changed the state: {names[0]} → {names[1]}"

    def _add_state_note(self, link, body):
        """Have a note posted. Stored before that, so that it is recognised should the answer be lost."""
        row = GitlabStateNote(project=self.project, issue_sync=link, body=body)
        row.save(created_by_id=self.bot_id)
        self._new_state_notes.add(row.pk)

    def _state_notes(self, link, notes):
        """
        {note id: row or None} of the notes that tell of a state and are no comments, also those of another mapping.
        One by the token's user that only reads like one was linked as a comment, or is not waited for.
        """
        rows = list(
            GitlabStateNote.objects.filter(issue_sync__gitlab_issue_id=link.gitlab_issue_id).select_related(
                "issue_sync"
            )
        )
        found = {row.note_id: row for row in rows if row.note_id in notes}
        comments = set(link.comment_syncs.values_list("note_id", flat=True))
        for row in rows:
            if row.note_id is None and row.pk not in self._new_state_notes:
                for note_id, note in notes.items():
                    if (
                        note_id not in found
                        and note_id not in comments
                        and note["body"] == row.body
                        and note["author"]["id"] == self.connection.gitlab_user_id
                    ):
                        found[note_id] = row
                        break
        return found

    def _send_state_notes(self, link, found):
        """Post the notes that wait. found are those that are there."""
        there = {row.pk: note_id for note_id, row in found.items()}
        for row in GitlabStateNote.objects.filter(issue_sync=link, note_id__isnull=True).order_by("created_at"):
            note_id = there.get(row.pk)
            if note_id is None:
                note_id = self.client.create_note(link.gitlab_project_id, link.gitlab_iid, row.body)["id"]
            self._save_link(row, note_id=note_id)
            self._new_state_notes.discard(row.pk)

    # ---- Mappings from before states had labels

    def _upgrade_snapshot(self, link, gitlab_issue):
        """
        Bring what an older version remembered of an issue to the form of today. It held names of labels, and only
        whether an issue was open. Returns whether it did.
        """
        plane, gitlab = link.snapshot["plane"], link.snapshot["gitlab"]
        if plane.get("state") not in ("opened", "closed"):
            return False
        issue = link.issue
        ids = {label["name"]: label["id"] for label in gitlab_issue["labels"]}
        for row in self.label_rows.values():
            ids.setdefault(row.gitlab_name, row.gitlab_label_id)
        labels = {ids[name] for name in gitlab.get("labels") or [] if name in ids}

        since = link.synced_at or link.updated_at
        is_changed = issue.state is not None and is_closed(issue.state) != (plane["state"] == "closed")
        if not is_changed:
            edits = IssueActivity.objects.filter(issue=issue, field="state", created_at__gt=since)
            is_changed = edits.exclude(actor_id=self.bot_id).exists()
        statuses = self._statuses([label["id"] for label in gitlab_issue["labels"]])
        closed = gitlab_issue["state"] == "closed"
        fitting = {label_id for label_id, state in statuses.items() if is_closed(state) == closed}
        # A label for a state counts as just added, unless Beehive has a newer state. One that contradicts open or
        # closed never does: it may be old, and must not close the issue.
        labels = labels | statuses.keys() if is_changed else (labels | statuses.keys()) - fitting
        named = Label.objects.filter(workspace_id=self.project.workspace_id, name__in=plane.get("labels") or [])
        named = [label for label in named if label.project_id in (None, self.project.id)]
        link.snapshot = {
            **link.snapshot,
            "plane": {
                **plane,
                # Not known which, so no note can tell of the change
                "state": "" if is_changed or issue.state_id is None else str(issue.state_id),
                "labels": sorted(str(label.id) for label in named),
            },
            "gitlab": {**gitlab, "labels": sorted(labels)},
        }
        return True
