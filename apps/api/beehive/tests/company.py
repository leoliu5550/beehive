# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A company with one person of every kind, for tests of who may do what.

ada    platform admin, in the project as member (which counts as its admin)
dora   director, in the project as member
finn   director, not in the project
sam    system engineer of the project, in it as member
sue    member of the workspace, not in the project. System engineer of another one where a test has one.
lea    leads the project
max    member of the project
gus    guest of the workspace and the project
otto   member of the workspace, not in the project
"""

from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

from beehive.db.models import APIToken, Project, ProjectMember, WorkspaceMember, WorkspaceRole
from beehive.tests.factories import UserFactory
from beehive.utils.workspace_roles import add_prepared_roles

EVERYBODY = ("ada", "dora", "finn", "sam", "sue", "lea", "max", "gus", "otto", "stranger")


class Company(SimpleNamespace):
    def app(self, name):
        client = APIClient()
        client.force_authenticate(user=getattr(self, name))
        return client

    def v1(self, name):
        user = getattr(self, name)
        token, _ = APIToken.objects.get_or_create(user=user, defaults={"label": "test"})
        client = APIClient()
        client.credentials(HTTP_X_API_KEY=token.token)
        return client

    def member(self, name):
        return WorkspaceMember.objects.get(workspace=self.workspace, member=getattr(self, name))

    def in_project(self, name, project=None):
        return ProjectMember.objects.get(project=project or self.project, member=getattr(self, name))


def allowed(names, request):
    """Who of everybody gets past request(name), which returns a response. Refusals must be 403."""
    passed = set()
    for name in EVERYBODY:
        response = request(name)
        if response.status_code < 300:
            passed.add(name)
        else:
            assert response.status_code == 403, (name, response.status_code, getattr(response, "data", None))
    assert passed == set(names)


@pytest.fixture
def company(workspace, create_user):
    add_prepared_roles(workspace.id)
    roles = {role.key: role for role in WorkspaceRole.objects.filter(workspace=workspace)}

    def person(name, role=15, custom_role=None):
        user = UserFactory(display_name=name, username=name, email=f"{name}@example.com")
        if role:
            WorkspaceMember.objects.create(workspace=workspace, member=user, role=role, custom_role=custom_role)
        return user

    create_user.display_name = "ada"
    create_user.save()
    project = Project.objects.create(name="Case A", identifier="AAA", workspace=workspace)
    company = Company(
        workspace=workspace,
        slug=workspace.slug,
        project=project,
        director=roles["director"],
        ada=create_user,
        dora=person("dora", custom_role=roles["director"]),
        finn=person("finn", custom_role=roles["director"]),
        sam=person("sam"),
        sue=person("sue"),
        lea=person("lea"),
        max=person("max"),
        gus=person("gus", role=5),
        otto=person("otto"),
        stranger=person("stranger", role=None),
        root=f"/api/workspaces/{workspace.slug}",
        url=f"/api/workspaces/{workspace.slug}/projects/{project.id}",
        v1_root=f"/api/v1/workspaces/{workspace.slug}",
        v1_url=f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}",
    )
    for name, role in {"ada": 15, "dora": 15, "sam": 15, "lea": 20, "max": 15, "gus": 5}.items():
        ProjectMember.objects.create(
            project=project, member=getattr(company, name), role=role, is_system_engineer=name == "sam"
        )
    return company
