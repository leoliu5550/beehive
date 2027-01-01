# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Changing several work items at once: the same rules and the same traces as one by one, and all or nothing"""

import json
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from beehive.app.views.issue import base as views
from beehive.bgtasks import issue_activities_task
from beehive.bgtasks.gitlab_sync_task import push_work_item_to_gitlab, push_work_items_to_gitlab
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.db.models import (
    GitlabConnection,
    GitlabProjectSync,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueLabel,
    IssueSubscriber,
    Label,
    Project,
    ProjectMember,
    State,
    WorkspaceMember,
)
from beehive.tests.factories import UserFactory

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture
def tasks(mocker):
    """The history is written at once, the rest is only noted"""
    noted = SimpleNamespace(
        activity=mocker.patch.object(views.issue_activity, "delay", side_effect=issue_activity),
        webhook=mocker.patch.object(views.model_activity, "delay"),
        versions=mocker.patch.object(views.issue_description_version_task, "delay"),
        notifications=mocker.patch.object(issue_activities_task.notifications, "delay"),
        push=mocker.patch.object(push_work_item_to_gitlab, "apply_async"),
        pushes=mocker.patch.object(push_work_items_to_gitlab, "apply_async"),
    )
    mocker.patch.object(issue_activities_task, "redis_instance")
    return noted


def person(workspace, role=15):
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def new_project(workspace, name):
    project = Project.objects.create(name=name, identifier=name, workspace=workspace)
    for group in ("backlog", "started", "completed", "triage"):
        State.objects.create(project=project, name=group, group=group, color="#000000", default=group == "backlog")
    return project


def join(project, user, role=15, **fields):
    return ProjectMember.objects.create(project=project, member=user, role=role, **fields)


def state_of(project, group):
    return State.all_state_objects.get(project=project, group=group)


def new_items(project, number, created_by=None, **fields):
    items = []
    for index in range(number):
        item = Issue(project=project, name=f"Item {index}", state=state_of(project, "backlog"), **fields)
        item.save(created_by_id=created_by and created_by.id)
        items.append(item)
    return items


@pytest.fixture
def project(workspace):
    return new_project(workspace, "CASE")


@pytest.fixture
def member(workspace, project):
    user = person(workspace)
    join(project, user)
    return user


@pytest.fixture
def items(project):
    return new_items(project, 3)


@pytest.fixture(autouse=True)
def quiet(tasks):
    """So that no test sends anything to a worker"""


