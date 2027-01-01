# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The project overview: whose numbers a user may see, and what is counted.
The clock stands at noon UTC on Wednesday, 6 January 2027."""

import json
from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver
from django.utils import timezone
from freezegun import freeze_time
from rest_framework.test import APIClient

from beehive.db.models import (
    CalendarDay,
    FileAsset,
    Issue,
    Project,
    ProjectMember,
    ResourceBooking,
    State,
    Workspace,
    WorkspaceMember,
)
from beehive.tests.factories import UserFactory

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

MONDAY, TUESDAY, WEDNESDAY = date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 6)
SUNDAY, NEXT_MONDAY = date(2027, 1, 10), date(2027, 1, 11)
NO_NUMBERS = {
    "total": 0,
    "completed": 0,
    "in_progress": 0,
    "overdue": 0,
    "due_this_week": 0,
    "week_hours": 0,
    "week_open_hours": 0,
}


@pytest.fixture(autouse=True)
def clock():
    # Load the URLs, and with them pydantic, which cannot be imported while the clock stands still
    get_resolver().url_patterns
    with freeze_time("2027-01-06 12:00:00") as frozen:
        yield frozen
    timezone.deactivate()


@pytest.fixture
def gm(create_user):
    """The workspace admin, who is in no project"""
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


def add_item(project, group="unstarted", target_date=None, **fields):
    state = State.all_state_objects.filter(project=project, group=group).first() or State.objects.create(
        project=project, name=group, group=group, color="#000000"
    )
    return Issue.objects.create(project=project, name="Secret title", state=state, target_date=target_date, **fields)


def book(project, member=None, **fields):
    values = {"title": "Secret role", "start_date": MONDAY, "end_date": date(2027, 1, 8), "hours_per_day": 8, **fields}
    return ResourceBooking.objects.create(project=project, member=member, **values)


def get(workspace, user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client.get(f"/api/workspaces/{workspace.slug}/projects-overview/")


def overview(workspace, user):
    response = get(workspace, user)
    assert response.status_code == 200, response.data
    return json.loads(response.content)


def rows(workspace, user):
    return {row["name"]: row for row in overview(workspace, user)["projects"]}


def numbers(project, user):
    row = rows(project.workspace, user)[project.name]
    return {key: row[key] for key in NO_NUMBERS}


def test_the_whole_answer(workspace, gm, case_a):
    lead = person(workspace, "Chen", avatar="https://example.com/chen.png")
    join(case_a, lead, 20)
    logo = {"in_use": "emoji", "emoji": {"value": "128029"}}
    Project.objects.filter(id=case_a.id).update(project_lead=lead, logo_props=logo)
    add_item(case_a, "started", TUESDAY), add_item(case_a, "completed", TUESDAY), add_item(case_a, "backlog", SUNDAY)
    book(case_a, lead, hours_per_day=2.5), book(case_a, hours_per_day=1)
    response = get(workspace, gm)
    assert json.loads(response.content) == {
        "today": "2027-01-06",
        "week": {"start": "2027-01-04", "end": "2027-01-10"},
        "projects": [
            {
                "id": str(case_a.id),
                "name": "Case A",
                "identifier": "CASEA",
                "logo_props": logo,
                "is_member": False,
                "can_join": True,
                "leads": [
                    {"id": str(lead.id), "display_name": "Chen", "avatar_url": "https://example.com/chen.png"},
                ],
                "total": 3,
                "completed": 1,
                "in_progress": 1,
                "overdue": 1,
                "due_this_week": 1,
                "unassigned": 2,
                "week_hours": 12.5,
                "week_open_hours": 5,
            }
        ],
    }
    assert "Secret" not in response.content.decode()


class TestWhoSeesWhat:
    def test_workspace_admin_sees_all(self, workspace, gm, case_a, case_b):
        """Joined or not, and whatever their role in the project"""
        new_project(workspace, "Case C")
        join(case_a, gm, 5), join(case_b, gm, 20, is_active=False)
        found = overview(workspace, gm)["projects"]
        assert [(row["name"], row["is_member"]) for row in found] == [
            ("Case A", True),
            ("Case B", False),
            ("Case C", False),
        ]

    @pytest.mark.parametrize("role, seen", [(20, True), (15, True), (5, False)])
    def test_others_see_where_they_are_at_least_members(self, workspace, case_a, case_b, role, seen):
        user = person(workspace)
        join(case_a, user, role)
        # Being public or led by the user does not make it theirs
        Project.objects.filter(id=case_b.id).update(network=2, project_lead=user)
        found = rows(workspace, user)
        assert list(found) == (["Case A"] if seen else [])
        assert all(row["is_member"] for row in found.values())

    def test_no_projects(self, workspace, case_a):
        assert overview(workspace, person(workspace))["projects"] == []

    def test_who_left_the_project(self, workspace, case_a, case_b):
        user = person(workspace)
        join(case_a, user, 20, is_active=False), join(case_b, user, 20)
        assert list(rows(workspace, user)) == ["Case B"]

    def test_who_was_removed_and_added_again(self, workspace, case_a):
        user = person(workspace)
        join(case_a, user, 20, deleted_at=timezone.now())
        # In bulk, because save() would add the user's project settings a second time
        ProjectMember.objects.bulk_create([ProjectMember(project=case_a, workspace=workspace, member=user, role=5)])
        assert rows(workspace, user) == {}

    @pytest.mark.parametrize("role", [20, 15])
    def test_who_left_the_workspace(self, workspace, case_a, role):
        user = person(workspace, role=role)
        join(case_a, user, 20)
        WorkspaceMember.objects.filter(member=user).update(is_active=False)
        assert get(workspace, user).status_code == 403

    def test_workspace_guest(self, workspace, case_a):
        user = person(workspace, role=5)
        join(case_a, user, 20)
        assert get(workspace, user).status_code == 403

    def test_outsider(self, workspace, case_a):
        """Also with a project membership, and as the admin of another workspace"""
        user = person(workspace, role=None)
        join(case_a, user, 20)
        other = Workspace.objects.create(name="Other", slug="other", owner=user)
        WorkspaceMember.objects.create(workspace=other, member=user, role=20)
        assert get(workspace, user).status_code == 403

    def test_signed_out(self, workspace, api_client):
        assert api_client.get(f"/api/workspaces/{workspace.slug}/projects-overview/").status_code == 401

    def test_nothing_of_another_workspace(self, workspace, gm, case_a):
        user = person(workspace)
        other = Workspace.objects.create(name="Other", slug="other", owner=gm)
        for member, role in ((gm, 20), (user, 15)):
            WorkspaceMember.objects.create(workspace=other, member=member, role=role)
        foreign = new_project(other, "Foreign")
        join(foreign, user, 20), join(foreign, gm, 20), join(case_a, user)
        add_item(foreign, target_date=TUESDAY), book(foreign, user), book(foreign)
        for viewer in (gm, user):
            assert list(rows(workspace, viewer)) == ["Case A"]
            assert numbers(case_a, viewer) == NO_NUMBERS
            assert list(rows(other, viewer)) == ["Foreign"]

    @pytest.mark.parametrize("field", ["archived_at", "deleted_at"])
    def test_archived_and_deleted_projects(self, workspace, gm, case_a, case_b, field):
        user = person(workspace)
        join(case_a, user), join(case_b, user)
        Project.objects.filter(id=case_a.id).update(**{field: timezone.now()})
        for viewer in (gm, user):
            assert list(rows(workspace, viewer)) == ["Case B"]


class TestLeads:
    def names(self, project, user):
        return [lead["display_name"] for lead in rows(project.workspace, user)[project.name]["leads"]]

    def test_the_project_lead_alone(self, workspace, gm, case_a):
        lead = person(workspace, "Lin")
        row = join(case_a, lead, 20)
        chen = join(case_a, person(workspace, "Chen"), 20)
        Project.objects.filter(id=case_a.id).update(project_lead=lead)
        assert self.names(case_a, gm) == ["Lin"]
        # Of the time before the field and the role had to agree
        ProjectMember.objects.filter(id=row.id).update(role=15)
        assert self.names(case_a, gm) == ["Chen"]
        ProjectMember.objects.filter(id=chen.id).update(role=15)
        assert self.names(case_a, gm) == ["Lin"]

    def test_without_one_the_active_admins(self, workspace, gm, case_a, case_b):
        for name in ("Lin", "Chen"):
            join(case_a, person(workspace, name), 20)
        join(case_a, person(workspace, "Member"))
        join(case_a, person(workspace, "Left"), 20, is_active=False)
        join(case_a, person(workspace, "Bot", is_bot=True), 20)
        join(case_b, person(workspace, "Wang"), 20)
        assert self.names(case_a, gm) == ["Chen", "Lin"]
        assert self.names(case_b, gm) == ["Wang"]

    def test_nobody(self, gm, case_a):
        assert self.names(case_a, gm) == []

    def test_avatars(self, workspace, gm, case_a):
        user = person(workspace)
        join(case_a, user, 20)
        assert rows(workspace, gm)["Case A"]["leads"][0]["avatar_url"] is None
        user.avatar_asset = FileAsset.objects.create(
            asset="chen.png", size=1, entity_type=FileAsset.EntityTypeContext.USER_AVATAR
        )
        user.save()
        assert (
            rows(workspace, gm)["Case A"]["leads"][0]["avatar_url"] == f"/api/assets/v2/static/{user.avatar_asset_id}/"
        )


class TestWorkItems:
    def test_state_groups(self, gm, case_a, case_b):
        """Each one is overdue, unless it is done"""
        for group in ("backlog", "unstarted", "started", "started", "completed", "cancelled", "triage"):
            add_item(case_a, group, TUESDAY)
        assert numbers(case_a, gm) == {**NO_NUMBERS, "total": 5, "completed": 1, "in_progress": 2, "overdue": 4}
        assert numbers(case_b, gm) == NO_NUMBERS

    def test_only_cancelled(self, gm, case_a):
        add_item(case_a, "cancelled", TUESDAY)
        assert numbers(case_a, gm) == NO_NUMBERS

    def test_without_a_state(self, gm, case_a):
        item = add_item(case_a, target_date=TUESDAY)
        Issue.objects.filter(id=item.id).update(state=None)
        assert numbers(case_a, gm) == {**NO_NUMBERS, "total": 1, "overdue": 1}

    @pytest.mark.parametrize(
        "fields", [{"is_draft": True}, {"archived_at": date(2027, 1, 1)}, {"deleted_at": "2027-01-01T00:00:00Z"}]
    )
    def test_drafts_archived_and_deleted(self, gm, case_a, fields):
        item = add_item(case_a, "started", TUESDAY)
        assert numbers(case_a, gm)["total"] == 1
        Issue.objects.filter(id=item.id).update(**fields)
        assert numbers(case_a, gm) == NO_NUMBERS

    @pytest.mark.parametrize("group, counts", [("started", True), ("completed", False), ("cancelled", False)])
    @pytest.mark.parametrize(
        "target_date, overdue, due_this_week",
        [
            (None, 0, 0),
            (date(2026, 1, 1), 1, 0),
            (TUESDAY, 1, 0),
            (WEDNESDAY, 0, 1),
            (SUNDAY, 0, 1),
            (NEXT_MONDAY, 0, 0),
        ],
    )
    def test_dates(self, gm, case_a, target_date, overdue, due_this_week, group, counts):
        add_item(case_a, group, target_date)
        found = numbers(case_a, gm)
        assert (found["overdue"], found["due_this_week"]) == ((overdue, due_this_week) if counts else (0, 0))


class TestToday:
    @pytest.mark.parametrize(
        "now, zone, today, week, overdue, due_this_week, hours",
        [
            # Still Sunday in UTC, Monday in Taipei
            ("2027-01-10 15:59:59", "Asia/Taipei", "2027-01-10", ("2027-01-04", "2027-01-10"), 0, 1, 1),
            ("2027-01-10 16:00:00", "Asia/Taipei", "2027-01-11", ("2027-01-11", "2027-01-17"), 1, 1, 2),
            ("2027-01-10 16:00:00", "UTC", "2027-01-10", ("2027-01-04", "2027-01-10"), 0, 1, 1),
            # Already Monday in UTC, still Sunday in New York
            ("2027-01-11 04:59:59", "America/New_York", "2027-01-10", ("2027-01-04", "2027-01-10"), 0, 1, 1),
            ("2027-01-11 04:59:59", "UTC", "2027-01-11", ("2027-01-11", "2027-01-17"), 1, 1, 2),
        ],
    )
    def test_is_that_of_the_user(
        self, gm, workspace, case_a, clock, now, zone, today, week, overdue, due_this_week, hours
    ):
        """One work item is due on the Sunday, one on the Monday after it"""
        add_item(case_a, target_date=SUNDAY), add_item(case_a, target_date=NEXT_MONDAY)
        # The project's own timezone does not matter
        Project.objects.filter(id=case_a.id).update(timezone="Pacific/Auckland")
        book(case_a, start_date=SUNDAY, end_date=SUNDAY, weekdays=[7], hours_per_day=1, is_overtime=True)
        book(case_a, start_date=NEXT_MONDAY, end_date=NEXT_MONDAY, hours_per_day=2)
        gm.user_timezone = zone
        gm.save()
        clock.move_to(now)
        found = overview(workspace, gm)
        assert (found["today"], found["week"]) == (today, {"start": week[0], "end": week[1]})
        row = found["projects"][0]
        assert (row["overdue"], row["due_this_week"], row["week_open_hours"]) == (overdue, due_this_week, hours)


class TestHours:
    @pytest.mark.parametrize("is_open", [False, True])
    @pytest.mark.parametrize(
        "fields, hours",
        [
            ({}, 40),
            ({"start_date": date(2026, 12, 1), "end_date": date(2027, 2, 28)}, 40),
            ({"start_date": date(2026, 12, 1), "end_date": TUESDAY}, 16),
            ({"start_date": date(2027, 1, 8), "end_date": date(2027, 2, 28)}, 8),
            ({"start_date": date(2026, 12, 1), "end_date": date(2027, 2, 28), "weekdays": [1, 7]}, 8),
            (
                {
                    "start_date": date(2026, 12, 1),
                    "end_date": date(2027, 2, 28),
                    "weekdays": [1, 7],
                    "is_overtime": True,
                },
                16,
            ),
            ({"hours_per_day": 0.25, "weekdays": [1, 2, 3]}, 0.75),
            # Only days that are not of this week, or not worked on
            ({"start_date": date(2026, 12, 28), "end_date": date(2027, 1, 3), "weekdays": [1, 2, 3, 4, 5, 6, 7]}, 0),
            ({"start_date": NEXT_MONDAY, "end_date": date(2027, 1, 15)}, 0),
            ({"start_date": date(2027, 1, 9), "end_date": SUNDAY}, 0),
        ],
    )
    def test_of_this_week(self, workspace, gm, case_a, fields, hours, is_open):
        user = person(workspace)
        join(case_a, user)
        book(case_a, None if is_open else user, **fields)
        assert numbers(case_a, gm) == {**NO_NUMBERS, "week_open_hours" if is_open else "week_hours": hours}

    def test_by_project(self, workspace, gm, case_a, case_b):
        """A member of one project sees its hours, and none of the hours in others"""
        wang, chen = person(workspace), person(workspace)
        join(case_a, wang), join(case_b, wang), join(case_a, chen)
        book(case_a, wang, hours_per_day=2), book(case_a, chen, hours_per_day=3), book(case_b, wang, hours_per_day=4)
        book(case_a, hours_per_day=1), book(case_a, hours_per_day=1), book(case_b, hours_per_day=5)
        for viewer in (gm, chen):
            found = numbers(case_a, viewer)
            assert (found["week_hours"], found["week_open_hours"]) == (25, 10)
        found = numbers(case_b, gm)
        assert (found["week_hours"], found["week_open_hours"]) == (20, 25)

    def test_with_a_holiday_and_a_worked_saturday(self, workspace, gm, case_a):
        user = person(workspace)
        join(case_a, user)
        for day, kind in ((TUESDAY, "off"), (date(2027, 1, 9), "working")):
            CalendarDay.objects.create(workspace=workspace, date=day, kind=kind)
        book(case_a, user, end_date=SUNDAY, weekdays=[1, 2, 6, 7])
        book(case_a, user, end_date=TUESDAY, hours_per_day=1, is_overtime=True)
        # Monday and Saturday, and two hours of overtime
        assert numbers(case_a, gm)["week_hours"] == 18

    @pytest.mark.parametrize("left", [ProjectMember, WorkspaceMember])
    def test_of_people_who_left(self, workspace, gm, case_a, left):
        user = person(workspace)
        join(case_a, user)
        book(case_a, user)
        left.objects.filter(member=user).update(is_active=False)
        assert numbers(case_a, gm) == NO_NUMBERS

    def test_deleted_bookings(self, workspace, gm, case_a):
        user = person(workspace)
        join(case_a, user)
        for booking in (book(case_a, user), book(case_a)):
            ResourceBooking.objects.filter(id=booking.id).update(deleted_at=timezone.now())
        assert numbers(case_a, gm) == NO_NUMBERS


def test_the_number_of_queries_does_not_grow(workspace, gm):
    member = person(workspace)

    def add_projects(names):
        for name in names:
            users = [person(workspace) for _ in range(3)]
            for user in users:
                user.avatar_asset = FileAsset.objects.create(
                    asset="a.png", size=1, entity_type=FileAsset.EntityTypeContext.USER_AVATAR
                )
                user.save()
            for project in (
                new_project(workspace, f"Led {name}", project_lead=users[0]),
                new_project(workspace, f"Not led {name}"),
            ):
                join(project, member)
                for user in users:
                    join(project, user, 20)
                    book(project, user)
                    add_item(project, target_date=TUESDAY)
                book(project)

    def queries():
        counts = []
        for viewer in (gm, member):
            with CaptureQueriesContext(connection) as captured:
                assert get(workspace, viewer).status_code == 200
            counts.append(len(captured))
        return counts

    add_projects("A")
    few = queries()
    add_projects("BCDEF")
    assert len(overview(workspace, member)["projects"]) == 12
    assert queries() == few
