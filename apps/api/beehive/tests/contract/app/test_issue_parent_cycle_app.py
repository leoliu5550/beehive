# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""No way to set a parent may close a loop: a work item cannot end up below itself."""

import pytest
from rest_framework import status

from beehive.db.models import Issue, Project, ProjectMember, State


@pytest.fixture(autouse=True)
def no_background_tasks(mock_celery):
    """The tests only look at the parent that was saved"""


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Tree", identifier="TREE", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    State.objects.create(name="Todo", color="#000000", group="unstarted", project=project, workspace=workspace)
    return project


@pytest.fixture
def chain(project):
    """Four work items, each the parent of the next"""
    issues = []
    for level in range(4):
        parent = issues[-1] if issues else None
        issues.append(
            Issue.objects.create(name=f"Level {level}", project=project, workspace=project.workspace, parent=parent)
        )
    return issues


@pytest.fixture(params=["app", "v1"])
def set_parent(request, project, session_client, api_key_client):
    """Sets a parent through the app, and through the public API"""

    def patch(issue, parent_id, **data):
        base = f"/workspaces/{project.workspace.slug}/projects/{project.id}"
        parent_id = str(parent_id) if parent_id else None
        if request.param == "app":
            return session_client.patch(
                f"/api{base}/issues/{issue.id}/", {"parent_id": parent_id, **data}, format="json"
            )
        return api_key_client.patch(
            f"/api/v1{base}/work-items/{issue.id}/", {"parent": parent_id, **data}, format="json"
        )

    return patch


def _parent_id(issue):
    return Issue.objects.values_list("parent_id", flat=True).get(pk=issue.pk)


@pytest.mark.contract
@pytest.mark.django_db
class TestParentCycleOnUpdate:
    @pytest.mark.parametrize("descendant", [0, 1, 3], ids=["self", "direct", "deep"])
    def test_own_branch_is_refused_as_parent(self, set_parent, chain, descendant):
        response = set_parent(chain[0], chain[descendant].id)

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert _parent_id(chain[0]) is None

    def test_move_to_another_branch(self, set_parent, chain):
        response = set_parent(chain[3], chain[0].id)

        assert response.status_code in (status.HTTP_200_OK, status.HTTP_204_NO_CONTENT), response.data
        assert _parent_id(chain[3]) == chain[0].id

    def test_parent_is_taken_away(self, set_parent, chain):
        response = set_parent(chain[1], None)

        assert response.status_code in (status.HTTP_200_OK, status.HTTP_204_NO_CONTENT), response.data
        assert _parent_id(chain[1]) is None

    def test_existing_loop_ends_the_check_and_can_be_edited_and_left(self, set_parent, project, chain):
        Issue.objects.filter(pk=chain[0].pk).update(parent=chain[3])
        other = Issue.objects.create(name="Other", project=project, workspace=project.workspace)

        below_loop = set_parent(other, chain[2].id)
        unchanged = set_parent(chain[1], chain[0].id, name="Renamed")
        left = set_parent(chain[0], None)

        for response in (below_loop, unchanged, left):
            assert response.status_code in (status.HTTP_200_OK, status.HTTP_204_NO_CONTENT), response.data
        assert _parent_id(other) == chain[2].id
        assert Issue.objects.get(pk=chain[1].pk).name == "Renamed"
        assert _parent_id(chain[0]) is None


@pytest.mark.contract
@pytest.mark.django_db
class TestParentCycleOnAddingSubIssues:
    def _add(self, session_client, project, parent, *issues):
        return session_client.post(
            f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{parent.id}/sub-issues/",
            {"sub_issue_ids": [str(issue.id) for issue in issues]},
            format="json",
        )

    @pytest.mark.parametrize("parent", [0, 1, 3], ids=["self", "direct", "deep"])
    def test_ancestor_is_refused_and_nothing_moves(self, session_client, project, chain, parent):
        other = Issue.objects.create(name="Other", project=project, workspace=project.workspace)

        response = self._add(session_client, project, chain[parent], chain[0], other)

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert _parent_id(chain[0]) is None
        assert _parent_id(other) is None

    def test_other_work_items_are_added(self, session_client, project, chain):
        response = self._add(session_client, project, chain[0], chain[2], chain[3])

        assert response.status_code == status.HTTP_200_OK, response.data
        assert _parent_id(chain[2]) == chain[0].id
        assert _parent_id(chain[3]) == chain[0].id
