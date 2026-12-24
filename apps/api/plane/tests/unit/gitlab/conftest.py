# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import itertools
from datetime import timedelta
from urllib.parse import quote

import pytest
from django.utils import timezone

from plane.db.models import (
    GitlabConnection,
    GitlabProjectSync,
    Issue,
    Project,
    ProjectMember,
    State,
    User,
)
from plane.db.models.state import DEFAULT_STATES
from plane.license.utils.encryption import encrypt_data
from plane.tests.factories import UserFactory
from plane.utils.gitlab import sync
from plane.utils.gitlab.client import GitlabError, GitlabTooLarge
from plane.utils.gitlab.sync import GitlabSyncer

TOKEN_USER = {"id": 1, "username": "sync-token", "name": "Sync Token"}
ALICE = {"id": 11, "username": "alice", "name": "Alice", "public_email": "alice@example.com"}
STRANGER = {"id": 12, "username": "stranger", "name": "Stan <Ranger>"}


class FakeGitlab:
    """GitLab, as far as the engine can tell. Counts what is written to it."""

    def __init__(self):
        self.gitlab_projects = {
            project_id: {
                "id": project_id,
                "name": path,
                "path_with_namespace": f"group/{path}",
                "web_url": f"https://gitlab.example.com/group/{path}",
            }
            for project_id, path in ((100, "app"), (200, "sub/docs"))
        }
        self.all_issues = {}
        self.all_notes = {}
        self.all_milestones = []
        self.gitlab_members = [TOKEN_USER, ALICE, STRANGER]
        self.files = {}
        # {(issue id, note id or None): {(user id, name)}}
        self.all_awards = {}
        # {link id: (issue id, issue id, type)}
        self.all_links = {}
        self.parents = {}
        self.writes = []
        # Requests about a single issue
        self.reads = []
        self.failing = {}
        self.ids = itertools.count(1000)

    # --- What a person does in GitLab
    def add_issue(self, project_id=100, **values):
        iid = 1 + sum(issue["project_id"] == project_id for issue in self.all_issues.values())
        issue = {
            "id": next(self.ids),
            "iid": iid,
            "project_id": project_id,
            "web_url": f"{self.gitlab_projects[project_id]['web_url']}/-/issues/{iid}",
            "title": "An issue",
            "description": "",
            "state": "opened",
            "labels": [],
            "assignees": [],
            "milestone": None,
            "due_date": None,
            "confidential": False,
            "issue_type": "issue",
            "author": ALICE,
            "updated_at": timezone.now().isoformat(),
            "time_stats": {"time_estimate": 0, "total_time_spent": 0},
            **values,
        }
        self.all_issues[issue["id"]] = issue
        self.all_notes[issue["id"]] = {}
        return issue

    def edit(self, item, **values):
        item.update({"updated_at": timezone.now().isoformat(), **values})

    def add_note(self, issue, body, author=ALICE, **values):
        note = {
            "id": next(self.ids),
            "body": body,
            "author": author,
            "system": False,
            "internal": False,
            "updated_at": timezone.now().isoformat(),
            **values,
        }
        self.all_notes[issue["id"]][note["id"]] = note
        self.edit(issue)
        return note

    def award(self, issue, name, user=ALICE, note=None):
        """Leaves the dates alone, as GitLab does"""
        self.all_awards.setdefault((issue["id"], note and note["id"]), set()).add((user["id"], name))

    def withdraw(self, issue, name, user=ALICE, note=None):
        self.all_awards[(issue["id"], note and note["id"])].remove((user["id"], name))

    def awards_of(self, issue, note=None):
        return self.all_awards.get((issue["id"], note and note["id"]), set())

    def link(self, one, other, kind="relates_to"):
        link_id = next(self.ids)
        self.all_links[link_id] = (one["id"], other["id"], kind)
        self.edit(one)
        self.edit(other)
        return link_id

    def unlink(self, link_id):
        one, other, _ = self.all_links.pop(link_id)
        self.edit(self.all_issues[one])
        self.edit(self.all_issues[other])

    def upload_file(self, name, content=b"content", project_id=100):
        """Returns the Markdown of a link to it"""
        secret = f"{next(self.ids):032x}"
        self.files[(project_id, secret, name)] = content
        return f"[{name}](/uploads/{secret}/{quote(name)})"

    # --- The client
    def _write(self, name, *args):
        self.writes.append((name, *args))
        if error := self.failing.get(name):
            raise error

    def _find(self, project_id, iid):
        for issue in self.all_issues.values():
            if (issue["project_id"], issue["iid"]) == (project_id, iid):
                return issue
        raise GitlabError("GitLab answered 404", status_code=404)

    def _listed(self, issue):
        notes = self.all_notes[issue["id"]].values()
        return {**issue, "user_notes_count": sum(not note["system"] for note in notes)}

    def projects(self, source_type, source_id):
        return [p for p in self.gitlab_projects.values() if source_type == "group" or p["id"] == source_id]

    def members(self, project_id):
        return self.gitlab_members

    def issues(self, source_type, source_id, updated_after=None):
        for issue in sorted(self.all_issues.values(), key=lambda issue: issue["updated_at"]):
            if issue["project_id"] not in [p["id"] for p in self.projects(source_type, source_id)]:
                continue
            if updated_after is None or issue["updated_at"] >= updated_after.isoformat():
                yield self._listed(issue)

    def source(self, source_type, source_id):
        return {"id": source_id, "full_path": "group"}

    def _details(self, issue):
        def awards(note_id):
            return sorted([user_id, name] for user_id, name in self.all_awards.get((issue["id"], note_id), ()))

        notes = {str(note_id): awards(note_id) for note_id in self.all_notes[issue["id"]] if awards(note_id)}
        found = {"awards": awards(None), "notes": notes, "parent": self.parents.get(issue["id"])}
        return {key: value for key, value in found.items() if value}

    def issue_details(self, project_path, iid):
        (project_id,) = [p["id"] for p in self.gitlab_projects.values() if p["path_with_namespace"] == project_path]
        self.reads.append("issue_details")
        return self._details(self._find(project_id, iid))

    def all_issue_details(self, source_type, path):
        return {issue["id"]: self._details(issue) for issue in self.all_issues.values()}

    def links(self, project_id, iid):
        self.reads.append("links")
        issue_id, found = self._find(project_id, iid)["id"], []
        for link_id, (one, other, kind) in self.all_links.items():
            if issue_id in (one, other):
                partner = self.all_issues[other if issue_id == one else one]
                found.append({**partner, "issue_link_id": link_id, "link_type": kind})
        return found

    def create_link(self, project_id, iid, target_project_id, target_iid):
        self._write("create_link")
        one, other = self._find(project_id, iid), self._find(target_project_id, target_iid)
        pair = {one["id"], other["id"]}
        if self.parents.get(one["id"]) == other["id"] or self.parents.get(other["id"]) == one["id"]:
            return None
        if any({first, second} == pair for first, second, _ in self.all_links.values()):
            return None
        return self.link(one, other)

    def delete_link(self, project_id, iid, link_id):
        self._write("delete_link", link_id)
        self.unlink(link_id)

    def add_award(self, project_id, iid, note_id, name):
        self._write("add_award", name)
        if name == "unknown_to_this_version":
            return False
        issue = self._find(project_id, iid)
        self.award(issue, name, TOKEN_USER, note_id and {"id": note_id})
        return True

    def remove_award(self, project_id, iid, note_id, name, user_id):
        self._write("remove_award", name)
        assert user_id == TOKEN_USER["id"]
        self.withdraw(self._find(project_id, iid), name, TOKEN_USER, note_id and {"id": note_id})

    def issue(self, project_id, iid):
        self.reads.append("issue")
        return self._listed(self._find(project_id, iid))

    def own_issues(self, project_id, created_after):
        return [i for i in self.all_issues.values() if i["project_id"] == project_id and i["author"] == TOKEN_USER]

    def _apply(self, issue, data):
        data = dict(data)
        if "labels" in data:
            data["labels"] = [name for name in data["labels"].split(",") if name]
        if "assignee_ids" in data:
            # GitLab Free keeps only the first
            first = data.pop("assignee_ids")[:1]
            data["assignees"] = [user for user in self.gitlab_members if user["id"] in first]
        if "milestone_id" in data:
            wanted = data.pop("milestone_id")
            data["milestone"] = next((m for m in self.all_milestones if m["id"] == wanted), None)
        if "due_date" in data:
            data["due_date"] = data["due_date"] or None
        if event := data.pop("state_event", None):
            data["state"] = {"close": "closed", "reopen": "opened"}[event]
        self.edit(issue, **data)
        return self._listed(issue)

    def create_issue(self, project_id, data):
        self._write("create_issue", project_id, data)
        return self._apply(self.add_issue(project_id, author=TOKEN_USER), data)

    def update_issue(self, project_id, iid, data):
        self._write("update_issue", project_id, data)
        return self._apply(self._find(project_id, iid), data)

    def notes(self, project_id, iid):
        self.reads.append("notes")
        return [dict(note) for note in self.all_notes[self._find(project_id, iid)["id"]].values()]

    def create_note(self, project_id, iid, body):
        self._write("create_note", body)
        return dict(self.add_note(self._find(project_id, iid), body, author=TOKEN_USER))

    def update_note(self, project_id, iid, note_id, body):
        self._write("update_note", body)
        note = self.all_notes[self._find(project_id, iid)["id"]][note_id]
        self.edit(note, body=body)
        return dict(note)

    def delete_note(self, project_id, iid, note_id):
        self._write("delete_note", note_id)
        if note_id not in self.all_notes[self._find(project_id, iid)["id"]]:
            raise GitlabError("GitLab answered 404", status_code=404)
        del self.all_notes[self._find(project_id, iid)["id"]][note_id]

    def milestones(self, project_id):
        return self.all_milestones

    def create_milestone(self, project_id, data):
        self._write("create_milestone", data)
        self.all_milestones.append({"id": next(self.ids), **data})
        return self.all_milestones[-1]

    def upload(self, project_id, filename, content, content_type):
        self._write("upload", filename)
        secret = f"{next(self.ids):032x}"
        self.files[(project_id, secret, filename)] = content
        return {"url": f"/uploads/{secret}/{filename}"}

    def download_upload(self, project_id, secret, filename, max_bytes=None):
        if (project_id, secret, filename) not in self.files:
            raise GitlabError("GitLab answered 404", status_code=404)
        content = self.files[(project_id, secret, filename)]
        if max_bytes and len(content) > max_bytes:
            raise GitlabTooLarge("The GitLab response is too large")
        return content