def client_of(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def send(project, user, issue_ids, properties):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/bulk-update-issues/"
    issue_ids = [str(getattr(issue, "id", issue)) for issue in issue_ids]
    return client_of(user).post(url, {"issue_ids": issue_ids, "properties": properties}, format="json")


def change(project, user, issues, **properties):
    response = send(project, user, issues, properties)
    assert response.status_code == 200, response.data
    return json.loads(response.content)


def refuse(project, user, issues, properties, code, issue_ids=()):
    before = list(Issue.objects.order_by("id").values())
    response = send(project, user, issues, properties)
    assert response.status_code == 400, response.data
    assert set(response.data) == {"code", "error", "issue_ids"} and response.data["error"]
    assert (response.data["code"], response.data["issue_ids"]) == (code, [str(issue.id) for issue in issue_ids])
    assert list(Issue.objects.order_by("id").values()) == before


def assignees(issue):
    return set(IssueAssignee.objects.filter(issue=issue).values_list("assignee_id", flat=True))


def labels(issue):
    return set(IssueLabel.objects.filter(issue=issue).values_list("label_id", flat=True))


class TestChange:
    def test_everything_at_once(self, workspace, project, member, items):
        other = person(workspace)
        join(project, other)
        label = Label.objects.create(name="Urgent", project=project)
        untouched = new_items(project, 1)[0]
        found = change(
            project,
            member,
            reversed(items),
            state_id=str(state_of(project, "completed").id),
            priority="high",
            assignee_ids=[str(other.id), str(member.id)],
            add_label_ids=[str(label.id)],
            start_date="2027-01-04",
            target_date="2027-01-08",
        )
        assert [row["id"] for row in found] == [str(item.id) for item in reversed(items)]
        for item in items:
            item.refresh_from_db()
            assert (item.state.group, item.priority) == ("completed", "high")
            assert (item.start_date, item.target_date) == (date(2027, 1, 4), date(2027, 1, 8))
            assert item.completed_at is not None and item.updated_by == member
            assert assignees(item) == {other.id, member.id} and labels(item) == {label.id}
        row = found[-1]
        assert row.pop("completed_at") and row.pop("updated_at")
        assert row == {
            "id": str(items[0].id),
            "state_id": str(state_of(project, "completed").id),
            "priority": "high",
            "assignee_ids": [str(other.id), str(member.id)],
            "label_ids": [str(label.id)],
            "start_date": "2027-01-04",
            "target_date": "2027-01-08",
        }
        untouched.refresh_from_db()
        assert (untouched.priority, untouched.state.group) == ("none", "backlog") and not assignees(untouched)

    def test_only_what_is_given(self, project, member, items):
        item = items[0]
        label = Label.objects.create(name="Old", project=project)
        IssueLabel.objects.create(issue=item, label=label, project=project)
        IssueAssignee.objects.create(issue=item, assignee=member, project=project)
        Issue.objects.filter(id=item.id).update(start_date="2027-01-04", target_date="2027-01-08", priority="low")
        found = change(project, member, [item], target_date=None)
        assert set(found[0]) == {"id", "target_date", "updated_at"} and found[0]["target_date"] is None
        item.refresh_from_db()
        assert (item.start_date, item.target_date, item.priority) == (date(2027, 1, 4), None, "low")
        assert assignees(item) == {member.id} and labels(item) == {label.id}

    def test_assignees_are_replaced_and_labels_added(self, workspace, project, member, items):
        former = person(workspace)
        old, new = (Label.objects.create(name=name, project=project) for name in ("Old", "New"))
        IssueAssignee.objects.create(issue=items[0], assignee=former, project=project)
        IssueLabel.objects.create(issue=items[0], label=old, project=project)
        IssueLabel.objects.create(issue=items[1], label=new, project=project)
        found = change(project, member, items, assignee_ids=[str(member.id)], add_label_ids=[str(new.id)] * 2)
        assert [assignees(item) for item in items] == [{member.id}] * 3
        assert [labels(item) for item in items] == [{old.id, new.id}, {new.id}, {new.id}]
        assert IssueLabel.objects.filter(issue=items[1]).count() == 1
        assert [set(row["label_ids"]) for row in found] == [{str(old.id), str(new.id)}, {str(new.id)}, {str(new.id)}]
        found = change(project, member, items, assignee_ids=[])
        assert [assignees(item) for item in items] == [set()] * 3
        assert [row["assignee_ids"] for row in found] == [[]] * 3

    def test_completed_at_follows_the_state(self, project, member, items):
        done = state_of(project, "completed")
        change(project, member, items[:1], state_id=str(done.id))
        items[0].refresh_from_db()
        first = items[0].completed_at
        # The one that was done already keeps its time
        change(project, member, items, state_id=str(done.id))
        for item in items:
            item.refresh_from_db()
        assert items[0].completed_at == first and items[1].completed_at > first
        change(project, member, items, state_id=str(state_of(project, "started").id))
        assert set(Issue.objects.filter(project=project).values_list("completed_at", flat=True)) == {None}

    def test_what_is_so_already_leaves_no_trace(self, project, member, items, tasks):
        Issue.objects.filter(id__in=[item.id for item in items[:2]]).update(priority="high")
        before = dict(Issue.objects.values_list("id", "updated_at"))
        found = change(project, member, items, priority="high")
        assert [row["priority"] for row in found] == ["high"] * 3
        assert tasks.activity.call_count == tasks.webhook.call_count == 1
        after = dict(Issue.objects.values_list("id", "updated_at"))
        assert [before[item.id] == after[item.id] for item in items] == [True, True, False]


class TestRefused:
    @pytest.mark.parametrize("issue_ids", [[], ["x"], None, [str(uuid4())] * 101])
    def test_ids(self, project, member, issue_ids):
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/bulk-update-issues/"
        data = {"issue_ids": issue_ids, "properties": {"priority": "high"}}
        response = client_of(member).post(url, data, format="json")
        assert (response.status_code, response.data["code"]) == (400, "invalid_issue_ids")

    @pytest.mark.parametrize(
        "properties",
        [
            {},
            [],
            {"name": "New"},
            {"priority": "high", "description_html": "<p>x</p>"},
            {"priority": "highest"},
            {"priority": None},
            {"state_id": None},
            {"state_id": "x"},
            {"assignee_ids": None},
            {"assignee_ids": ["x"]},
            {"target_date": "tomorrow"},
        ],
    )
    def test_properties(self, project, member, items, properties):
        refuse(project, member, items, properties, "invalid_properties")

    def test_work_items_from_elsewhere(self, workspace, project, member, items, tasks):
        elsewhere = new_project(workspace, "ELSE")
        join(elsewhere, member, 20)
        foreign, archived, deleted = new_items(elsewhere, 1)[0], *new_items(project, 2)
        Issue.objects.filter(id=archived.id).update(archived_at=timezone.now().date())
        Issue.objects.filter(id=deleted.id).update(deleted_at=timezone.now())
        chosen = [foreign, items[0], archived, items[1], deleted]
        refuse(project, member, chosen, {"priority": "high"}, "issues_not_found", [foreign, archived, deleted])
        tasks.activity.assert_not_called(), tasks.webhook.assert_not_called(), tasks.pushes.assert_not_called()

    def test_start_after_the_due_date(self, project, member, items):
        Issue.objects.filter(id=items[0].id).update(target_date="2027-01-08")
        Issue.objects.filter(id=items[1].id).update(start_date="2027-01-12")
        refuse(project, member, items, {"start_date": "2027-01-09"}, "start_after_due_date", items[:1])
        refuse(project, member, items, {"target_date": "2027-01-11"}, "start_after_due_date", items[1:2])
        dates = {"start_date": "2027-01-09", "target_date": "2027-01-08"}
        response = send(project, member, items, dates)
        assert response.status_code == 400 and len(response.data["issue_ids"]) == 3
        # Fine, as the other date is replaced or taken away as well
        change(project, member, items, start_date="2027-01-09", target_date=None)
        change(project, member, items, start_date="2027-01-09", target_date="2027-01-09")

    def test_people_who_cannot_be_assigned(self, workspace, project, member, items):
        guest, left, outside = person(workspace), person(workspace), person(workspace)
        join(project, guest, 5), join(project, left, is_active=False)
        IssueAssignee.objects.create(issue=items[0], assignee=member, project=project)
        for wrong in (guest.id, left.id, outside.id, uuid4()):
            properties = {"priority": "high", "assignee_ids": [str(member.id), str(wrong)]}
            refuse(project, member, items, properties, "invalid_assignees")
        assert assignees(items[0]) == {member.id} and assignees(items[1]) == set()

    def test_states_and_labels_of_another_project(self, workspace, project, member, items):
        elsewhere = new_project(workspace, "ELSE")
        join(elsewhere, member, 20)
        for state in (state_of(elsewhere, "started"), state_of(project, "triage")):
            refuse(project, member, items, {"state_id": str(state.id)}, "invalid_state")
        label = Label.objects.create(name="Foreign", project=elsewhere)
        refuse(project, member, items, {"add_label_ids": [str(label.id)]}, "invalid_labels")
        assert labels(items[0]) == set()


class TestWhoMay:
    @pytest.mark.parametrize("role, status", [(20, 200), (15, 200), (5, 400), (None, 403)])
    def test_by_role_in_the_project(self, workspace, project, items, role, status):
        user = person(workspace)
        if role:
            join(project, user, role)
        response = send(project, user, items, {"priority": "high"})
        assert response.status_code == status
        assert Issue.objects.filter(priority="high").count() == (3 if status == 200 else 0)

    def test_platform_admins_within_the_project(self, project, items, create_user):
        assert send(project, create_user, items, {"priority": "high"}).status_code == 403
        join(project, create_user, 5)
        assert send(project, create_user, items, {"priority": "high"}).status_code == 200

    def test_guests_change_what_they_created(self, workspace, project, items):
        """As they can one by one"""
        guest = person(workspace, 5)
        join(project, guest, 5)
        own = new_items(project, 2, created_by=guest)
        change(project, guest, own, priority="low")
        refuse(project, guest, [*own, items[0]], {"priority": "high"}, "issues_not_found", items[:1])

    def test_who_left(self, workspace, project, items, api_client):
        user = person(workspace)
        join(project, user, 20, is_active=False)
        assert send(project, user, items, {"priority": "high"}).status_code == 403
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-update-issues/"
        assert api_client.post(url, {}, format="json").status_code == 401


class TestTraces:
    """History, notifications and webhooks are those of the same change to a single work item"""

    def traces(self, item, tasks):
        activities = [
            {**row, "new_identifier": str(row["new_identifier"]), "old_identifier": str(row["old_identifier"])}
            for row in IssueActivity.objects.filter(issue=item)
            .order_by("field", "new_value", "old_value")
            .values(
                "field", "verb", "comment", "old_value", "new_value", "old_identifier", "new_identifier", "actor_id"
            )
        ]
        changing = ("id", "name", "sequence_id", "sort_order", "created_at", "updated_at")

        def of_item(task, key):
            [call] = [call.kwargs for call in task.call_args_list if call.kwargs[key] == str(item.id)]
            call = {name: value for name, value in call.items() if name not in (key, "epoch", "gitlab_push")}
            for name in ("requested_data", "current_instance"):
                value = call[name]
                value = json.loads(value) if isinstance(value, str) else value
                call[name] = {name: value for name, value in value.items() if name not in changing}
            call.pop("issue_activities_created", None)
            return call

        subscribers = set(IssueSubscriber.objects.filter(issue=item).values_list("subscriber_id", flat=True))
        return (
            activities,
            subscribers,
            of_item(tasks.activity, "issue_id"),
            of_item(tasks.notifications, "issue_id"),
            of_item(tasks.webhook, "model_id"),
        )

    def test_are_the_same(self, workspace, project, member, items, tasks):
        former, new = person(workspace), person(workspace)
        join(project, former), join(project, new)
        old_label, new_label = (Label.objects.create(name=name, project=project) for name in ("Old", "New"))
        for item in items:
            IssueAssignee.objects.create(issue=item, assignee=former, project=project)
            IssueLabel.objects.create(issue=item, label=old_label, project=project)
        Issue.objects.filter(project=project).update(target_date="2027-01-08", description_html="<p>Text</p>")
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{items[0].id}/"
        for single, bulk in (
            ({"state_id": str(state_of(project, "started").id)}, None),
            ({"priority": "high"}, None),
            ({"assignee_ids": [str(new.id)]}, None),
            ({"label_ids": [str(old_label.id), str(new_label.id)]}, {"add_label_ids": [str(new_label.id)]}),
            ({"start_date": "2027-01-04"}, None),
            ({"target_date": None}, None),
        ):
            for task in (tasks.activity, tasks.notifications, tasks.webhook):
                task.reset_mock()
            assert client_of(member).patch(url, single, format="json").status_code == 204
            change(project, member, items[1:], **(bulk or single))
            expected = self.traces(items[0], tasks)
            assert expected[0]
            for item in items[1:]:
                assert self.traces(item, tasks) == expected

    def test_go_to_gitlab_in_one_task(self, project, member, items, tasks):
        connection = GitlabConnection.objects.create(
            project=project, url="https://gitlab.example.com", token="x", gitlab_user_id=1, actor=UserFactory()
        )
        mapping = GitlabProjectSync.objects.create(
            project=project,
            connection=connection,
            source_type="group",
            source_id=7,
            source_path="group",
            default_gitlab_project_id=100,
        )
        Issue.objects.filter(id=items[1].id).update(priority="high")
        change(project, member, items, priority="high")
        [call] = tasks.pushes.call_args_list
        assert call.args[0][0] == str(mapping.id)
        assert set(call.args[0][1]) == {str(items[0].id), str(items[2].id)}
        tasks.push.assert_not_called()


def test_a_hundred_take_as_many_queries_as_two(workspace, project, member, tasks):
    tasks.activity.side_effect = None
    others = [person(workspace) for _ in range(3)]
    for user in others:
        join(project, user)
    label = Label.objects.create(name="New", project=project)
    items = new_items(project, 100)

    def count(issues, group, users):
        with CaptureQueriesContext(connection) as queries:
            change(
                project,
                member,
                issues,
                state_id=str(state_of(project, group).id),
                priority="high" if group == "started" else "low",
                assignee_ids=[str(user.id) for user in users],
                add_label_ids=[str(label.id)],
                target_date="2027-01-08" if group == "started" else None,
            )
        return len(queries)

    few = count(items[:2], "started", others[:1])
    many = count(items, "completed", others)
    assert few == many <= 25, (few, many)
    assert tasks.activity.call_count == tasks.webhook.call_count == 102
