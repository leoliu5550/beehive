# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import itertools
from datetime import timedelta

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
from plane.utils.gitlab.client import GitlabError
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
        self.writes = []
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

    def issue(self, project_id, iid):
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

    def download_upload(self, project_id, secret, filename):
        return self.files[(project_id, secret, filename)]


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
        return GitlabSyncer(GitlabProjectSync.objects.get(pk=mapping.pk)).run(full=full)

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
