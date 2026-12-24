# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json

import pytest
from rest_framework.test import APIClient

from plane.app.views.gitlab import base as views
from plane.db.models import (
    GitlabConnection,
    GitlabIssueSync,
    GitlabProjectSync,
    GitlabStateLabel,
    Issue,
    Label,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.db.models.state import DEFAULT_STATES
from plane.license.utils.encryption import decrypt_data
from plane.tests.factories import UserFactory
from plane.utils.gitlab.client import GitlabError

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

TOKEN = "glpat-very-secret"
URL = "https://gitlab.example.com"
APP = {"id": 100, "name": "App", "path_with_namespace": "group/app", "web_url": f"{URL}/group/app"}
DOCS = {"id": 200, "name": "Docs", "path_with_namespace": "group/docs", "web_url": f"{URL}/group/docs"}
GROUP = {"id": 7, "name": "Group", "full_path": "group", "web_url": f"{URL}/groups/group"}


@pytest.fixture
def gitlab(mocker):
    client_class = mocker.patch.object(views, "GitlabClient")
    client = client_class.return_value
    client.client_class = client_class
    client.me.return_value = {"id": 1, "username": "sync"}
    client.token_scopes.return_value = ["api"]
    client.source.side_effect = lambda source_type, source_id: GROUP if source_type == "group" else APP
    client.projects.return_value = [APP, DOCS]
    client.search_sources.return_value = [APP]
    return client


@pytest.fixture
def sync_task(mocker):
    return mocker.patch.object(views.sync_gitlab_mapping, "delay")


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Beehive", identifier="BEE", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def connection_url(workspace):
    return f"/api/workspaces/{workspace.slug}/gitlab/connection/"


@pytest.fixture
def mapping_url(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/gitlab-sync/"


@pytest.fixture
def connection(session_client, gitlab, connection_url):
    response = session_client.post(connection_url, {"url": URL, "token": TOKEN}, format="json")
    assert response.status_code == 201
    return GitlabConnection.objects.get()


@pytest.fixture
def mapping(session_client, connection, mapping_url, sync_task):
    response = session_client.put(mapping_url, GROUP_MAPPING, format="json")
    assert response.status_code == 200
    sync_task.reset_mock()
    return GitlabProjectSync.objects.get()


GROUP_MAPPING = {"source_type": "group", "source_id": 7, "default_gitlab_project_id": 100}


def client_for(workspace=None, workspace_role=None, project=None, project_role=None):
    user = UserFactory()
    if workspace_role:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=workspace_role)
    if project_role:
        ProjectMember.objects.create(project=project, member=user, role=project_role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


class TestConnection:
    def test_not_connected_is_null(self, session_client, connection_url):
        response = session_client.get(connection_url)
        assert (response.status_code, response.content) == (200, b"null")

    def test_connect(self, session_client, gitlab, connection_url, workspace):
        response = session_client.post(connection_url, {"url": f"{URL}/", "token": TOKEN}, format="json")
        assert response.status_code == 201
        connection = GitlabConnection.objects.get()
        expected = {"id": str(connection.id), "url": URL, "gitlab_username": "sync"}
        assert json.loads(response.content) == expected
        assert json.loads(session_client.get(connection_url).content) == expected
        gitlab.client_class.assert_called_with(URL, TOKEN)
        assert TOKEN not in connection.token and decrypt_data(connection.token) == TOKEN
        bot = connection.actor
        assert bot.is_bot and bot.bot_type == "GITLAB_SYNC"
        assert not WorkspaceMember.objects.filter(member=bot).exists()
        members = session_client.get(f"/api/workspaces/{workspace.slug}/members/")
        assert str(bot.id) not in members.content.decode()

        again = session_client.post(connection_url, {"url": URL, "token": TOKEN}, format="json")
        assert again.status_code == 400

    @pytest.mark.parametrize("web_url, host", [(None, "beehive.invalid"), (URL, "gitlab.example.com")])
    def test_the_bots_email_is_of_this_server_or_of_none(
        self, session_client, gitlab, connection_url, settings, web_url, host
    ):
        settings.WEB_URL = web_url
        session_client.post(connection_url, {"url": URL, "token": TOKEN}, format="json")
        assert GitlabConnection.objects.get().actor.email.endswith(f"@{host}")

    @pytest.mark.parametrize(
        "data",
        [
            {},
            {"url": URL},
            {"token": TOKEN},
            {"url": "ftp://gitlab.example.com", "token": TOKEN},
            {"url": "gitlab.example.com", "token": TOKEN},
            {"url": "https://user:pass@gitlab.example.com", "token": TOKEN},
            {"url": "https://gitlab.example.com:port", "token": TOKEN},
            {"url": URL, "token": "line\nbreak"},
            {"url": URL, "token": "tökén"},
        ],
    )
    def test_invalid_input(self, session_client, gitlab, connection_url, data):
        response = session_client.post(connection_url, data, format="json")
        assert response.status_code == 400
        assert isinstance(response.data["error"], str)
        gitlab.me.assert_not_called()

    def test_refused_by_gitlab(self, session_client, gitlab, connection_url):
        gitlab.me.side_effect = GitlabError("GitLab answered 401 to GET user")
        response = session_client.post(connection_url, {"url": URL, "token": TOKEN}, format="json")
        assert response.status_code == 400
        assert response.data == {"error": "GitLab answered 401 to GET user"}
        assert not GitlabConnection.objects.exists()

    def test_token_without_the_api_scope(self, session_client, gitlab, connection_url):
        gitlab.token_scopes.return_value = ["read_api"]
        response = session_client.post(connection_url, {"url": URL, "token": TOKEN}, format="json")
        assert response.status_code == 400 and "api" in response.data["error"]

    def test_change_token(self, session_client, gitlab, connection, connection_url):
        gitlab.me.return_value = {"id": 2, "username": "other"}
        response = session_client.patch(connection_url, {"token": "glpat-new"}, format="json")
        assert response.status_code == 200 and response.data["gitlab_username"] == "other"
        connection.refresh_from_db()
        assert decrypt_data(connection.token) == "glpat-new" and connection.gitlab_user_id == 2

    def test_new_url_needs_the_token_again(self, session_client, gitlab, connection, connection_url):
        gitlab.client_class.reset_mock()
        response = session_client.patch(connection_url, {"url": "https://evil.example.com"}, format="json")
        assert response.status_code == 400
        # The stored token was not sent there
        gitlab.client_class.assert_not_called()
        data = {"url": "https://other.example.com", "token": TOKEN}
        assert session_client.patch(connection_url, data, format="json").status_code == 200

    def test_other_server_is_refused_while_mappings_exist(self, session_client, mapping, connection_url):
        data = {"url": "https://other.example.com", "token": TOKEN}
        assert session_client.patch(connection_url, data, format="json").status_code == 400
        same = {"url": "http://gitlab.example.com", "token": TOKEN}
        assert session_client.patch(connection_url, same, format="json").status_code == 200

    def test_patch_without_a_connection(self, session_client, gitlab, connection_url):
        assert session_client.patch(connection_url, {"token": TOKEN}, format="json").status_code == 404

    def test_disconnect_and_reconnect_keeps_the_links(
        self, session_client, mapping, connection_url, mapping_url, project
    ):
        issue = Issue.objects.create(project=project, name="Linked")
        GitlabIssueSync.objects.create(
            project=project, project_sync=mapping, issue=issue, gitlab_issue_id=1, gitlab_project_id=100, gitlab_iid=1
        )
        assert session_client.delete(connection_url).status_code == 204
        assert session_client.get(connection_url).content == b"null"
        assert GitlabConnection.objects.get().token == ""
        assert session_client.get(mapping_url).data["is_active"] is False
        refused = session_client.put(mapping_url, GROUP_MAPPING, format="json")
        assert refused.status_code == 400

        session_client.post(connection_url, {"url": URL, "token": TOKEN}, format="json")
        response = session_client.put(mapping_url, GROUP_MAPPING, format="json")
        assert response.data["id"] == mapping.id and response.data["is_active"] is True
        assert GitlabIssueSync.objects.filter(project_sync=mapping).count() == 1

    def test_connecting_to_another_server_drops_the_mappings(
        self, session_client, mapping, connection_url, mapping_url
    ):
        session_client.delete(connection_url)
        data = {"url": "https://other.example.com", "token": TOKEN}
        assert session_client.post(connection_url, data, format="json").status_code == 201
        assert session_client.get(mapping_url).content == b"null"

    @pytest.mark.parametrize("role, get, write", [(20, 200, 400), (15, 200, 403), (5, 403, 403), (None, 403, 403)])
    def test_permissions(self, gitlab, connection_url, workspace, role, get, write):
        client = client_for(workspace, role)
        assert client.get(connection_url).status_code == get
        assert client.post(connection_url, {}, format="json").status_code == write
        assert client.patch(connection_url, {}, format="json").status_code == (404 if role == 20 else 403)
        assert client.delete(connection_url).status_code == (204 if role == 20 else 403)

    def test_signed_out(self, api_client, connection_url):
        assert api_client.get(connection_url).status_code == 401


class TestSources:
    @pytest.fixture
    def urls(self, workspace):
        base = f"/api/workspaces/{workspace.slug}/gitlab"
        return [f"{base}/sources/?type=project&search=ap", f"{base}/groups/7/projects/"]

    def test_lists(self, session_client, gitlab, connection, urls):
        sources, projects = (session_client.get(url) for url in urls)
        app = {"id": 100, "name": "App", "full_path": "group/app", "web_url": f"{URL}/group/app"}
        assert sources.data == [app]
        gitlab.search_sources.assert_called_once_with("project", "ap")
        assert [project["id"] for project in projects.data] == [100, 200]
        gitlab.projects.assert_called_once_with("group", 7)

    def test_groups(self, session_client, gitlab, connection, workspace):
        gitlab.search_sources.return_value = [GROUP]
        response = session_client.get(f"/api/workspaces/{workspace.slug}/gitlab/sources/?type=group")
        assert response.data == [{"id": 7, "name": "Group", "full_path": "group", "web_url": f"{URL}/groups/group"}]

    def test_invalid(self, session_client, workspace, urls, gitlab):
        assert session_client.get(f"/api/workspaces/{workspace.slug}/gitlab/sources/").status_code == 400
        assert session_client.get(urls[0]).status_code == 400

    @pytest.mark.parametrize(
        "workspace_role, project_role, expected",
        [(20, None, 200), (15, 20, 403), (15, 15, 403), (15, None, 403), (None, None, 403)],
    )
    def test_permissions(self, gitlab, connection, workspace, project, urls, workspace_role, project_role, expected):
        """The token sees the groups of all projects, so a project admin may not look through them"""
        client = client_for(workspace, workspace_role, project, project_role)
        assert [client.get(url).status_code for url in urls] == [expected, expected]
        assert gitlab.search_sources.called is gitlab.projects.called is (expected == 200)

    def test_a_project_admin_gets_the_projects_of_their_own_group(self, workspace, project, mapping, urls):
        client = client_for(workspace, 15, project, 20)
        response = client.get(urls[1])
        assert [found["id"] for found in response.data] == [100, 200]
        assert client.get(urls[0]).status_code == 403
        assert client.get(f"/api/workspaces/{workspace.slug}/gitlab/groups/8/projects/").status_code == 403
        # Neither the members of the project nor the admins of other projects
        assert client_for(workspace, 15, project, 15).get(urls[1]).status_code == 403
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        assert client_for(workspace, 15, other, 20).get(urls[1]).status_code == 403
        # The source is a project that has the number of the group
        GitlabProjectSync.objects.update(source_type="project")
        assert client.get(urls[1]).status_code == 403

    @pytest.mark.parametrize("model", [ProjectMember, WorkspaceMember])
    def test_a_project_admin_who_left(self, workspace, project, mapping, urls, model):
        client = client_for(workspace, 15, project, 20)
        model.objects.exclude(member=workspace.owner).update(is_active=False)
        assert client.get(urls[1]).status_code == 403

    def test_admin_of_a_project_elsewhere(self, connection, urls):
        other = Workspace.objects.create(name="Other", slug="other", owner=UserFactory())
        other_project = Project.objects.create(name="P", identifier="P", workspace=other)
        client = client_for(other, 20, other_project, 20)
        assert [client.get(url).status_code for url in urls] == [403, 403]


class TestMapping:
    def test_no_mapping_is_null(self, session_client, mapping_url):
        response = session_client.get(mapping_url)
        assert (response.status_code, response.content) == (200, b"null")

    def test_group(self, session_client, connection, mapping_url, sync_task, project):
        response = session_client.put(mapping_url, GROUP_MAPPING, format="json")
        assert response.status_code == 200
        mapping = GitlabProjectSync.objects.get()
        assert json.loads(response.content) == {
            "id": str(mapping.id),
            "source_type": "group",
            "source_id": 7,
            "source_path": "group",
            "default_gitlab_project_id": 100,
            "include_confidential": False,
            "sync_new_items_by_default": True,
            "is_active": True,
            "last_synced_at": None,
            "last_error": "",
        }
        assert set(Label.objects.filter(project=project).values_list("name", flat=True)) == {
            "gitlab:group/app",
            "gitlab:group/docs",
        }
        sync_task.assert_called_once_with(str(mapping.id))

    def test_project(self, session_client, connection, mapping_url, sync_task, project):
        data = {"source_type": "project", "source_id": 100, "default_gitlab_project_id": 999}
        response = session_client.put(mapping_url, data, format="json")
        assert response.data["default_gitlab_project_id"] == 100
        assert response.data["source_path"] == "group/app"
        assert not Label.objects.filter(project=project).exists()

    @pytest.mark.parametrize(
        "data",
        [
            {},
            {"source_type": "user", "source_id": 7},
            {"source_type": "group", "source_id": 7},
            {"source_type": "group", "source_id": "x", "default_gitlab_project_id": 100},
            {"source_type": "group", "source_id": 7, "default_gitlab_project_id": 999},
        ],
    )
    def test_invalid(self, session_client, connection, mapping_url, sync_task, data):
        response = session_client.put(mapping_url, data, format="json")
        assert response.status_code == 400 and isinstance(response.data["error"], str)
        assert not GitlabProjectSync.objects.exists()
        sync_task.assert_not_called()

    def test_source_not_found(self, session_client, gitlab, connection, mapping_url):
        gitlab.source.side_effect = GitlabError("GitLab answered 404 to GET groups/7")
        assert session_client.put(mapping_url, GROUP_MAPPING, format="json").status_code == 400

    def test_not_connected(self, session_client, gitlab, mapping_url):
        assert session_client.put(mapping_url, GROUP_MAPPING, format="json").status_code == 400

    def test_edit_keeps_progress_unless_more_issues_come_in_reach(
        self, session_client, mapping, mapping_url, sync_task
    ):
        GitlabProjectSync.objects.update(cursor="2026-01-01T00:00:00Z", last_error="old")
        session_client.put(mapping_url, {**GROUP_MAPPING, "default_gitlab_project_id": 200}, format="json")
        mapping.refresh_from_db()
        assert mapping.cursor and mapping.default_gitlab_project_id == 200 and mapping.last_error == ""
        session_client.put(mapping_url, {**GROUP_MAPPING, "include_confidential": True}, format="json")
        mapping.refresh_from_db()
        assert mapping.cursor is None and mapping.include_confidential is True

    def test_turn_off(self, session_client, mapping, mapping_url, sync_task):
        assert session_client.delete(mapping_url).status_code == 204
        assert session_client.get(mapping_url).data["is_active"] is False
        assert session_client.post(f"{mapping_url}run/").status_code == 400
        session_client.put(mapping_url, {**GROUP_MAPPING, "is_active": False}, format="json")
        sync_task.assert_not_called()

    def test_run(self, session_client, mapping, mapping_url, sync_task):
        response = session_client.post(f"{mapping_url}run/")
        assert (response.status_code, response.content) == (202, b"")
        sync_task.assert_called_once_with(str(mapping.id))

    def test_run_without_a_mapping(self, session_client, mapping_url):
        assert session_client.post(f"{mapping_url}run/").status_code == 404

    @pytest.mark.parametrize("role, get, write", [(20, 200, 200), (15, 200, 403), (5, 403, 403), (None, 403, 403)])
    def test_permissions(self, workspace, project, mapping, mapping_url, sync_task, role, get, write):
        client = client_for(workspace, 15, project, role)
        assert client.get(mapping_url).status_code == get
        assert client.put(mapping_url, GROUP_MAPPING, format="json").status_code == write
        assert client.post(f"{mapping_url}run/").status_code == (202 if role == 20 else 403)
        assert client.delete(mapping_url).status_code == (204 if role == 20 else 403)

    @pytest.mark.parametrize(
        "source",
        [{"source_id": 8}, {"source_type": "project"}, {"source_type": "project", "source_id": 100}],
    )
    def test_a_project_admin_cannot_choose_the_source(
        self, gitlab, workspace, project, mapping, mapping_url, sync_task, source
    ):
        client = client_for(workspace, 15, project, 20)
        gitlab.reset_mock()
        for is_active in (True, False):
            GitlabProjectSync.objects.update(is_active=is_active)
            response = client.put(mapping_url, {**GROUP_MAPPING, **source}, format="json")
            assert response.status_code == 403
        # GitLab's answer would tell whether the source exists
        gitlab.source.assert_not_called()
        sync_task.assert_not_called()
        mapping.refresh_from_db()
        assert (mapping.source_type, mapping.source_id, mapping.source_path) == ("group", 7, "group")

    def test_a_project_admin_cannot_connect_the_project(
        self, gitlab, connection, workspace, project, mapping_url, sync_task
    ):
        client = client_for(workspace, 15, project, 20)
        assert client.put(mapping_url, GROUP_MAPPING, format="json").status_code == 403
        assert not GitlabProjectSync.objects.exists()
        # A workspace admin who is only a member of the project can
        admin = client_for(workspace, 20, project, 15)
        assert admin.put(mapping_url, GROUP_MAPPING, format="json").status_code == 200

    def test_a_project_admin_can_change_the_other_options(self, workspace, project, mapping, mapping_url, sync_task):
        client = client_for(workspace, 15, project, 20)
        changed = {**GROUP_MAPPING, "default_gitlab_project_id": 200, "is_active": False}
        assert client.put(mapping_url, changed, format="json").status_code == 200
        mapping.refresh_from_db()
        assert (mapping.default_gitlab_project_id, mapping.is_active) == (200, False)
        # Start it again, run it and stop it
        assert client.put(mapping_url, GROUP_MAPPING, format="json").data["is_active"] is True
        assert client.post(f"{mapping_url}run/").status_code == 202
        assert client.delete(mapping_url).status_code == 204
        assert client.put(mapping_url, GROUP_MAPPING, format="json").data["is_active"] is True

    def test_a_project_admin_can_only_switch_confidential_off(
        self, session_client, workspace, project, mapping, mapping_url, sync_task
    ):
        client = client_for(workspace, 15, project, 20)
        confidential = {**GROUP_MAPPING, "include_confidential": True}
        assert client.put(mapping_url, confidential, format="json").status_code == 403
        assert GitlabProjectSync.objects.get().include_confidential is False
        assert session_client.put(mapping_url, confidential, format="json").status_code == 200
        # It is on, so they can change other options without switching it off
        assert client.put(mapping_url, confidential, format="json").status_code == 200
        assert client.put(mapping_url, GROUP_MAPPING, format="json").data["include_confidential"] is False
        assert client.put(mapping_url, confidential, format="json").status_code == 403

    def test_the_source_changed_while_a_project_admin_saved(
        self, gitlab, workspace, project, mapping, mapping_url, sync_task
    ):
        """They would have put back what a workspace admin had just taken from them"""

        def change_the_source(source_type, source_id):
            GitlabProjectSync.objects.update(source_id=8, source_path="new")
            return GROUP

        gitlab.source.side_effect = change_the_source
        client = client_for(workspace, 15, project, 20)
        assert client.put(mapping_url, GROUP_MAPPING, format="json").status_code == 403
        mapping.refresh_from_db()
        assert (mapping.source_id, mapping.source_path) == (8, "new")

    def test_another_workspaces_project(self, session_client, mapping, workspace, sync_task):
        """Neither through the project's own workspace nor through one's own"""
        victim = mapping.project
        attacker_workspace = Workspace.objects.create(name="Other", slug="other", owner=UserFactory())
        attacker_project = Project.objects.create(name="P", identifier="P", workspace=attacker_workspace)
        client = client_for(attacker_workspace, 20, attacker_project, 20)
        for slug in (workspace.slug, attacker_workspace.slug):
            url = f"/api/workspaces/{slug}/projects/{victim.id}/gitlab-sync/"
            assert client.get(url).status_code == 403
            assert client.put(url, GROUP_MAPPING, format="json").status_code == 403
            assert client.post(f"{url}run/").status_code == 403
            assert client.delete(url).status_code == 403
        # Their own project cannot use the other workspace's connection
        own = f"/api/workspaces/{attacker_workspace.slug}/projects/{attacker_project.id}/gitlab-sync/"
        assert client.put(own, GROUP_MAPPING, format="json").status_code == 400
        assert GitlabProjectSync.objects.get().is_active is True


def test_the_token_is_never_returned(session_client, mapping, connection_url, mapping_url, workspace):
    stored = GitlabConnection.objects.get().token
    responses = [
        session_client.get(connection_url),
        session_client.patch(connection_url, {"token": TOKEN}, format="json"),
        session_client.get(mapping_url),
        session_client.put(mapping_url, GROUP_MAPPING, format="json"),
        session_client.get(f"/api/workspaces/{workspace.slug}/gitlab/sources/?type=project"),
    ]
    for response in responses:
        assert response.status_code == 200
        assert TOKEN not in response.content.decode() and stored not in response.content.decode()


def test_the_bot_can_own_comments(session_client, mapping, workspace, project):
    from plane.db.models import IssueComment

    issue = Issue.objects.create(project=project, name="Item")
    bot = User.objects.get(is_bot=True)
    IssueComment.objects.create(issue=issue, project=project, actor=bot, comment_html="<p>Hi</p>")
    response = session_client.get(
        f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/history/?activity_type=issue-comment"
    )
    assert response.status_code == 200
    assert response.data[0]["actor_detail"]["display_name"] == "GitLab"


class TestLabels:
    @pytest.fixture
    def url(self, mapping_url, mapping):
        return f"{mapping_url}labels/"

    def test_list(self, session_client, gitlab, url):
        gitlab.search_labels.return_value = [
            {"id": 1, "name": "Doing", "color": "#ff0000", "is_inherited": True, "description": "x"},
            {"id": 2, "name": "Doing", "color": "#00ff00", "is_inherited": False, "description": "x"},
            {"id": 3, "name": "corporate", "color": "#0000ff", "is_inherited": True, "description": "x"},
            {"id": 4, "name": "gitlab:team", "color": "#0000ff", "is_inherited": False, "description": "x"},
        ]
        response = session_client.get(url, {"search": " do "})
        assert response.status_code == 200
        assert response.json() == [
            {"name": "Doing", "color": "#ff0000", "is_inherited": False},
            {"name": "corporate", "color": "#0000ff", "is_inherited": True},
        ]
        gitlab.search_labels.assert_called_once_with("group", 7, "do")

    def test_unreachable(self, session_client, gitlab, url):
        gitlab.search_labels.side_effect = GitlabError("GitLab could not be reached")
        response = session_client.get(url)
        assert (response.status_code, response.json()) == (400, {"error": "GitLab could not be reached"})

    def test_not_connected(self, session_client, gitlab, url, connection):
        GitlabConnection.objects.update(token="")
        assert session_client.get(url).status_code == 400
        gitlab.search_labels.assert_not_called()


class TestStates:
    @pytest.fixture
    def states(self, project):
        return {values["name"]: State.objects.create(project=project, **values) for values in DEFAULT_STATES}

    @pytest.fixture
    def url(self, mapping_url, mapping, states):
        return f"{mapping_url}states/"

    @staticmethod
    def read(response, states):
        assert response.status_code == 200, response.json()
        names = {str(state.id): name for name, state in states.items()}
        return [(names[item["state_id"]], item["label"], item["is_default"]) for item in response.json()]

    DEFAULTS = [
        ("Backlog", None, True),
        ("Todo", "status::Todo", True),
        ("In Progress", "status::In Progress", True),
        ("Done", None, True),
        ("Cancelled", "status::Cancelled", True),
    ]

    def patch(self, client, url, states, **labels):
        choices = [
            {"state_id": str(states[name.replace("_", " ")].id), "label": label} for name, label in labels.items()
        ]
        return client.patch(url, {"states": choices}, format="json")

    def test_defaults(self, session_client, url, states):
        assert self.read(session_client.get(url), states) == self.DEFAULTS

    def test_choose_and_go_back(self, session_client, gitlab, url, states, sync_task, mapping):
        gitlab.find_label.return_value = {"id": 1, "name": "Doing"}
        response = self.patch(session_client, url, states, In_Progress="Doing", Backlog="Later")
        assert self.read(response, states) == [
            ("Backlog", "Later", False),
            self.DEFAULTS[1],
            ("In Progress", "Doing", False),
            *self.DEFAULTS[3:],
        ]
        assert self.read(session_client.get(url), states)[2] == ("In Progress", "Doing", False)
        sync_task.assert_called_once_with(str(mapping.id))
        # Two trade labels
        response = self.patch(session_client, url, states, In_Progress="Later", Backlog="Doing")
        assert self.read(response, states)[0] == ("Backlog", "Doing", False)
        response = self.patch(session_client, url, states, In_Progress=None, Backlog=None)
        assert self.read(response, states) == self.DEFAULTS

    def test_the_default_name_is_the_default(self, session_client, gitlab, url, states):
        response = self.patch(session_client, url, states, Todo="status::Todo", Cancelled=None)
        assert self.read(response, states) == self.DEFAULTS
        assert not GitlabStateLabel.objects.exists()
        gitlab.find_label.assert_not_called()

    @pytest.mark.parametrize(
        "labels, error",
        [
            ({"Todo": "Doing", "Backlog": "Doing"}, "share"),
            ({"Backlog": "status::Todo"}, "share"),
            ({"Todo": "gitlab:group/app"}, "where new work items go"),
            ({"Todo": "unknown"}, "GitLab has no label unknown"),
            ({"Todo": ""}, "Give the id"),
            ({"Todo": "a,b"}, "Give the id"),
            ({"Todo": "x" * 256}, "Give the id"),
        ],
    )
    def test_refused(self, session_client, gitlab, url, states, sync_task, labels, error):
        gitlab.find_label.return_value = None
        response = self.patch(session_client, url, states, **labels)
        assert response.status_code == 400 and error in response.json()["error"]
        assert not GitlabStateLabel.objects.exists()
        sync_task.assert_not_called()

    @pytest.mark.parametrize("data", [{}, {"states": []}, {"states": "x"}, {"states": [{"label": "x"}]}, []])
    def test_invalid(self, session_client, url, data):
        response = session_client.patch(url, data, format="json")
        assert response.status_code == 400 and isinstance(response.json()["error"], str)

    def test_a_state_of_another_project(self, session_client, gitlab, url, workspace):
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        state = State.objects.create(project=other, name="Theirs", color="#000000")
        response = session_client.patch(url, {"states": [{"state_id": str(state.id), "label": "x"}]}, format="json")
        assert (response.status_code, response.json()) == (400, {"error": "The project has no such state"})

    def test_unreachable(self, session_client, gitlab, url, states):
        gitlab.find_label.side_effect = GitlabError("GitLab could not be reached")
        response = self.patch(session_client, url, states, Todo="Doing")
        assert (response.status_code, response.json()) == (400, {"error": "GitLab could not be reached"})


@pytest.mark.parametrize("path", ["labels/", "states/"])
def test_who_may_use_labels_and_states(gitlab, mapping, mapping_url, workspace, project, path):
    gitlab.search_labels.return_value = []
    url = mapping_url + path
    outsider = client_for(workspace, 15)
    guest = client_for(workspace, 5, project, 5)
    member = client_for(workspace, 15, project, 15)
    assert outsider.get(url).status_code == 403
    assert guest.get(url).status_code == 403
    response = member.get(url)
    assert response.status_code == 200 and TOKEN not in response.content.decode()
    if path == "states/":
        for client in (outsider, guest, member):
            assert client.patch(url, {"states": []}, format="json").status_code == 403
    assert APIClient().get(url).status_code in (401, 403)


@pytest.mark.parametrize("path", ["labels/", "states/"])
def test_labels_and_states_without_a_mapping(session_client, connection, mapping_url, path):
    assert session_client.get(mapping_url + path).status_code == 404


def test_labels_and_states_under_another_workspace(session_client, mapping, project, create_user):
    other = Workspace.objects.create(name="Other", slug="other", owner=create_user)
    WorkspaceMember.objects.create(workspace=other, member=create_user, role=20)
    for path in ("labels/", "states/"):
        response = session_client.get(f"/api/workspaces/other/projects/{project.id}/gitlab-sync/{path}")
        assert response.status_code in (403, 404)
