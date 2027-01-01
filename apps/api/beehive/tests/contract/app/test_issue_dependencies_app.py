# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Work item dependency (blocked_by) visibility and strict state transition blocking."""

import pytest
from rest_framework.test import APIClient

from beehive.app.views.issue import base as views
from beehive.bgtasks import issue_activities_task
from beehive.bgtasks.gitlab_sync_task import push_work_item_to_gitlab, push_work_items_to_gitlab
from beehive.db.models import (
    Issue,
    IssueRelation,
    Project,
    ProjectMember,
    State,
    WorkspaceMember,
)
from beehive.db.models.issue import IssueRelationChoices
from beehive.tests.factories import UserFactory

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture(autouse=True)
def quiet(mocker):
    mocker.patch.object(views.issue_activity, "delay")
    mocker.patch.object(views.model_activity, "delay")
    mocker.patch.object(views.issue_description_version_task, "delay")
    mocker.patch.object(views.recent_visited_task, "delay")
    mocker.patch.object(issue_activities_task.notifications, "delay")
    mocker.patch.object(push_work_item_to_gitlab, "apply_async")
    mocker.patch.object(push_work_items_to_gitlab, "apply_async")


def make_user(workspace, role=15):
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def make_project(workspace, identifier):
    project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace)
    for group, name in (
        ("backlog", "Backlog"),
        ("unstarted", "Todo"),
        ("started", "In Progress"),
        ("completed", "Done"),
        ("cancelled", "Cancelled"),
    ):
        State.objects.create(
            project=project,
            name=name,
            group=group,
            color="#000000",
            default=group == "backlog",
        )
    return project


def get_state(project, group):
    return State.objects.get(project=project, group=group)


def make_issue(project, name, group="backlog", created_by=None):
    issue = Issue(project=project, name=name, state=get_state(project, group))
    issue.save(created_by_id=created_by.id if created_by else None)
    return issue


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(workspace):
    return make_project(workspace, "DEP")


@pytest.fixture
def member(workspace, project):
    user = make_user(workspace, role=15)
    ProjectMember.objects.create(project=project, member=user, role=15)
    return user


def patch_issue(client, project, issue, payload):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/"
    return client.patch(url, payload, format="json")


def list_issues(client, project, params=None):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/"
    return client.get(url, params or {})


def retrieve_issue(client, project, issue):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/"
    return client.get(url)


def bulk_update(client, project, issue_ids, properties):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/bulk-update-issues/"
    return client.post(
        url,
        {"issue_ids": [str(issue_id) for issue_id in issue_ids], "properties": properties},
        format="json",
    )


def test_list_and_detail_include_blocked_by_issues(project, member):
    prereq = make_issue(project, "Design schema", group="started", created_by=member)
    dependent = make_issue(project, "Build API", group="backlog", created_by=member)
    IssueRelation.objects.create(
        issue=dependent,
        related_issue=prereq,
        relation_type=IssueRelationChoices.BLOCKED_BY,
        project=project,
        workspace=project.workspace,
    )

    client = client_for(member)

    # Ungrouped list
    res = list_issues(client, project)
    assert res.status_code == 200
    by_id = {str(item["id"]): item for item in res.data["results"]}
    assert by_id[str(prereq.id)]["blocked_by_issues"] == []
    assert by_id[str(dependent.id)]["blocked_by_issues"] == [
        {
            "id": str(prereq.id),
            "sequence_id": prereq.sequence_id,
            "name": "Design schema",
            "project_id": str(project.id),
            "project_identifier": "DEP",
            "state_id": str(prereq.state_id),
            "state_name": "In Progress",
            "state_group": "started",
        }
    ]

    # Grouped list (List/Kanban default)
    grouped_res = list_issues(client, project, {"group_by": "state_id"})
    assert grouped_res.status_code == 200
    backlog_items = grouped_res.data["results"][str(get_state(project, "backlog").id)]["results"]
    assert len(backlog_items) == 1
    assert backlog_items[0]["blocked_by_issues"][0]["id"] == str(prereq.id)

    # Detail retrieve
    detail_res = retrieve_issue(client, project, dependent)
    assert detail_res.status_code == 200
    assert detail_res.data["blocked_by_issues"][0]["id"] == str(prereq.id)
    assert detail_res.data["blocked_by_issues"][0]["state_group"] == "started"


@pytest.mark.parametrize("prereq_group", ["backlog", "unstarted", "started", "cancelled"])
@pytest.mark.parametrize("target_group", ["started", "completed"])
def test_strict_blocking_prevents_moving_to_started_or_completed(project, member, prereq_group, target_group):
    prereq = make_issue(project, "Prerequisite A", group=prereq_group, created_by=member)
    dependent = make_issue(project, "Dependent B", group="unstarted", created_by=member)
    IssueRelation.objects.create(
        issue=dependent,
        related_issue=prereq,
        relation_type=IssueRelationChoices.BLOCKED_BY,
        project=project,
        workspace=project.workspace,
    )

    client = client_for(member)
    target_state = get_state(project, target_group)
    res = patch_issue(client, project, dependent, {"state_id": str(target_state.id)})

    assert res.status_code == 400
    assert res.data["code"] == "blocked_by_incomplete_issues"
    assert res.data["blocking_count"] == 1
    assert len(res.data["blocking_issues"]) == 1
    assert res.data["blocking_issues"][0]["id"] == str(prereq.id)
    assert res.data["blocking_issues"][0]["state_group"] == prereq_group

    dependent.refresh_from_db()
    assert dependent.state.group == "unstarted"


