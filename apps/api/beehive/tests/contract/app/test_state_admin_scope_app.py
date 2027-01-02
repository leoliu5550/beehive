# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for project state endpoints: authorization, CRUD, and default-state handling.

State configuration (create, edit, delete, set default) is project-admin-only, matching
the project settings UI. ``partial_update`` used to allow [ADMIN, MEMBER, GUEST], and
because ``default`` was writable it also let them switch the project's default state.
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from beehive.db.models import Issue, State
from beehive.tests.factories import ProjectFactory, ProjectMemberFactory, UserFactory, WorkspaceMemberFactory

ADMIN, MEMBER, GUEST = 20, 15, 5


def _states_url(slug, project_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/states/"


def _state_url(slug, project_id, pk):
    return f"/api/workspaces/{slug}/projects/{project_id}/states/{pk}/"


def _client_for(workspace, project, *, workspace_role, project_role):
    user = UserFactory()
    WorkspaceMemberFactory(workspace=workspace, member=user, role=workspace_role)
    ProjectMemberFactory(project=project, member=user, role=project_role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(db, workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="ST")
    ProjectMemberFactory(project=project, member=create_user, role=ADMIN)
    return project


@pytest.fixture
def default_state(project):
    return State.objects.create(name="Todo", color="#000000", group="unstarted", default=True, project=project)


@pytest.fixture
def state(project):
    return State.objects.create(name="Backlog", color="#60646C", group="backlog", project=project)


@pytest.mark.contract
@pytest.mark.django_db
class TestStateWriteAdminScope:
    @pytest.mark.parametrize("role", [GUEST, MEMBER])
    def test_non_admin_cannot_patch_state(self, workspace, project, state, role):
        client = _client_for(workspace, project, workspace_role=role, project_role=role)
        response = client.patch(
            _state_url(workspace.slug, project.id, state.id), {"name": "Renamed", "default": True}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
        state.refresh_from_db()
        assert (state.name, state.default) == ("Backlog", False)

    def test_project_admin_can_patch_state(self, workspace, project, state):
        client = _client_for(workspace, project, workspace_role=MEMBER, project_role=ADMIN)
        response = client.patch(_state_url(workspace.slug, project.id, state.id), {"name": "Renamed"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        state.refresh_from_db()
        assert state.name == "Renamed"

    def test_workspace_admin_in_project_can_patch_state(self, workspace, project, state):
        client = _client_for(workspace, project, workspace_role=ADMIN, project_role=MEMBER)
        response = client.patch(_state_url(workspace.slug, project.id, state.id), {"name": "Renamed"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_patch_cannot_set_default(self, session_client, workspace, project, default_state, state):
        response = session_client.patch(
            _state_url(workspace.slug, project.id, state.id), {"default": True}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert list(State.objects.filter(project=project, default=True)) == [default_state]

    def test_mark_as_default_moves_the_default(self, session_client, workspace, project, default_state, state):
        response = session_client.post(f"{_state_url(workspace.slug, project.id, state.id)}mark-default/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert list(State.objects.filter(project=project, default=True)) == [state]

    def test_mark_as_default_unknown_state_404s(self, session_client, workspace, project, default_state):
        response = session_client.post(f"{_state_url(workspace.slug, project.id, uuid4())}mark-default/")
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert list(State.objects.filter(project=project, default=True)) == [default_state]


@pytest.mark.contract
@pytest.mark.django_db
class TestStateCrudEndpoints:
    def test_list_states_flat_and_grouped(self, session_client, workspace, project, default_state, state):
        flat = session_client.get(_states_url(workspace.slug, project.id))
        assert flat.status_code == status.HTTP_200_OK
        assert {item["name"] for item in flat.data} == {"Todo", "Backlog"}
        assert all("order" in item for item in flat.data)

        grouped = session_client.get(f"{_states_url(workspace.slug, project.id)}?grouped=true")
        assert grouped.status_code == status.HTTP_200_OK
        assert set(grouped.data.keys()) == {"unstarted", "backlog"}

    def test_create_state_and_reject_duplicate_or_triage(self, session_client, workspace, project):
        created = session_client.post(
            _states_url(workspace.slug, project.id),
            {"name": "In Review", "color": "#123456", "group": "started", "default": True},
            format="json",
        )
        assert created.status_code == status.HTTP_200_OK, created.data
        assert created.data["name"] == "In Review"
        assert created.data["default"] is False

        duplicate = session_client.post(
            _states_url(workspace.slug, project.id),
            {"name": "In Review", "color": "#123456", "group": "started"},
            format="json",
        )
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST
        assert duplicate.data == {"name": "The state name is already taken"}

        triage = session_client.post(
            _states_url(workspace.slug, project.id),
            {"name": "Custom Triage", "color": "#123456", "group": "triage"},
            format="json",
        )
        assert triage.status_code == status.HTTP_400_BAD_REQUEST

    def test_retrieve_state_and_404_when_missing(self, session_client, workspace, project, state):
        found = session_client.get(_state_url(workspace.slug, project.id, state.id))
        assert found.status_code == status.HTTP_200_OK
        assert found.json()["id"] == str(state.id)

        missing = session_client.get(_state_url(workspace.slug, project.id, uuid4()))
        assert missing.status_code == status.HTTP_404_NOT_FOUND

    def test_patch_rejects_duplicate_name(self, session_client, workspace, project, default_state, state):
        duplicate = session_client.patch(
            _state_url(workspace.slug, project.id, state.id), {"name": default_state.name}, format="json"
        )
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST
        assert duplicate.data == {"name": "The state name is already taken"}

    def test_delete_state_rules(self, session_client, workspace, project, default_state, state):
        delete_default = session_client.delete(_state_url(workspace.slug, project.id, default_state.id))
        assert delete_default.status_code == status.HTTP_400_BAD_REQUEST
        assert delete_default.data == {"error": "Default state cannot be deleted"}

        issue = Issue.objects.create(name="Blocked issue", project=project, state=state)
        delete_non_empty = session_client.delete(_state_url(workspace.slug, project.id, state.id))
        assert delete_non_empty.status_code == status.HTTP_400_BAD_REQUEST
        assert delete_non_empty.data == {"error": "The state is not empty, only empty states can be deleted"}

        issue.delete()
        delete_empty = session_client.delete(_state_url(workspace.slug, project.id, state.id))
        assert delete_empty.status_code == status.HTTP_204_NO_CONTENT
        assert not State.objects.filter(pk=state.id).exists()
