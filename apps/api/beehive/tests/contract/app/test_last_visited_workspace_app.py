# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid

import pytest

from beehive.db.models import Profile, Project, ProjectMember, WorkspaceMember

URL = "/api/users/last-visited-workspace/"
EMPTY = {"project_details": [], "workspace_details": {}}


@pytest.fixture
def profile(create_user):
    return Profile.objects.create(user=create_user)


@pytest.fixture
def visited(profile, workspace):
    profile.last_workspace_id = workspace.id
    profile.save()
    return workspace


@pytest.mark.contract
class TestLastVisitedWorkspace:
    def test_nothing_visited_yet(self, session_client, profile):
        response = session_client.get(URL)

        assert (response.status_code, response.json()) == (200, EMPTY)

    def test_workspace_and_own_projects(self, session_client, create_user, visited):
        project = Project.objects.create(name="Hive", identifier="HIVE", workspace=visited)
        left = Project.objects.create(name="Left", identifier="LEFT", workspace=visited)
        ProjectMember.objects.create(project=project, workspace=visited, member=create_user, role=15)
        ProjectMember.objects.create(project=left, workspace=visited, member=create_user, role=15, is_active=False)

        response = session_client.get(URL)

        assert response.status_code == 200
        assert response.json()["workspace_details"]["slug"] == visited.slug
        assert [row["project"]["identifier"] for row in response.json()["project_details"]] == ["HIVE"]

    def test_former_member_gets_nothing(self, session_client, create_user, visited):
        WorkspaceMember.objects.filter(workspace=visited, member=create_user).update(is_active=False)

        response = session_client.get(URL)

        assert (response.status_code, response.json()) == (200, EMPTY)

    def test_workspace_is_gone(self, session_client, profile):
        profile.last_workspace_id = uuid.uuid4()
        profile.save()

        response = session_client.get(URL)

        assert (response.status_code, response.json()) == (200, EMPTY)