def test_allows_non_started_states_and_non_state_edits_when_blocked(project, member):
    prereq = make_issue(project, "Prerequisite A", group="started", created_by=member)
    dependent = make_issue(project, "Dependent B", group="backlog", created_by=member)
    IssueRelation.objects.create(
        issue=dependent,
        related_issue=prereq,
        relation_type=IssueRelationChoices.BLOCKED_BY,
        project=project,
        workspace=project.workspace,
    )

    client = client_for(member)

    # Moving to unstarted or cancelled is allowed
    unstarted_id = str(get_state(project, "unstarted").id)
    cancelled_id = str(get_state(project, "cancelled").id)
    assert patch_issue(client, project, dependent, {"state_id": unstarted_id}).status_code == 204
    assert patch_issue(client, project, dependent, {"state_id": cancelled_id}).status_code == 204

    # Editing title on an item that was already started before dependency existed keeps working
    dependent.state = get_state(project, "started")
    dependent.save()
    res = patch_issue(
        client,
        project,
        dependent,
        {"name": "Updated B", "state_id": str(dependent.state_id)},
    )
    assert res.status_code == 204
    dependent.refresh_from_db()
    assert dependent.name == "Updated B"


def test_unblocks_once_prerequisite_is_completed_or_deleted(project, member):
    prereq = make_issue(project, "Prerequisite A", group="started", created_by=member)
    dependent = make_issue(project, "Dependent B", group="backlog", created_by=member)
    IssueRelation.objects.create(
        issue=dependent,
        related_issue=prereq,
        relation_type=IssueRelationChoices.BLOCKED_BY,
        project=project,
        workspace=project.workspace,
    )

    client = client_for(member)

    # Completing prerequisite unblocks dependent
    completed_id = str(get_state(project, "completed").id)
    started_id = str(get_state(project, "started").id)
    assert patch_issue(client, project, prereq, {"state_id": completed_id}).status_code == 204
    assert patch_issue(client, project, dependent, {"state_id": started_id}).status_code == 204
    assert patch_issue(client, project, dependent, {"state_id": completed_id}).status_code == 204

    # Soft-deleted prerequisite does not block
    prereq2 = make_issue(project, "Prerequisite C", group="backlog", created_by=member)
    dependent2 = make_issue(project, "Dependent D", group="backlog", created_by=member)
    IssueRelation.objects.create(
        issue=dependent2,
        related_issue=prereq2,
        relation_type=IssueRelationChoices.BLOCKED_BY,
        project=project,
        workspace=project.workspace,
    )
    prereq2.delete()
    assert patch_issue(client, project, dependent2, {"state_id": started_id}).status_code == 204


def test_bulk_update_blocks_started_and_completed_atomically(project, member):
    prereq = make_issue(project, "Prerequisite A", group="cancelled", created_by=member)
    free_item = make_issue(project, "Independent", group="backlog", created_by=member)
    dependent = make_issue(project, "Dependent B", group="backlog", created_by=member)
    IssueRelation.objects.create(
        issue=dependent,
        related_issue=prereq,
        relation_type=IssueRelationChoices.BLOCKED_BY,
        project=project,
        workspace=project.workspace,
    )

    client = client_for(member)
    res = bulk_update(
        client,
        project,
        [free_item.id, dependent.id],
        {"state_id": str(get_state(project, "started").id)},
    )
    assert res.status_code == 400
    assert res.data["code"] == "blocked_by_incomplete_issues"
    assert res.data["issue_ids"] == [str(dependent.id)]

    # All-or-none: independent item stayed in backlog too
    free_item.refresh_from_db()
    dependent.refresh_from_db()
    assert free_item.state.group == "backlog"
    assert dependent.state.group == "backlog"


def test_cross_project_hidden_prerequisite_still_blocks_without_leaking_name(workspace, project, member):
    secret_project = make_project(workspace, "SEC")
    admin = make_user(workspace, role=20)
    ProjectMember.objects.create(project=secret_project, member=admin, role=20)

    secret_prereq = make_issue(secret_project, "Top Secret Task", group="started", created_by=admin)
    dependent = make_issue(project, "Public Dependent", group="backlog", created_by=member)
    IssueRelation.objects.create(
        issue=dependent,
        related_issue=secret_prereq,
        relation_type=IssueRelationChoices.BLOCKED_BY,
        project=project,
        workspace=workspace,
    )

    client = client_for(member)

    # Member cannot read secret prerequisite's title on list or detail
    detail_res = retrieve_issue(client, project, dependent)
    assert detail_res.status_code == 200
    assert detail_res.data["blocked_by_issues"] == []

    # Yet state transition is still strictly enforced without leaking the secret title
    res = patch_issue(client, project, dependent, {"state_id": str(get_state(project, "started").id)})
    assert res.status_code == 400
    assert res.data["code"] == "blocked_by_incomplete_issues"
    assert res.data["blocking_count"] == 1
    assert res.data["blocking_issues"] == []
    assert "Top Secret Task" not in res.data["error"]


def test_self_relation_is_ignored_on_create(project, member):
    item = make_issue(project, "Solo", group="backlog", created_by=member)
    client = client_for(member)
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{item.id}/issue-relation/"
    res = client.post(url, {"relation_type": "blocked_by", "issues": [str(item.id)]}, format="json")
    assert res.status_code == 201
    assert not IssueRelation.objects.filter(issue=item, related_issue=item).exists()
    assert patch_issue(client, project, item, {"state_id": str(get_state(project, "started").id)}).status_code == 204
