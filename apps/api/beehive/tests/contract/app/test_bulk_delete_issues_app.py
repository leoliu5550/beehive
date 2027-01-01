# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Deleting several work items at once does what deleting each of them does, and all or nothing"""

import json
from uuid import uuid4

import pytest
from django.utils import timezone

from beehive.app.views.issue import base as views
from beehive.bgtasks import issue_activities_task
from beehive.bgtasks.deletion_task import soft_delete_related_objects
from beehive.bgtasks.gitlab_sync_task import push_work_item_to_gitlab, push_work_items_to_gitlab
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueActivity,
    IssueComment,
    Module,
    ModuleIssue,
    UserRecentVisit,
)

from .test_bulk_update_issues_app import client_of, join, new_items, new_project, person

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture(autouse=True)
def tasks(mocker):
    """The cascade and the history run at once"""
    mocker.patch.object(soft_delete_related_objects, "delay", side_effect=soft_delete_related_objects)
    mocker.patch.object(issue_activities_task, "redis_instance")
    mocker.patch.object(issue_activities_task.notifications, "delay")
    pushes = [
        mocker.patch.object(task, "apply_async") for task in (push_work_item_to_gitlab, push_work_items_to_gitlab)
    ]
    activity = mocker.patch.object(views.issue_activity, "delay", side_effect=issue_activity)
    yield activity
    assert not any(push.called for push in pushes)


@pytest.fixture
def project(workspace):
    return new_project(workspace, "CASE")


@pytest.fixture
def lead(workspace, project):
    user = person(workspace)
    join(project, user, 20)
    return user


def base_url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}"


def delete(project, user, issues):
    data = {"issue_ids": [str(getattr(issue, "id", issue)) for issue in issues]}
    return client_of(user).delete(f"{base_url(project)}/bulk-delete-issues/", data, format="json")


def alive(issues):
    return [issue.name for issue in Issue.objects.filter(id__in=[issue.id for issue in issues]).order_by("name")]


def add_all_around(project, issue, user):
    """Sub-work items on two levels, and what else belongs to a work item"""
    [child] = new_items(project, 1, parent=issue)
    [grandchild] = new_items(project, 1, parent=child)
    cycle = Cycle.objects.create(name="Cycle", project=project, owned_by=user)
    module = Module.objects.create(name=f"Module {issue.id}", project=project)
    around = [
        child,
        grandchild,
        CycleIssue.objects.create(issue=issue, cycle=cycle, project=project),
        ModuleIssue.objects.create(issue=issue, module=module, project=project),
        IssueComment.objects.create(issue=child, project=project, actor=user),
    ]
    for one in (issue, child):
        UserRecentVisit.objects.create(
            workspace=project.workspace, project=project, entity_name="issue", entity_identifier=one.id, user=user
        )
    return around


def test_the_same_as_one_by_one(project, lead, tasks):
    single, *several = issues = new_items(project, 3)
    around = [add_all_around(project, issue, lead) for issue in issues]
    assert client_of(lead).delete(f"{base_url(project)}/issues/{single.id}/").status_code == 204
    response = delete(project, lead, several)
    assert (response.status_code, response.data) == (200, {"message": "2 issues were deleted"})

    def left(issue, belongings):
        [call] = [dict(call.kwargs) for call in tasks.call_args_list if call.kwargs["issue_id"] == str(issue.id)]
        assert json.loads(call.pop("requested_data")) == {"issue_id": str(issue.id)}
        call.pop("issue_id"), call.pop("epoch")
        ids = [issue.id, belongings[0].id]
        return (
            [type(one).objects.filter(id=one.id).exists() for one in (issue, *belongings)],
            UserRecentVisit.all_objects.filter(entity_identifier__in=ids).count(),
            list(IssueActivity.all_objects.filter(issue_id=issue.id).values_list("verb", "field", "actor_id")),
            call,
        )

    expected = left(single, around[0])
    assert expected[0] == [False] * 6 and expected[2] == [("deleted", "issue", lead.id)]
    for issue, belongings in zip(several, around[1:]):
        assert left(issue, belongings) == expected
    assert tasks.call_count == 3


@pytest.mark.parametrize("parent_first", [True, False])
def test_a_sub_item_of_another_chosen_one(project, lead, tasks, parent_first):
    [parent] = new_items(project, 1)
    children = new_items(project, 2, parent=parent)
    [grandchild] = new_items(project, 1, parent=children[0])
    chosen = [parent, children[0], grandchild]
    response = delete(project, lead, chosen if parent_first else reversed(chosen))
    assert (response.status_code, response.data) == (200, {"message": "3 issues were deleted"})
    assert alive([*chosen, *children]) == []
    assert tasks.call_count == 3


def test_archived_ones(project, lead):
    """As the single delete does"""
    [archived] = new_items(project, 1)
    Issue.objects.filter(id=archived.id).update(archived_at=timezone.now().date())
    assert delete(project, lead, [archived]).status_code == 200


def test_all_or_nothing(workspace, project, lead, tasks):
    elsewhere = new_project(workspace, "ELSE")
    join(elsewhere, lead, 20)
    [foreign] = new_items(elsewhere, 1)
    issues = new_items(project, 2)
    [deleted] = new_items(project, 1)
    Issue.objects.filter(id=deleted.id).update(deleted_at=timezone.now())
    response = delete(project, lead, [issues[0], foreign, issues[1], deleted])
    assert response.status_code == 400
    assert set(response.data) == {"code", "error", "issue_ids"}
    assert response.data["code"] == "issues_not_found"
    assert response.data["issue_ids"] == [str(foreign.id), str(deleted.id)]
    assert len(alive([*issues, foreign])) == 3
    tasks.assert_not_called()


@pytest.mark.parametrize("number, status", [(0, 400), (100, 200), (101, 400)])
def test_how_many(project, lead, tasks, number, status):
    tasks.side_effect = None
    response = delete(project, lead, new_items(project, number))
    assert response.status_code == status
    assert Issue.objects.filter(project=project).count() == (0 if status == 200 else number)


def test_ids_that_are_none(project, lead):
    assert delete(project, lead, ["x"]).data["code"] == "invalid_issue_ids"
    assert delete(project, lead, [uuid4()]).data["code"] == "issues_not_found"


@pytest.mark.parametrize("role", [15, 5, None])
def test_only_for_leads(workspace, project, role):
    user = person(workspace)
    if role:
        join(project, user, role)
    issues = new_items(project, 1, created_by=user)
    assert delete(project, user, issues).status_code == 403
    assert len(alive(issues)) == 1
