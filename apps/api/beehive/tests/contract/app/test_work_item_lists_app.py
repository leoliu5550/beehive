# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The lists behind the numbers of the project overview, the user's own work items on the home page, and the filters for
overdue and unassigned work items. The clock stands at noon UTC on Wednesday, 6 January 2027."""

import json
from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver
from django.utils import timezone
from freezegun import freeze_time
from rest_framework.test import APIClient

from beehive.app.permissions import Right
from beehive.db.models import (
    FileAsset,
    GitlabConnection,
    GitlabIssueSync,
    GitlabProjectSync,
    Issue,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    IssueView,
    Label,
    Project,
    ProjectMember,
    State,
    Workspace,
    WorkspaceMember,
    WorkspaceRole,
)
from beehive.tests.factories import UserFactory

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

TUESDAY, WEDNESDAY, THURSDAY = date(2027, 1, 5), date(2027, 1, 6), date(2027, 1, 7)
SUNDAY, NEXT_MONDAY = date(2027, 1, 10), date(2027, 1, 11)
KINDS = ("overdue", "due_this_week", "in_progress", "unassigned")
GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled", "triage")


@pytest.fixture(autouse=True)
def clock():
    # Load the URLs, and with them pydantic, which cannot be imported while the clock stands still
    get_resolver().url_patterns
    with freeze_time("2027-01-06 12:00:00") as frozen:
        yield frozen
    timezone.deactivate()


@pytest.fixture
def gm(create_user):
    """The platform admin, who is in no project"""
    return create_user


@pytest.fixture
def case_a(workspace):
    return new_project(workspace, "Case A")


@pytest.fixture
def case_b(workspace):
    return new_project(workspace, "Case B")


def new_project(workspace, name, **fields):
    return Project.objects.create(name=name, identifier=name.replace(" ", ""), workspace=workspace, **fields)


def person(workspace, name=None, role=15, **fields):
    user = UserFactory(**({"display_name": name} if name else {}), **fields)
    if role:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def join(project, user, role=15, **fields):
    return ProjectMember.objects.create(project=project, member=user, role=role, **fields)


def add_item(project, group="unstarted", target_date=None, assignees=(), created_by=None, **fields):
    state = State.all_state_objects.filter(project=project, group=group).first() or State.objects.create(
        project=project, name=group, group=group, color="#123456"
    )
    item = Issue(**{"project": project, "name": "Title", "state": state, "target_date": target_date, **fields})
    item.save(created_by_id=created_by and created_by.id)
    for user in assignees:
        IssueAssignee.objects.create(issue=item, project=project, assignee=user)
    return item


def request(user, url, **params):
    client = APIClient()
    client.force_authenticate(user=user)
    return client.get(url, params)


def get_items(project, user, kind="overdue"):
    slug = project.workspace.slug
    return request(user, f"/api/workspaces/{slug}/projects-overview/{project.id}/items/", kind=kind)


def items(project, user, kind="overdue"):
    response = get_items(project, user, kind)
    assert response.status_code == 200, response.data
    return json.loads(response.content)


def numbers(project, user):
    found = request(user, f"/api/workspaces/{project.workspace.slug}/projects-overview/").data["projects"]
    return {kind: row[kind] for row in found for kind in KINDS if row["id"] == str(project.id)}


def add_one_of_everything(project, user):
    for group in GROUPS:
        for target_date in (None, date(2026, 1, 1), TUESDAY, WEDNESDAY, SUNDAY, NEXT_MONDAY):
            for assignees in ((), (user,)):
                add_item(project, group, target_date, assignees)
    stateless = add_item(project, target_date=TUESDAY)
    Issue.objects.filter(id=stateless.id).update(state=None)
    # The assignee was taken off again
    IssueAssignee.objects.filter(issue=add_item(project, assignees=[user])).delete()
    for fields in ({"is_draft": True}, {"archived_at": WEDNESDAY}, {"deleted_at": timezone.now()}):
        Issue.objects.filter(id=add_item(project, "started", TUESDAY).id).update(**fields)


class TestOverviewItems:
    def test_the_whole_answer_has_nothing_of_the_content(self, workspace, gm, case_a):
        chen = person(workspace, "Chen", avatar="https://example.com/chen.png")
        item = add_item(
            case_a, "started", TUESDAY, [chen], name="Order parts", description_html="<p>Secret</p>", priority="high"
        )
        IssueComment.objects.create(issue=item, project=case_a, actor=chen, comment_html="<p>Secret</p>")
        label = Label.objects.create(name="Secret", project=case_a)
        IssueLabel.objects.create(issue=item, label=label, project=case_a)
        response = get_items(case_a, gm)
        assert json.loads(response.content) == {
            "kind": "overdue",
            "total": 1,
            "items": [
                {
                    "id": str(item.id),
                    "sequence_id": item.sequence_id,
                    "name": "Order parts",
                    "target_date": "2027-01-05",
                    "state": {"name": "started", "group": "started", "color": "#123456"},
                    "assignees": [
                        {"id": str(chen.id), "display_name": "Chen", "avatar_url": "https://example.com/chen.png"}
                    ],
                }
            ],
        }
        assert "Secret" not in response.content.decode() and chen.email not in response.content.decode()

    def test_lists_agree_with_the_numbers(self, workspace, gm, case_a, case_b):
        user = person(workspace)
        join(case_a, user)
        add_one_of_everything(case_a, user)
        add_item(case_b, "started", TUESDAY)
        expected = {"overdue": 13, "due_this_week": 12, "in_progress": 12, "unassigned": 20}
        for viewer in (gm, user):
            assert numbers(case_a, viewer) == expected
            for kind, number in expected.items():
                found = items(case_a, viewer, kind)
                assert (found["kind"], found["total"], len(found["items"])) == (kind, number, number)

    def test_order(self, gm, case_a):
        dates = [None, SUNDAY, WEDNESDAY, None, WEDNESDAY]
        found = [add_item(case_a, "started", target_date).sequence_id for target_date in dates]
        expected = [found[index] for index in (2, 4, 1, 0, 3)]
        assert [item["sequence_id"] for item in items(case_a, gm, "in_progress")["items"]] == expected

    def test_at_most_a_hundred(self, gm, case_a):
        first = add_item(case_a, target_date=TUESDAY)
        Issue.objects.bulk_create(
            Issue(project=case_a, workspace=case_a.workspace, name="More", state=first.state, target_date=TUESDAY)
            for _ in range(100)
        )
        found = items(case_a, gm)
        assert (found["total"], len(found["items"])) == (101, 100)

    @pytest.mark.parametrize("kind", ["", "completed", "total", "week_hours"])
    def test_other_kinds(self, gm, case_a, kind):
        assert get_items(case_a, gm, kind).status_code == 400

    def test_the_today_of_the_user(self, gm, case_a, clock):
        add_item(case_a, target_date=SUNDAY)
        clock.move_to("2027-01-10 16:00:00")
        assert items(case_a, gm)["total"] == 0
        gm.user_timezone = "Asia/Taipei"
        gm.save()
        assert items(case_a, gm)["total"] == 1

    def test_title_of_a_confidential_gitlab_issue(self, workspace, gm, case_a):
        hidden, shown = (add_item(case_a, target_date=TUESDAY, name=name) for name in ("Layoffs", "Order parts"))
        connection = GitlabConnection.objects.create(
            project=case_a, url="https://gitlab.example.com", token="x", gitlab_user_id=1, actor=UserFactory()
        )
        mapping = GitlabProjectSync.objects.create(
            project=case_a,
            connection=connection,
            source_type="group",
            source_id=7,
            source_path="group",
            default_gitlab_project_id=100,
        )
        for number, item in enumerate((hidden, shown), start=1):
            GitlabIssueSync.objects.create(
                project=case_a,
                project_sync=mapping,
                issue=item,
                gitlab_project_id=100,
                gitlab_issue_id=number,
                gitlab_iid=number,
                is_confidential=item is hidden,
            )
        member = person(workspace)
        join(case_a, member)
        names = [item["name"] for item in items(case_a, gm)["items"]]
        assert names == [f"CASEA-{hidden.sequence_id}", "Order parts"]
        assert [item["name"] for item in items(case_a, member)["items"]] == ["Layoffs", "Order parts"]


class TestWhoSeesOverviewItems:
    """Each time also that the numbers are seen by the same people"""

    def sees(self, project, user):
        overview = request(user, f"/api/workspaces/{project.workspace.slug}/projects-overview/")
        has_number = overview.status_code == 200 and str(project.id) in {row["id"] for row in overview.data["projects"]}
        responses = [get_items(project, user, kind) for kind in (*KINDS, "nonsense")]
        if not has_number:
            assert {response.status_code for response in responses} == {404}
            assert all("Title" not in response.content.decode() for response in responses)
        else:
            assert [response.status_code for response in responses] == [200, 200, 200, 200, 400]
        return has_number

    @pytest.fixture(autouse=True)
    def work_item(self, case_a):
        return add_item(case_a, "started", TUESDAY)

    @pytest.mark.parametrize("role, seen", [(20, True), (15, True), (5, False), (None, False)])
    def test_people_of_the_workspace(self, workspace, case_a, case_b, role, seen):
        user = person(workspace)
        join(case_b, user, 20)
        if role:
            join(case_a, user, role)
        assert self.sees(case_a, user) is seen

    def test_a_public_project_is_not_enough(self, workspace, case_a):
        user = person(workspace)
        Project.objects.filter(id=case_a.id).update(network=2, project_lead=user)
        assert not self.sees(case_a, user)

    @pytest.mark.parametrize("right, seen", [(Right.PROJECTS_OVERVIEW, True), (Right.TEAM_OVERVIEW, False)])
    def test_rights(self, workspace, case_a, right, seen):
        role = WorkspaceRole.objects.create(workspace=workspace, name="Role", rights=[right.value])
        user = person(workspace)
        WorkspaceMember.objects.filter(member=user).update(custom_role=role)
        assert self.sees(case_a, user) is seen

    def test_who_left(self, workspace, case_a):
        left_project, left_workspace = person(workspace), person(workspace)
        join(case_a, left_project, is_active=False), join(case_a, left_workspace, 20)
        WorkspaceMember.objects.filter(member=left_workspace).update(is_active=False)
        assert not self.sees(case_a, left_project) and not self.sees(case_a, left_workspace)

    def test_guests_and_outsiders(self, workspace, case_a):
        guest, outsider = person(workspace, role=5), person(workspace, role=None)
        join(case_a, guest, 20), join(case_a, outsider, 20)
        other = Workspace.objects.create(name="Other", slug="other", owner=outsider)
        WorkspaceMember.objects.create(workspace=other, member=outsider, role=20)
        assert not self.sees(case_a, guest) and not self.sees(case_a, outsider)
        # Nor through the workspace they administer
        url = f"/api/workspaces/other/projects-overview/{case_a.id}/items/"
        assert request(outsider, url, kind="overdue").status_code == 404

    def test_archived_and_deleted_projects(self, gm, case_a):
        assert self.sees(case_a, gm)
        for field in ("archived_at", "deleted_at"):
            Project.all_objects.filter(id=case_a.id).update(archived_at=None, deleted_at=None)
            Project.all_objects.filter(id=case_a.id).update(**{field: timezone.now()})
            assert not self.sees(case_a, gm)

    def test_signed_out(self, case_a, api_client):
        url = f"/api/workspaces/{case_a.workspace.slug}/projects-overview/{case_a.id}/items/?kind=overdue"
        assert api_client.get(url).status_code == 401


def my_items(workspace, user):
    response = request(user, f"/api/workspaces/{workspace.slug}/home/my-items/")
    assert response.status_code == 200, response.data
    return json.loads(response.content)


class TestMyItems:
    def test_the_whole_answer(self, workspace, case_a):
        user = person(workspace, "Wang")
        join(case_a, user)
        logo = {"in_use": "emoji", "emoji": {"value": "128029"}}
        Project.objects.filter(id=case_a.id).update(logo_props=logo)
        item = add_item(case_a, "started", WEDNESDAY, [user], description_html="<p>Long</p>")
        nothing = {"total": 0, "items": []}
        assert my_items(workspace, user) == {
            "today": "2027-01-06",
            "overdue": nothing,
            "today_items": {
                "total": 1,
                "items": [
                    {
                        "id": str(item.id),
                        "sequence_id": 1,
                        "name": "Title",
                        "target_date": "2027-01-06",
                        "state": {"name": "started", "group": "started", "color": "#123456"},
                        "assignees": [{"id": str(user.id), "display_name": "Wang", "avatar_url": user.avatar_url}],
                        "project": {
                            "id": str(case_a.id),
                            "name": "Case A",
                            "identifier": "CASEA",
                            "logo_props": logo,
                        },
                    }
                ],
            },
            "this_week": nothing,
        }

    def test_where_each_date_goes(self, workspace, case_a, case_b):
        user, other = person(workspace), person(workspace)
        join(case_a, user), join(case_b, user, 20)
        for project in (case_a, case_b):
            for group in GROUPS:
                for target_date in (None, TUESDAY, WEDNESDAY, THURSDAY, SUNDAY, NEXT_MONDAY):
                    add_item(project, group, target_date, [user, other])
                    add_item(project, group, target_date, [other])
        found = my_items(workspace, user)
        assert {key: found[key]["total"] for key in ("overdue", "today_items", "this_week")} == {
            "overdue": 6,
            "today_items": 6,
            "this_week": 12,
        }
        assert {item["target_date"] for item in found["this_week"]["items"]} == {"2027-01-07", "2027-01-10"}

    def test_on_a_sunday_nothing_is_left_of_the_week(self, workspace, case_a, clock):
        user = person(workspace)
        join(case_a, user)
        (
            add_item(case_a, target_date=SUNDAY, assignees=[user]),
            add_item(case_a, target_date=NEXT_MONDAY, assignees=[user]),
        )
        clock.move_to("2027-01-10 12:00:00")
        found = my_items(workspace, user)
        assert (found["today_items"]["total"], found["this_week"]["total"]) == (1, 0)

    def test_at_most_twenty_of_each(self, workspace, case_a):
        user = person(workspace)
        join(case_a, user)
        for _ in range(22):
            add_item(case_a, target_date=TUESDAY, assignees=[user])
        found = my_items(workspace, user)["overdue"]
        assert (found["total"], len(found["items"])) == (22, 20)

    def test_only_of_projects_the_user_is_in(self, workspace, case_a, case_b):
        user = person(workspace)
        join(case_a, user, is_active=False)
        for project in (case_a, case_b):
            add_item(project, target_date=TUESDAY, assignees=[user])
        other = Workspace.objects.create(name="Other", slug="other", owner=user)
        WorkspaceMember.objects.create(workspace=other, member=user, role=20)
        foreign = new_project(other, "Foreign")
        join(foreign, user)
        add_item(foreign, target_date=TUESDAY, assignees=[user])
        assert my_items(workspace, user)["overdue"]["total"] == 0

    @pytest.mark.parametrize("field", ["archived_at", "deleted_at"])
    def test_not_of_archived_and_deleted_projects(self, workspace, case_a, field):
        user = person(workspace)
        join(case_a, user)
        add_item(case_a, target_date=TUESDAY, assignees=[user])
        assert my_items(workspace, user)["overdue"]["total"] == 1
        Project.objects.filter(id=case_a.id).update(**{field: timezone.now()})
        assert my_items(workspace, user)["overdue"]["total"] == 0

    def test_guests_see_what_the_project_shows_them(self, workspace, case_a):
        guest = person(workspace, role=5)
        join(case_a, guest, 5)
        add_item(case_a, target_date=TUESDAY, assignees=[guest])
        own = add_item(case_a, target_date=TUESDAY, assignees=[guest], created_by=guest)
        assert [item["id"] for item in my_items(workspace, guest)["overdue"]["items"]] == [str(own.id)]
        Project.objects.filter(id=case_a.id).update(guest_view_all_features=True)
        assert my_items(workspace, guest)["overdue"]["total"] == 2

    def test_who_is_not_in_the_workspace(self, workspace, api_client):
        url = f"/api/workspaces/{workspace.slug}/home/my-items/"
        assert request(person(workspace, role=None), url).status_code == 403
        assert api_client.get(url).status_code == 401


def test_the_number_of_queries_does_not_grow(workspace, gm):
    user = person(workspace)

    def add(name):
        project = new_project(workspace, name)
        join(project, user)
        people = [user, *(person(workspace) for _ in range(3))]
        for one in people:
            one.avatar_asset = FileAsset.objects.create(
                asset="a.png", size=1, entity_type=FileAsset.EntityTypeContext.USER_AVATAR
            )
            one.save()
        for target_date in (TUESDAY, WEDNESDAY, THURSDAY):
            add_item(project, "started", target_date, people)
        return project

    def count(project):
        found = []
        for ask in (lambda: items(project, gm), lambda: items(project, user), lambda: my_items(workspace, user)):
            with CaptureQueriesContext(connection) as queries:
                ask()
            found.append(len(queries))
        return found

    project = add("Case 1")
    before = count(project)
    for number in range(2, 5):
        add(f"Case {number}")
    for _ in range(5):
        add_item(project, "started", TUESDAY, [person(workspace), person(workspace)])
    assert count(project) == before
    assert max(before) <= 12, before


class TestFilters:
    @pytest.fixture
    def user(self, workspace, case_a):
        user = person(workspace)
        join(case_a, user)
        add_one_of_everything(case_a, user)
        return user

    def ids(self, project, user, filters, path=None, **params):
        path = path or f"projects/{project.id}/issues"
        url = f"/api/workspaces/{project.workspace.slug}/{path}/"
        response = request(user, url, filters=json.dumps(filters), **params)
        assert response.status_code == 200, response.data
        rows = response.data["results"] if isinstance(response.data, dict) else response.data
        return {str(row["id"]) for row in rows}

    def test_agrees_with_the_overview(self, case_a, user):
        """The filters that the numbers lead to"""
        still_open = {"state_group__in": "backlog,unstarted,started"}
        for kind, filters in {
            "overdue": {"is_overdue": True},
            "due_this_week": {"and": [still_open, {"target_date__range": "2027-01-06,2027-01-10"}]},
            "in_progress": {"state_group": "started"},
        }.items():
            assert self.ids(case_a, user, filters) == {item["id"] for item in items(case_a, user, kind)["items"]}
        unassigned = self.ids(case_a, user, {"and": [{"is_unassigned": True}, still_open]})
        stateless = {str(item.id) for item in Issue.objects.filter(state=None)}
        assert unassigned | stateless == {item["id"] for item in items(case_a, user, "unassigned")["items"]}

    @pytest.mark.parametrize("name", ["is_overdue", "is_unassigned"])
    def test_true_and_false_share_all_work_items(self, case_a, user, name):
        everything = {str(item.id) for item in Issue.issue_objects.filter(project=case_a)}
        yes, no = self.ids(case_a, user, {name: True}), self.ids(case_a, user, {name: False})
        assert yes and no and not yes & no and yes | no == everything
        assert self.ids(case_a, user, {"not": {name: True}}) == no
        assert self.ids(case_a, user, {"not": {name: False}}) == yes
        for same in ({name: "true"}, {f"{name}__exact": True}, {"and": [{name: "True"}]}):
            assert self.ids(case_a, user, same) == yes
        assert self.ids(case_a, user, {"or": [{name: True}, {name: False}]}) == everything

    @pytest.mark.parametrize("value", ["yes", 1, "2027-01-06"])
    def test_other_values_are_refused(self, case_a, user, value):
        url = f"/api/workspaces/{case_a.workspace.slug}/projects/{case_a.id}/issues/"
        assert request(user, url, filters=json.dumps({"is_overdue": value})).status_code == 400

    def test_the_today_of_the_user(self, case_a, user, clock):
        before = self.ids(case_a, user, {"is_overdue": True})
        # Still Wednesday in UTC
        clock.move_to("2027-01-06 23:00:00")
        assert self.ids(case_a, user, {"is_overdue": True}) == before
        user.user_timezone = "Asia/Taipei"
        user.save()
        assert len(self.ids(case_a, user, {"is_overdue": True})) == len(before) + 6

    def test_the_other_lists(self, case_a, user):
        overdue = self.ids(case_a, user, {"is_overdue": True})
        everything = ",".join(str(item.id) for item in Issue.objects.filter(project=case_a))
        assert self.ids(case_a, user, {"is_overdue": True}, "issues") == overdue
        assert self.ids(case_a, user, {"is_overdue": True}, f"projects/{case_a.id}/issues-detail") == overdue
        mine = self.ids(case_a, user, {"is_overdue": True}, f"user-issues/{user.id}")
        assert mine and mine < overdue
        # Which leaves out the one without a state
        listed = self.ids(case_a, user, {"is_overdue": True}, f"projects/{case_a.id}/issues/list", issues=everything)
        assert listed <= overdue and len(listed) >= len(overdue) - 1
        archived = {"archived_at": WEDNESDAY}
        Issue.objects.filter(id=next(iter(mine))).update(**archived)
        found = self.ids(case_a, user, {"is_overdue": True}, f"projects/{case_a.id}/archived-issues")
        assert next(iter(mine)) in found

    def test_grouped(self, case_a, user):
        url = f"/api/workspaces/{case_a.workspace.slug}/projects/{case_a.id}/issues/"
        response = request(user, url, filters=json.dumps({"is_unassigned": True}), group_by="state__group")
        assert response.status_code == 200, response.data
        assert response.data["total_count"] == len(self.ids(case_a, user, {"is_unassigned": True}))

    def test_saved_views_keep_them(self, workspace, case_a, user):
        client = APIClient()
        client.force_authenticate(user=user)
        rich_filters = {"and": [{"is_overdue__exact": True}, {"is_unassigned__exact": True}]}
        url = f"/api/workspaces/{workspace.slug}/projects/{case_a.id}/views/"
        response = client.post(url, {"name": "Late", "rich_filters": rich_filters}, format="json")
        assert response.status_code == 201, response.data
        saved = IssueView.objects.get(id=response.data["id"]).rich_filters
        assert saved == rich_filters
        assert len(self.ids(case_a, user, saved)) == 7
