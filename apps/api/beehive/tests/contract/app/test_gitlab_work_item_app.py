# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The GitLab issue of a work item, and its time tracking"""

import json

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from beehive.app.views.gitlab import base as views
from beehive.db.models import (
    GitlabConnection,
    GitlabIssueSync,
    GitlabProjectSync,
    Issue,
    Project,
    ProjectMember,
    Workspace,
    WorkspaceMember,
)
from beehive.license.utils.encryption import encrypt_data
from beehive.tests.factories import UserFactory
from beehive.utils.gitlab.client import GitlabError, GitlabUnavailable

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

WEB_URL = "https://gitlab.example.com/group/app/-/issues/5"


class FakeGitlab:
    """One issue, whose time can be written"""

    def __init__(self):
        self.stats = {"time_estimate": 3600, "total_time_spent": 600}
        self.confidential = False
        self.calls = []
        self.fail = {}

    def _call(self, name, *args):
        self.calls.append(name)
        if name in self.fail:
            raise self.fail[name]

    def issue(self, project_id, iid):
        assert (project_id, iid) == (100, 5)
        self._call("issue")
        return {"confidential": self.confidential, "time_stats": dict(self.stats)}

    def set_time_estimate(self, project_id, iid, seconds):
        self._call("set_time_estimate")
        self.stats["time_estimate"] = seconds
        return dict(self.stats)

    def add_time_spent(self, project_id, iid, seconds):
        self._call("add_time_spent")
        self.stats["total_time_spent"] += seconds
        return dict(self.stats)


@pytest.fixture
def gitlab(mocker):
    fake = FakeGitlab()
    mocker.patch.object(views, "GitlabClient", return_value=fake)
    return fake


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Beehive", identifier="BEE", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def issue(project, create_user):
    issue = Issue(project=project, name="Item")
    issue.save(created_by_id=create_user.id)
    return issue


@pytest.fixture
def link(workspace, project, issue, gitlab):
    connection = GitlabConnection.objects.create(
        project=project,
        url="https://gitlab.example.com",
        token=encrypt_data("glpat-secret"),
        gitlab_user_id=1,
        gitlab_username="sync",
        actor=UserFactory(),
    )
    mapping = GitlabProjectSync.objects.create(
        project=project,
        connection=connection,
        source_type="group",
        source_id=7,
        source_path="group",
        default_gitlab_project_id=100,
        gitlab_project_ids=[100, 200],
    )
    return GitlabIssueSync.objects.create(
        project=project,
        project_sync=mapping,
        issue=issue,
        gitlab_project_id=100,
        gitlab_issue_id=1005,
        gitlab_iid=5,
        url=WEB_URL,
        synced_at=timezone.now(),
        time_estimate=3600,
        time_spent=600,
    )


@pytest.fixture
def url(workspace, project, issue):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/gitlab/"