@pytest.fixture
def activity(mocker):
    """Tasks the engine queues"""
    mocker.patch("celery.app.task.Task.apply_async")
    return mocker.patch.object(sync.issue_activity, "delay")


@pytest.fixture
def gitlab(mocker, monkeypatch, activity):
    fake = FakeGitlab()
    mocker.patch("plane.utils.gitlab.sync.GitlabClient", return_value=fake)
    # Tests edit and sync right away
    monkeypatch.setattr(sync, "QUIET_PERIOD", timedelta(0))
    return fake


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Beehive", identifier="BEE", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    for state in DEFAULT_STATES:
        State.objects.create(project=project, **state)
    return project


@pytest.fixture
def alice(project):
    user = UserFactory(email="alice@example.com", display_name="alice.plane")
    ProjectMember.objects.create(project=project, member=user, role=15)
    return user


@pytest.fixture
def bot(db):
    return User.objects.create(username="gitlab_bot", email="gitlab_bot@plane.so", display_name="GitLab", is_bot=True)


@pytest.fixture
def mapping(project, workspace, bot):
    connection = GitlabConnection.objects.create(
        workspace=workspace,
        url="https://gitlab.example.com",
        token=encrypt_data("glpat-secret"),
        gitlab_user_id=TOKEN_USER["id"],
        gitlab_username=TOKEN_USER["username"],
        actor=bot,
    )
    return GitlabProjectSync.objects.create(
        project=project,
        connection=connection,
        source_type="group",
        source_id=7,
        source_path="group",
        default_gitlab_project_id=100,
    )


@pytest.fixture
def run(gitlab, mapping):
    """Sync the mapping once, as the task does. Returns the errors."""

    def run_once(full=False):
        syncer = GitlabSyncer(GitlabProjectSync.objects.get(pk=mapping.pk))
        return syncer.run(full=full, details=syncer.read_all_details() if full else None)

    return run_once


@pytest.fixture
def new_work_item(project, mapping, create_user):
    def create(name="A work item", **values):
        issue = Issue(project=project, name=name, **values)
        issue.save(created_by_id=create_user.id)
        return issue

    return create


@pytest.fixture
def linked(gitlab, run, alice, project):
    """A synced pair: (work item, GitLab issue)"""
    gitlab_issue = gitlab.add_issue(title="Linked", description="Hello")
    assert run() == []
    gitlab.writes.clear()
    return Issue.objects.get(project=project, external_id=str(gitlab_issue["id"])), gitlab_issue