def client_for(workspace, project=None, role=None):
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    if role:
        ProjectMember.objects.create(project=project, member=user, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    client.user = user
    return client


def stored(link):
    link.refresh_from_db()
    return link.time_estimate, link.time_spent


class TestGet:
    def test_linked(self, session_client, link, url, gitlab):
        response = session_client.get(url)
        assert response.status_code == 200
        assert json.loads(response.content) == {"web_url": WEB_URL, "time_estimate": 3600, "time_spent": 600}
        assert gitlab.calls == []

    def test_not_linked(self, session_client, url):
        response = session_client.get(url)
        assert (response.status_code, response.content) == (200, b"null")

    @pytest.mark.parametrize(
        "case",
        ["mapping off", "disconnected", "gone", "out of reach", "confidential", "never synced", "archived"],
    )
    def test_null_and_not_writable(self, session_client, link, url, gitlab, case):
        mappings, links = GitlabProjectSync.objects.all(), GitlabIssueSync.objects.all()
        change = {
            "mapping off": lambda: mappings.update(is_active=False),
            "disconnected": lambda: GitlabConnection.objects.update(token=""),
            "gone": lambda: links.update(is_deleted_in_gitlab=True),
            "out of reach": lambda: mappings.update(gitlab_project_ids=[200]),
            "confidential": lambda: links.update(is_confidential=True),
            "never synced": lambda: links.update(synced_at=None),
            "archived": lambda: Project.objects.update(archived_at=timezone.now()),
        }
        change[case]()
        response = session_client.get(url)
        assert (response.status_code, response.content) == (200, b"null")
        response = session_client.patch(url, {"time_estimate": 60}, format="json")
        assert response.status_code == 400 and response.data["error"]
        assert gitlab.calls == []

    def test_disconnecting(self, session_client, link, url, workspace, project):
        base = f"/api/workspaces/{workspace.slug}/projects/{project.id}"
        assert session_client.delete(f"{base}/gitlab/connection/").status_code == 204
        assert session_client.get(url).content == b"null"

    def test_confidential_when_included(self, session_client, link, url):
        GitlabIssueSync.objects.update(is_confidential=True)
        GitlabProjectSync.objects.update(include_confidential=True)
        assert json.loads(session_client.get(url).content)["web_url"] == WEB_URL


class TestPermissions:
    @pytest.mark.parametrize("role, get, patch", [(20, 200, 200), (15, 200, 200), (5, 403, 403), (None, 403, 403)])
    def test_roles(self, workspace, project, link, url, gitlab, role, get, patch):
        """The guest may only see their own work items"""
        client = client_for(workspace, project, role)
        assert client.get(url).status_code == get
        assert client.patch(url, {"time_estimate": 60}, format="json").status_code == patch
        assert bool(gitlab.calls) == (patch == 200)

    def test_guest_with_their_own(self, workspace, project, issue, link, url, gitlab):
        client = client_for(workspace, project, 5)
        Issue.objects.filter(pk=issue.pk).update(created_by=client.user)
        assert json.loads(client.get(url).content)["web_url"] == WEB_URL
        assert client.patch(url, {"time_estimate": 60}, format="json").status_code == 403
        assert gitlab.calls == []

    def test_guest_who_may_see_all(self, workspace, project, link, url):
        Project.objects.update(guest_view_all_features=True)
        assert client_for(workspace, project, 5).get(url).status_code == 200

    def test_anonymous(self, link, url):
        assert APIClient().get(url).status_code == 401

    def test_through_another_project_or_workspace(self, workspace, project, issue, link, gitlab):
        own = Project.objects.create(name="Own", identifier="OWN", workspace=workspace)
        elsewhere = Workspace.objects.create(name="Other", slug="other", owner=UserFactory())
        theirs = Project.objects.create(name="P", identifier="P", workspace=elsewhere)
        for slug, project_id, client, code in (
            (workspace.slug, own.id, client_for(workspace, own, 20), 404),
            (elsewhere.slug, theirs.id, client_for(elsewhere, theirs, 20), 404),
            (elsewhere.slug, project.id, client_for(elsewhere, theirs, 20), 403),
            (workspace.slug, project.id, client_for(elsewhere, theirs, 20), 403),
        ):
            url = f"/api/workspaces/{slug}/projects/{project_id}/issues/{issue.id}/gitlab/"
            assert client.get(url).status_code == code
            assert client.patch(url, {"time_estimate": 60}, format="json").status_code == code
        assert gitlab.calls == []


class TestPatch:
    @pytest.mark.parametrize(
        "data, expected",
        [
            ({"time_estimate": 7200}, (7200, 600)),
            ({"time_estimate": 0}, (0, 600)),
            ({"add_time_spent": 1200}, (3600, 1800)),
            ({"add_time_spent": -600}, (3600, 0)),
            ({"time_estimate": 60, "add_time_spent": 60}, (60, 660)),
        ],
    )
    def test_writes(self, session_client, link, url, data, expected):
        updated_at = link.issue.updated_at
        response = session_client.patch(url, data, format="json")
        assert response.status_code == 200
        assert response.data == {"web_url": WEB_URL, "time_estimate": expected[0], "time_spent": expected[1]}
        assert stored(link) == expected and link.time_written_at
        # Nothing for the sync to send
        assert Issue.objects.get().updated_at == updated_at

    @pytest.mark.parametrize(
        "data",
        [
            {},
            {"other": 60},
            {"time_estimate": -60},
            {"time_estimate": 90},
            {"time_estimate": 60.5},
            {"time_estimate": "soon"},
            {"time_estimate": None},
            {"time_estimate": 2**31 + 32},
            {"add_time_spent": 0},
            {"add_time_spent": 61},
            {"add_time_spent": None},
            {"time_estimate": 60, "add_time_spent": 1},
            [60],
        ],
    )
    def test_invalid(self, session_client, link, url, gitlab, data):
        response = session_client.patch(url, data, format="json")
        assert response.status_code == 400 and isinstance(response.data["error"], str)
        assert gitlab.calls == []

    def test_total_below_zero(self, session_client, link, url, gitlab):
        """Checked with what GitLab holds, which changed meanwhile"""
        gitlab.stats["total_time_spent"] = 60
        response = session_client.patch(url, {"time_estimate": 60, "add_time_spent": -120}, format="json")
        assert response.status_code == 400 and "below 0" in response.data["error"]
        assert gitlab.calls == ["issue"] and stored(link) == (3600, 60)

    def test_refused_time_leaves_the_estimate(self, session_client, link, url, gitlab):
        gitlab.fail["add_time_spent"] = GitlabError("GitLab answered 400", status_code=400)
        response = session_client.patch(url, {"time_estimate": 60, "add_time_spent": 60}, format="json")
        assert response.status_code == 400 and response.data == {"error": "GitLab answered 400"}
        assert "set_time_estimate" not in gitlab.calls and stored(link) == (3600, 600)

    def test_second_write_fails(self, session_client, link, url, gitlab):
        gitlab.fail["set_time_estimate"] = GitlabUnavailable("GitLab could not be reached")
        response = session_client.patch(url, {"time_estimate": 60, "add_time_spent": 60}, format="json")
        assert response.status_code == 400
        assert response.data["error"].startswith("The time spent was saved, but not the estimate.")
        assert stored(link) == (3600, 660)

    @pytest.mark.parametrize(
        "error", [GitlabUnavailable("GitLab could not be reached"), GitlabError("GitLab answered 404", 404)]
    )
    def test_unreachable_or_gone(self, session_client, link, url, gitlab, error):
        gitlab.fail["issue"] = error
        response = session_client.patch(url, {"time_estimate": 60}, format="json")
        assert response.status_code == 400 and response.data == {"error": str(error)}
        assert gitlab.calls == ["issue"] and stored(link) == (3600, 600)

    def test_turned_confidential_meanwhile(self, session_client, link, url, gitlab):
        gitlab.confidential = True
        response = session_client.patch(url, {"time_estimate": 60}, format="json")
        assert response.status_code == 400 and gitlab.calls == ["issue"]
