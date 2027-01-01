# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Work items that take their assignees' time by themselves, wherever hours are counted. "Case A" is the project under
test, "Case B" somebody else's. The week is that of Monday, 4 January 2027."""

import json
from datetime import date, datetime, time, timezone
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient

from beehive.db.models import (
    Absence,
    CalendarDay,
    DraftIssue,
    GitlabConnection,
    GitlabIssueSync,
    GitlabProjectSync,
    Issue,
    IssueAssignee,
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
FRIDAY, SATURDAY, SUNDAY = date(2027, 1, 8), date(2027, 1, 9), date(2027, 1, 10)
WEEK = {"from": "2027-01-04", "to": "2027-01-10"}
SECRET = "Secret title"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def person(workspace, name, role=15):
    user = UserFactory(display_name=name)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def join(project, user, role=15, **fields):
    return ProjectMember.objects.create(project=project, member=user, role=role, **fields)


@pytest.fixture(autouse=True)
def no_tasks():
    with (
        mock.patch("beehive.app.views.issue.base.issue_activity"),
        mock.patch("beehive.app.views.issue.base.model_activity"),
        mock.patch("beehive.app.views.issue.base.issue_description_version_task"),
        mock.patch("beehive.app.views.issue.base.recent_visited_task"),
        mock.patch("beehive.app.views.workspace.draft.issue_activity"),
        mock.patch("beehive.api.views.issue.issue_activity"),
        mock.patch("beehive.api.views.issue.model_activity"),
        mock.patch("beehive.db.mixins.soft_delete_related_objects"),
        mock.patch("beehive.app.views.issue.base.base_host", return_value="http://test"),
        mock.patch("beehive.app.views.workspace.draft.base_host", return_value="http://test"),
    ):
        yield
    django_timezone.deactivate()


@pytest.fixture
def plan(workspace, create_user):
    a = Project.objects.create(name="Case A", identifier="AAA", workspace=workspace)
    b = Project.objects.create(name="Case B", identifier="BBB", workspace=workspace)
    pm_a, pm_b = person(workspace, "Chen"), person(workspace, "Lin")
    wang, zhou = person(workspace, "Wang"), person(workspace, "Zhou")
    join(a, pm_a, 20), join(b, pm_b, 20), join(b, wang), join(b, zhou), join(a, zhou)
    join(a, wang, is_system_engineer=True)
    return SimpleNamespace(
        workspace=workspace,
        root=f"/api/workspaces/{workspace.slug}",
        a=a,
        b=b,
        pm_a=pm_a,
        wang=wang,
        zhou=zhou,
        gm=client_for(create_user),
        as_pm_a=client_for(pm_a),
        as_pm_b=client_for(pm_b),
        as_wang=client_for(wang),
    )


def add_item(project, *assignees, group="unstarted", hours=40, start=MONDAY, end=FRIDAY, completed=None, **fields):
    state, _ = State.all_state_objects.get_or_create(
        project=project, group=group, defaults={"name": group, "color": "#000000"}
    )
    item = Issue.objects.create(
        **{"name": SECRET, **fields},
        project=project,
        state=state,
        estimated_hours=hours,
        start_date=start,
        target_date=end,
    )
    for user in assignees:
        IssueAssignee.objects.create(project=project, issue=item, assignee=user)
    if completed:
        Issue.objects.filter(id=item.id).update(completed_at=completed)
    return item


def book(project, member=None, **fields):
    values = {"title": "" if member else "Tester", "start_date": MONDAY, "end_date": FRIDAY, "hours_per_day": 8}
    return ResourceBooking.objects.create(project=project, member=member, **{**values, **fields})


def away(plan, member, day, start_time=None, end_time=None):
    return Absence.objects.create(
        workspace=plan.workspace,
        member=member,
        start_date=day,
        end_date=day,
        start_time=start_time,
        end_time=end_time,
    )


def content(response, status=200):
    assert response.status_code == status, response.content
    return json.loads(response.content)


def overview(plan, client=None, **params):
    return content((client or plan.gm).get(f"{plan.root}/bookings/overview/", {**WEEK, **params}))


def row_of(plan, user, **options):
    return next(row for row in overview(plan, **options)["members"] if row["member_id"] == str(user.id))


def hours_of(plan, user):
    """By day of the month"""
    return {int(day[-2:]): found["hours"] for day, found in row_of(plan, user)["days"].items()}


def planned(plan, client=None, project=None, **params):
    return content((client or plan.as_pm_a).get(f"{plan.root}/projects/{(project or plan.a).id}/planned-work/", params))


def check(plan, *assignees, client=None, status=200, **data):
    body = {
        "estimated_hours": 40,
        "start_date": "2027-01-04",
        "target_date": "2027-01-08",
        "is_overtime": False,
        "assignee_ids": [str(user.id) for user in assignees],
        "hour_shares": {},
        **data,
    }
    url = f"{plan.root}/projects/{plan.a.id}/planned-work/check/"
    return content((client or plan.as_pm_a).post(url, body, format="json"), status)


def try_to_book(plan, member, client=None, **data):
    body = {
        "start_date": "2027-01-04",
        "end_date": "2027-01-08",
        "hours_per_day": 8,
        "member_id": str(member.id),
        **data,
    }
    return (client or plan.as_pm_a).post(f"{plan.root}/projects/{plan.a.id}/bookings/", body, format="json")


def availability(plan, user, **params):
    rows = content(plan.as_pm_a.get(f"{plan.root}/projects/{plan.a.id}/bookings/availability/", {**WEEK, **params}))
    return next(row for row in rows if row["member_id"] == str(user.id))


def week_numbers(plan, project):
    rows = content(plan.gm.get(f"{plan.root}/projects-overview/"))["projects"]
    row = next(row for row in rows if row["id"] == str(project.id))
    return row["week_hours"], row["week_open_hours"]


class TestSchedule:
    def test_even_over_the_working_days(self, plan):
        CalendarDay.objects.create(workspace=plan.workspace, date=TUESDAY, kind="off", name="Holiday")
        item = add_item(plan.a, plan.wang, hours=20, end=SUNDAY)
        assert hours_of(plan, plan.wang) == {4: 5, 6: 5, 7: 5, 8: 5}
        row = row_of(plan, plan.wang)
        assert (row["total_hours"], row["overtime_hours"], row["bookings"]) == (20, 0, [])
        assert row["days"]["2027-01-04"]["by_project"] == {str(plan.a.id): 5}
        assert row["work_items"] == [
            {
                "id": str(item.id),
                "project_id": str(plan.a.id),
                "sequence_id": item.sequence_id,
                "name": SECRET,
                "member_id": str(plan.wang.id),
                "wanted_role": "",
                "start_date": "2027-01-04",
                "end_date": "2027-01-10",
                "weekdays": [1, 2, 3, 4, 5, 6, 7],
                "hours_per_day": 5,
                "hours": 20,
                "is_overtime": False,
                "is_completed": False,
                "is_member_active": True,
                "is_other": False,
            }
        ]

    def test_days_and_holidays_outside_of_the_range_count(self, plan):
        """14 days from 28 December, one of them a holiday before the range: 9 working days"""
        CalendarDay.objects.create(workspace=plan.workspace, date=date(2027, 1, 1), kind="off")
        add_item(plan.a, plan.wang, hours=18, start=date(2026, 12, 28))
        assert hours_of(plan, plan.wang) == dict.fromkeys([4, 5, 6, 7, 8], 2)
        assert [day["date"] for day in overview(plan)["calendar"]["days"]] == []

    def test_equal_parts_are_rounded_only_in_the_answer(self, plan):
        add_item(plan.a, plan.wang, plan.zhou, plan.pm_a, hours=10, end=MONDAY)
        assert hours_of(plan, plan.wang) == {4: 3.33}
        assert week_hours_on(plan, "2027-01-04") == 10

    def test_weights(self, plan):
        item = add_item(plan.a, plan.wang, plan.zhou, hour_shares={str(plan.wang.id): 1, str(plan.zhou.id): 3})
        assert (hours_of(plan, plan.wang)[4], hours_of(plan, plan.zhou)[4]) == (2, 6)
        # The total changes, the split does not
        Issue.objects.filter(id=item.id).update(estimated_hours=20)
        assert (hours_of(plan, plan.wang)[4], hours_of(plan, plan.zhou)[4]) == (1, 3)
        # Other assignees than the weights are for
        IssueAssignee.objects.create(project=plan.a, issue=item, assignee=plan.pm_a)
        assert hours_of(plan, plan.wang)[4] == hours_of(plan, plan.pm_a)[4] == 1.33

    def test_overtime(self, plan):
        add_item(plan.a, plan.wang, hours=14, end=SUNDAY, is_overtime=True)
        row = row_of(plan, plan.wang)
        assert (row["total_hours"], row["overtime_hours"]) == (0, 14)
        assert row["days"]["2027-01-10"] == {"hours": 0, "by_project": {}, "overtime_by_project": {str(plan.a.id): 2}}

    def test_only_days_off(self, plan):
        item = add_item(plan.a, plan.wang, start=SATURDAY, end=SUNDAY)
        assert row_of(plan, plan.wang)["work_items"] == []
        assert [(row["id"], row["reason"]) for row in planned(plan)["unscheduled"]] == [(str(item.id), "days_off")]

    def test_open(self, plan):
        item = add_item(plan.a, hours=10, wanted_role="system_engineer")
        found = overview(plan)
        assert all(not row["work_items"] and not row["days"] for row in found["members"])
        (row,) = found["open_work_items"]
        assert (row["id"], row["member_id"], row["is_member_active"]) == (str(item.id), None, None)
        assert (row["wanted_role"], row["hours_per_day"]) == ("system_engineer", 2)
        assert overview(plan, project_id=str(plan.b.id))["open_work_items"] == []

    @pytest.mark.parametrize("missing", ["hours", "start", "end"])
    def test_something_is_missing(self, plan, missing):
        add_item(plan.a, plan.wang, **{missing: None})
        assert row_of(plan, plan.wang)["work_items"] == []

    @pytest.mark.parametrize("why", ["cancelled", "triage", "archived", "draft", "deleted", "project archived"])
    def test_what_takes_nothing(self, plan, why):
        item = add_item(plan.a, plan.wang, group=why if why in ("cancelled", "triage") else "started")
        now = django_timezone.now()
        changes = {"archived": {"archived_at": now.date()}, "draft": {"is_draft": True}, "deleted": {"deleted_at": now}}
        Issue.objects.filter(id=item.id).update(**changes.get(why, {"name": SECRET}))
        if why == "project archived":
            Project.objects.filter(id=plan.a.id).update(archived_at=now)
        assert row_of(plan, plan.wang)["work_items"] == [] and hours_of(plan, plan.wang) == {}

    @pytest.mark.parametrize("left", [ProjectMember, WorkspaceMember])
    def test_who_left(self, plan, left):
        add_item(plan.a, plan.wang, plan.zhou)
        ProjectMember.objects.filter(member=plan.wang).update(is_system_engineer=False)
        left.objects.filter(member=plan.wang).update(is_active=False)
        assert {row["member_id"]: row["is_member_active"] for row in planned(plan)["items"]} == {
            str(plan.wang.id): False,
            str(plan.zhou.id): True,
        }
        assert hours_of(plan, plan.zhou)[4] == 4
        assert all(not row["work_items"] for row in overview(plan)["members"] if row["member_id"] == str(plan.wang.id))

    def test_parents_and_sub_items_each_count(self, plan):
        parent = add_item(plan.a, plan.wang, hours=5)
        add_item(plan.a, plan.wang, hours=10, parent=parent)
        assert hours_of(plan, plan.wang)[4] == 3


def week_hours_on(plan, day):
    return round(sum(row["days"][day]["hours"] for row in overview(plan)["members"] if day in row["days"]))


class TestCompleted:
    @pytest.mark.parametrize(
        "completed, zone, days",
        [
            (datetime(2027, 1, 5, 12), "UTC", [4, 5]),
            # Already Wednesday in Taipei
            (datetime(2027, 1, 5, 17), "Asia/Taipei", [4, 5, 6]),
            (datetime(2027, 1, 5, 17), "UTC", [4, 5]),
            (datetime(2027, 1, 20), "UTC", [4, 5, 6, 7, 8]),
            (datetime(2027, 1, 3), "UTC", []),
        ],
    )
    def test_the_days_after_it_are_free(self, plan, create_user, completed, zone, days):
        """In the timezone of the workspace, not of who asks"""
        Workspace.objects.filter(id=plan.workspace.id).update(timezone=zone)
        create_user.user_timezone = "America/New_York"
        create_user.save()
        add_item(plan.a, plan.wang, group="completed", completed=completed.replace(tzinfo=timezone.utc))
        assert hours_of(plan, plan.wang) == dict.fromkeys(days, 8)
        items = planned(plan)["items"]
        assert [row["end_date"][-2:] for row in items] == [f"{day:02}" for day in days[-1:]]
        assert all(row["is_completed"] and row["hours"] == 40 for row in items)


class TestLargerOneCounts:
    @pytest.mark.parametrize("booked, item, hours", [(8, 20, 8), (2, 20, 4), (4, 20, 4)])
    def test_overview(self, plan, booked, item, hours):
        book(plan.a, plan.wang, hours_per_day=booked), add_item(plan.a, plan.wang, hours=item)
        assert row_of(plan, plan.wang)["total_hours"] == hours * 5

    def test_each_project_and_overtime_for_itself(self, plan):
        book(plan.a, plan.wang, hours_per_day=2), add_item(plan.b, plan.wang, hours=20)
        add_item(plan.a, plan.wang, hours=5, is_overtime=True)
        row = row_of(plan, plan.wang)
        assert (row["total_hours"], row["overtime_hours"]) == (30, 5)
        assert row["days"]["2027-01-04"]["by_project"] == {str(plan.a.id): 2, str(plan.b.id): 4}

    def test_project_overview(self, plan):
        today = django_timezone.localdate()
        fields = {"start": today, "end": today, "is_overtime": True}
        booked = {"start_date": today, "end_date": today, "is_overtime": True, "weekdays": [1, 2, 3, 4, 5, 6, 7]}
        add_item(plan.a, plan.wang, plan.zhou, hours=8, **fields)
        book(plan.a, plan.wang, hours_per_day=6, **booked), book(plan.a, plan.zhou, hours_per_day=1, **booked)
        add_item(plan.a, hours=2, **fields), add_item(plan.a, hours=3, **fields)
        book(plan.a, hours_per_day=4, **booked)
        # 6 for Wang and 4 for Zhou, and 5 that are open
        assert week_numbers(plan, plan.a) == (10, 5)
        assert week_numbers(plan, plan.b) == (0, 0)


class TestBooking:
    def test_work_items_of_another_project_take_time(self, plan):
        add_item(plan.b, plan.wang, hours=20)
        response = try_to_book(plan, plan.wang, hours_per_day=5)
        found = content(response, 409)
        assert (found["code"], found["conflict_count"]) == ("BOOKING_CONFLICT", 5)
        assert found["conflicts"][0]["taken_by"] == [
            {"project_name": "Case B", "managers": ["Lin"], "is_this_project": False, "hours": 4}
        ]
        assert SECRET not in response.content.decode() and str(plan.b.id) not in response.content.decode()
        assert try_to_book(plan, plan.wang, hours_per_day=4).status_code == 201

    def test_those_of_the_same_project_do_not(self, plan):
        add_item(plan.a, plan.wang)
        assert try_to_book(plan, plan.wang).status_code == 201
        assert hours_of(plan, plan.wang)[4] == 8
        # The booking itself does
        assert try_to_book(plan, plan.wang, hours_per_day=1).status_code == 409

    def test_the_larger_one_of_the_other_project(self, plan):
        add_item(plan.b, plan.wang, hours=20), book(plan.b, plan.wang, hours_per_day=3)
        assert try_to_book(plan, plan.wang, hours_per_day=4).status_code == 201

    def test_thirds_that_fill_a_day(self, plan):
        """8/3 of an hour three times leaves nothing, and does not take a hair more than there is"""
        for _ in range(3):
            add_item(plan.b, plan.wang, plan.zhou, plan.pm_a, hours=5, end=MONDAY)
        booked = {"end_date": "2027-01-04"}
        assert try_to_book(plan, plan.wang, hours_per_day=3, **booked).status_code == 201
        assert try_to_book(plan, plan.zhou, hours_per_day=3.25, **booked).status_code == 409

    def test_availability(self, plan):
        add_item(plan.b, plan.wang, hours=20), add_item(plan.a, plan.wang, hours=5)
        add_item(plan.b, plan.wang, hours=7, end=SUNDAY, is_overtime=True)
        row = availability(plan, plan.wang, hours_per_day=4)
        assert (row["is_available"], row["free_hours_min"], row["is_system_engineer"]) == (True, 4, True)
        other = {"project_name": "Case B", "managers": ["Lin"], "is_this_project": False}
        every_day = {"start_date": "2027-01-04", "weekdays": [1, 2, 3, 4, 5, 6, 7]}
        assert sorted(row["taken"], key=lambda one: one["is_overtime"]) == [
            {**other, **every_day, "end_date": "2027-01-08", "hours_per_day": 4, "is_overtime": False},
            {**other, **every_day, "end_date": "2027-01-10", "hours_per_day": 1, "is_overtime": True},
        ]
        assert availability(plan, plan.wang, hours_per_day=4.25)["conflict_count"] == 5
        assert availability(plan, plan.zhou)["is_system_engineer"] is False

    def test_no_more_than_24_hours(self, plan):
        item = add_item(plan.b, plan.wang, hours=60, is_overtime=True, end=FRIDAY)
        assert try_to_book(plan, plan.wang, is_overtime=True, hours_per_day=12).status_code == 201
        refused = content(try_to_book(plan, plan.wang, is_overtime=True, hours_per_day=0.25), 400)
        assert refused["code"] == "TOO_MANY_HOURS"
        # In the project itself they are what the booking is for
        Issue.objects.filter(id=item.id).update(project_id=plan.a.id)
        assert try_to_book(plan, plan.wang, is_overtime=True, hours_per_day=12).status_code == 201

    def test_absence_collisions(self, plan):
        add_item(plan.a, plan.wang, hours=20), book(plan.a, plan.wang, hours_per_day=2)
        add_item(plan.b, plan.wang, hours=10), add_item(plan.b, plan.wang, is_overtime=True)
        body = {"start_date": "2027-01-04", "end_date": "2027-01-04", "start_time": "09:00", "end_time": "12:00"}
        response = plan.as_wang.post(f"{plan.root}/absences/", body, format="json")
        assert content(response, 201)["collisions"] == [
            {"date": "2027-01-04", "absent_hours": 3, "project_name": "Case A", "hours": 4},
            {"date": "2027-01-04", "absent_hours": 3, "project_name": "Case B", "hours": 2},
        ]

    def test_mine(self, plan):
        item = add_item(plan.a, plan.wang)
        add_item(plan.a, plan.zhou), add_item(plan.a)
        book(plan.b, plan.wang)
        url = f"{plan.root}/bookings/me/"
        found = content(plan.as_wang.get(url, WEEK))
        assert [(row["work_item_id"], row["title"], row["hours_per_day"]) for row in found] == [
            (None, "", 8),
            (str(item.id), SECRET, 8),
        ]
        assert content(plan.as_wang.get(url, {"from": "2027-01-09"})) == []


class TestPrivacy:
    def test_items_of_projects_one_may_not_look_into(self, plan):
        item = add_item(plan.b, plan.wang, hours=20)
        add_item(plan.b)
        response = plan.as_pm_a.get(f"{plan.root}/bookings/overview/", WEEK)
        found = content(response)
        (row,) = next(row for row in found["members"] if row["member_id"] == str(plan.wang.id))["work_items"]
        assert (row["is_other"], row["id"], row["name"], row["sequence_id"]) == (True, "", "", 0)
        assert (row["project_id"], row["hours_per_day"]) == (str(plan.b.id), 4)
        assert {"id": str(plan.b.id), "name": "Case B", "identifier": "", "logo_props": {}, "is_other": True} in found[
            "projects"
        ]
        assert found["open_work_items"] == []
        assert SECRET not in response.content.decode() and str(item.id) not in response.content.decode()

    def test_confidential_titles(self, plan):
        sync = GitlabProjectSync.objects.create(
            project=plan.a,
            connection=GitlabConnection.objects.create(
                project=plan.a,
                url="https://gitlab.example.com",
                token="x",
                gitlab_user_id=1,
                gitlab_username="x",
                actor=plan.pm_a,
            ),
            source_type="group",
            source_id=7,
            source_path="group",
            default_gitlab_project_id=100,
        )
        dated, dateless = add_item(plan.a, plan.wang), add_item(plan.a, plan.wang, end=None)
        for number, item in enumerate((dated, dateless)):
            GitlabIssueSync.objects.create(
                project=plan.a,
                project_sync=sync,
                issue=item,
                gitlab_issue_id=number,
                gitlab_project_id=100,
                gitlab_iid=number,
                is_confidential=True,
            )

        def names(client):
            found = planned(plan, client)
            (shown,) = row_of(plan, plan.wang, client=client)["work_items"]
            return [shown["name"], found["items"][0]["name"], found["unscheduled"][0]["name"]]

        numbers = [f"AAA-{dated.sequence_id}", f"AAA-{dated.sequence_id}", f"AAA-{dateless.sequence_id}"]
        assert names(plan.gm) == numbers
        assert names(plan.as_pm_a) == [SECRET] * 3


class TestPlannedWork:
    def test_range(self, plan):
        add_item(plan.a, plan.wang), add_item(plan.b, plan.wang)
        assert len(planned(plan)["items"]) == len(planned(plan, **WEEK)["items"]) == 1
        assert planned(plan, **{"from": "2027-01-09"})["items"] == []
        assert planned(plan, **{"to": "2027-01-03"})["items"] == []

    def test_unscheduled(self, plan):
        nobody, hours = add_item(plan.a, end=None), add_item(plan.a, plan.wang, hours=None)
        add_item(plan.a, hours=None), add_item(plan.a, plan.wang, hours=None, end=None)
        add_item(plan.a, end=None, group="completed"), add_item(plan.a, end=None, group="cancelled")
        add_item(plan.a, plan.wang), add_item(plan.b, end=None)
        found = planned(plan, **{"from": "2030-01-01"})
        assert (found["items"], found["unscheduled_total"]) == ([], 2)
        assert found["unscheduled"] == [
            {
                "id": str(hours.id),
                "sequence_id": hours.sequence_id,
                "name": SECRET,
                "assignee_ids": [str(plan.wang.id)],
                "wanted_role": "",
                "estimated_hours": None,
                "start_date": "2027-01-04",
                "target_date": "2027-01-08",
                "reason": "no_hours",
            },
            {
                "id": str(nobody.id),
                "sequence_id": nobody.sequence_id,
                "name": SECRET,
                "assignee_ids": [],
                "wanted_role": "",
                "estimated_hours": 40,
                "start_date": "2027-01-04",
                "target_date": None,
                "reason": "no_dates",
            },
        ]

    @pytest.mark.parametrize(
        "who, read, asks",
        [
            ("gm", 200, 403),
            ("gm as a guest", 200, 200),
            ("member", 200, 200),
            ("guest", 403, 403),
            ("not in the project", 403, 403),
            ("left the project", 403, 403),
            ("left the workspace", 403, 403),
        ],
    )
    def test_who(self, plan, who, read, asks):
        user = person(plan.workspace, "Somebody", 20 if who.startswith("gm") else 15)
        if who not in ("gm", "not in the project"):
            join(plan.a, user, 5 if who.endswith("guest") else 15, is_active=who != "left the project")
        if who == "left the workspace":
            WorkspaceMember.objects.filter(member=user).update(is_active=False)
        client = client_for(user)
        assert client.get(f"{plan.root}/projects/{plan.a.id}/planned-work/").status_code == read
        check(plan, plan.wang, client=client, status=asks)

    def test_signed_out(self, plan):
        url = f"{plan.root}/projects/{plan.a.id}/planned-work/"
        assert APIClient().get(url).status_code == APIClient().post(f"{url}check/").status_code == 401


class TestCheck:
    def test_enough_time(self, plan):
        found = check(plan, plan.wang, plan.zhou, hour_shares={str(plan.wang.id): 1, str(plan.zhou.id): 3})
        everything = {"is_available": True, "conflicts": [], "conflict_count": 0}
        assert found == {
            "status": "scheduled",
            "days": 5,
            "days_off": [],
            "people": [
                {"member_id": str(plan.wang.id), "hours": 10, "hours_per_day": 2, **everything},
                {"member_id": str(plan.zhou.id), "hours": 30, "hours_per_day": 6, **everything},
            ],
        }
        assert not Issue.objects.exists()

    @pytest.mark.parametrize(
        "data, status, days",
        [
            ({"estimated_hours": None}, "no_hours", 5),
            ({"start_date": None}, "no_dates", 0),
            ({"target_date": None}, "no_dates", 0),
            ({"target_date": "2027-01-03"}, "no_dates", 0),
            ({"start_date": "2027-01-09", "target_date": "2027-01-10"}, "days_off", 0),
        ],
    )
    def test_not_scheduled(self, plan, data, status, days):
        CalendarDay.objects.create(workspace=plan.workspace, date=SUNDAY, kind="off", name="Feast")
        found = check(plan, plan.wang, **data)
        assert (found["status"], found["days"], found["people"]) == (status, days, [])
        assert found["days_off"] == (
            [{"date": "2027-01-09", "name": ""}, {"date": "2027-01-10", "name": "Feast"}]
            if status == "days_off"
            else []
        )

    def test_another_project_takes_the_time(self, plan):
        add_item(plan.b, plan.wang, hours=20), book(plan.b, plan.wang, hours_per_day=3)
        assert check(plan, plan.wang, estimated_hours=20)["people"][0]["is_available"]
        (found,) = check(plan, plan.wang, estimated_hours=25)["people"]
        assert (found["is_available"], found["conflict_count"]) == (False, 5)
        assert found["conflicts"][0] == {
            "date": "2027-01-04",
            "taken_hours": 4,
            "available_hours": 8,
            "absent_hours": 0,
            "free_hours": 4,
            "requested_hours": 5,
            "taken_by": [{"project_name": "Case B", "managers": ["Lin"], "is_this_project": False, "hours": 4}],
        }
        assert SECRET not in json.dumps(found) and str(plan.b.id) not in json.dumps(found)

    def test_the_booking_of_the_project_covers_it(self, plan):
        book(plan.a, plan.wang, hours_per_day=6), book(plan.b, plan.wang, hours_per_day=2)
        assert check(plan, plan.wang, estimated_hours=30)["people"][0]["is_available"]
        assert not check(plan, plan.wang, estimated_hours=31)["people"][0]["is_available"]

    def test_other_work_items_of_the_project(self, plan):
        item = add_item(plan.a, plan.wang, hours=30)
        (found,) = check(plan, plan.wang, estimated_hours=15)["people"]
        (taken,) = found["conflicts"][0]["taken_by"]
        assert (taken["project_name"], taken["is_this_project"], taken["hours"]) == ("Case A", True, 6)
        # Without its own saved state
        assert check(plan, plan.wang, estimated_hours=15, issue_id=str(item.id))["people"][0]["is_available"]

    def test_the_id_of_another_projects_item_changes_nothing(self, plan):
        item = add_item(plan.b, plan.wang)
        assert check(plan, plan.wang) == check(plan, plan.wang, issue_id=str(item.id))
        assert check(plan, plan.wang) == check(plan, plan.wang, issue_id=str(uuid4()))

    def test_overtime_has_no_conflicts(self, plan):
        book(plan.b, plan.wang)
        found = check(plan, plan.wang, is_overtime=True, target_date="2027-01-10", estimated_hours=14)
        assert (found["days"], found["people"][0]["hours_per_day"], found["people"][0]["is_available"]) == (7, 2, True)

    def test_absence(self, plan):
        away(plan, plan.wang, TUESDAY, time(9), time(12))
        (found,) = check(plan, plan.wang)["people"]
        assert [(row["date"], row["absent_hours"], row["free_hours"]) for row in found["conflicts"]] == [
            ("2027-01-05", 3, 5)
        ]

    def test_people_who_are_not_in_the_project_all_look_the_same(self, plan):
        stranger, guest = person(plan.workspace, "Stranger"), person(plan.workspace, "Guest")
        join(plan.a, guest, 5)
        book(plan.b, stranger), away(plan, stranger, MONDAY)
        only_wang = check(plan, plan.wang)
        for user in (stranger, guest, UserFactory(), SimpleNamespace(id=uuid4())):
            assert check(plan, plan.wang, user) == only_wang

    @pytest.mark.parametrize(
        "data",
        [
            {"estimated_hours": 0.1},
            {"estimated_hours": 0},
            {"start_date": "soon"},
            {"assignee_ids": ["x"]},
            {"assignee_ids": "x"},
            {"hour_shares": {"x": 1}},
            {"hour_shares": []},
            {"is_overtime": None},
            {"issue_id": "x"},
        ],
    )
    def test_invalid(self, plan, data):
        assert check(plan, status=400, **data)["code"] == "INVALID"

    def test_for_ever(self, plan):
        """Any dates get an answer, and quickly"""
        found = check(plan, plan.wang, start_date="0001-01-01", target_date="9999-12-31", estimated_hours=9999)
        assert found["status"] == "scheduled" and found["people"][0]["hours_per_day"] == 0
        add_item(plan.b, plan.wang, start=date.min, end=date.max, hours=9999)
        assert hours_of(plan, plan.wang)[4] == 0 and try_to_book(plan, plan.wang).status_code == 201


HOURS = {"estimated_hours": 7.5, "is_overtime": True, "wanted_role": "system_engineer"}
NO_HOURS = {"estimated_hours": None, "is_overtime": False, "wanted_role": "", "hour_shares": {}}


def hours_in(row):
    return {field: row[field] for field in NO_HOURS}


class TestFields:
    def issues_url(self, plan):
        return f"{plan.root}/projects/{plan.a.id}/issues/"

    def test_create_and_change(self, plan):
        url = self.issues_url(plan)
        shares = {str(plan.wang.id): 1, str(plan.zhou.id): 2}
        assignees = {"assignee_ids": list(shares)}
        created = content(
            plan.as_pm_a.post(url, {"name": "x", **HOURS, **assignees, "hour_shares": shares}, format="json"), 201
        )
        assert hours_in(created) == {**HOURS, "hour_shares": shares}
        detail = f"{url}{created['id']}/"
        # Assignees that are written anew keep their shares
        assert plan.as_pm_a.patch(detail, assignees, format="json").status_code == 204
        assert hours_in(content(plan.as_pm_a.get(detail))) == {**HOURS, "hour_shares": shares}
        assert plan.as_pm_a.patch(detail, NO_HOURS, format="json").status_code == 204
        assert hours_in(content(plan.as_pm_a.get(detail))) == NO_HOURS
        assert hours_in(content(plan.as_pm_a.post(url, {"name": "y"}, format="json"), 201)) == NO_HOURS

    @pytest.mark.parametrize(
        "data",
        [
            {"estimated_hours": 0},
            {"estimated_hours": 0.3},
            {"estimated_hours": 10000},
            {"is_overtime": "perhaps"},
            {"wanted_role": "boss"},
            {"hour_shares": {"x": 1}},
            {"hour_shares": {str(uuid4()): 0}},
        ],
    )
    def test_invalid(self, plan, create_user, api_key_client, data):
        item = add_item(plan.a, hours=None)
        public = f"/api/v1/workspaces/{plan.workspace.slug}/projects/{plan.a.id}/issues/"
        join(plan.a, create_user, 20)
        for client, url in ((plan.as_pm_a, self.issues_url(plan)), (api_key_client, public)):
            for response in (
                client.post(url, {"name": "x", **data}, format="json"),
                client.patch(f"{url}{item.id}/", data, format="json"),
            ):
                assert response.status_code == 400 and list(response.data) == list(data)
        assert Issue.objects.count() == 1

    def test_public_api(self, plan, create_user, api_key_client):
        join(plan.a, create_user, 20)
        url = f"/api/v1/workspaces/{plan.workspace.slug}/projects/{plan.a.id}/issues/"
        created = content(api_key_client.post(url, {"name": "x", **HOURS}, format="json"), 201)
        assert hours_in(created) == {**HOURS, "hour_shares": {}}
        shares = {str(plan.wang.id): 2}
        changed = api_key_client.patch(
            f"{url}{created['id']}/", {"estimated_hours": 3, "hour_shares": shares}, format="json"
        )
        assert hours_in(content(changed)) == {**HOURS, "estimated_hours": 3, "hour_shares": shares}
        assert hours_in(content(api_key_client.get(url))["results"][0])["estimated_hours"] == 3

    def test_every_list(self, plan):
        parent = add_item(plan.a, hours=None)
        shares = {str(plan.wang.id): 1}
        item = add_item(plan.a, plan.wang, parent=parent, hours=7.5, is_overtime=True, hour_shares=shares)
        project = f"{plan.root}/projects/{plan.a.id}"

        def found(value):
            """The work item, wherever it is in an answer"""
            if isinstance(value, dict):
                if value.get("id") == str(item.id):
                    return [value]
                value = list(value.values())
            return [row for one in value for row in found(one)] if isinstance(value, list) else []

        for url in (
            f"{project}/issues/",
            f"{project}/issues/?group_by=priority",
            f"{project}/issues/?group_by=priority&sub_group_by=state_id",
            f"{project}/issues/list/?issues={item.id}",
            f"{project}/issues-detail/",
            f"{project}/v2/issues/",
            f"{project}/issues/{parent.id}/sub-issues/",
            f"{plan.root}/issues/",
        ):
            rows = found(content(plan.as_pm_a.get(url)))
            assert rows, url
            for row in rows:
                assert hours_in(row) == {
                    "estimated_hours": 7.5,
                    "is_overtime": True,
                    "wanted_role": "",
                    "hour_shares": shares,
                }, url

    @pytest.mark.parametrize(
        "order_by, expected",
        [("estimated_hours", ["2", "10b", "10a", "none"]), ("-estimated_hours", ["10b", "10a", "2", "none"])],
    )
    def test_order(self, plan, create_user, api_key_client, order_by, expected):
        """By number, the newer first among equals, and what has no hours last in both directions"""
        parent = add_item(plan.b, hours=None, name="parent")
        items = [
            add_item(plan.a, hours=hours, name=name, parent=parent)
            for name, hours in (("none", None), ("10a", 10), ("2", 2), ("10b", 10))
        ]
        project = f"{plan.root}/projects/{plan.a.id}"
        state = str(items[0].state_id)
        join(plan.a, create_user, 20)

        def names(rows):
            return [row["name"] for row in rows]

        def pages(client, url, **grouping):
            """All of a paginated list, of which a page has 3"""
            params = {"order_by": order_by, "per_page": 3, **grouping}
            first = content(client.get(url, params))
            second = content(client.get(url, {**params, "cursor": first["next_cursor"]}))
            return first["results"], second["results"]

        for client, url in (
            (plan.as_pm_a, f"{project}/issues/"),
            (plan.as_pm_a, f"{project}/issues-detail/"),
            (api_key_client, f"/api/v1/workspaces/{plan.workspace.slug}/projects/{plan.a.id}/issues/"),
        ):
            first, second = pages(client, url)
            assert (names(first), names(second)) == (expected[:3], expected[3:]), url

        first, second = pages(plan.as_pm_a, f"{project}/issues/", group_by="state_id")
        assert (names(first[state]["results"]), names(second[state]["results"])) == (expected[:3], expected[3:])
        first, second = pages(plan.as_pm_a, f"{project}/issues/", group_by="state_id", sub_group_by="priority")
        in_group = [names(page[state]["results"]["none"]["results"]) for page in (first, second)]
        assert in_group == [expected[:3], expected[3:]]

        ids = ",".join(str(item.id) for item in items)
        assert names(content(plan.as_pm_a.get(f"{project}/issues/list/?issues={ids}&order_by={order_by}"))) == expected

    def test_drafts(self, plan, create_user):
        join(plan.a, create_user, 20)
        url = f"{plan.root}/draft-issues/"
        created = content(plan.gm.post(url, {"name": "x", "project_id": str(plan.a.id), **HOURS}, format="json"), 201)
        assert HOURS.items() <= created.items()
        # The middleware that knows the user does not run for a client that is only authenticated by force
        DraftIssue.objects.update(created_by=create_user)
        assert HOURS.items() <= content(plan.gm.get(url))["results"][0].items()
        detail = f"{url}{created['id']}/"
        assert plan.gm.patch(detail, {"estimated_hours": 0.1}, format="json").status_code == 400
        assert plan.gm.patch(detail, {"estimated_hours": 5}, format="json").status_code == 204
        assert content(plan.gm.get(detail))["estimated_hours"] == 5
        # Also when the client does not send them
        shares = {str(plan.wang.id): 1}
        published = plan.gm.post(
            f"{plan.root}/draft-to-issue/{created['id']}/",
            {"name": "x", "wanted_role": "", "hour_shares": shares},
            format="json",
        )
        assert published.status_code == 201
        issue = Issue.objects.get()
        assert (issue.estimated_hours, issue.is_overtime, issue.wanted_role, issue.hour_shares) == (5, True, "", shares)


def test_the_number_of_queries_does_not_grow(plan):
    urls = [
        (plan.as_pm_a, f"{plan.root}/projects/{plan.a.id}/planned-work/"),
        (plan.as_pm_a, f"{plan.root}/projects/{plan.a.id}/bookings/availability/?from=2027-01-04&to=2027-03-31"),
        (plan.gm, f"{plan.root}/bookings/overview/?from=2027-01-04&to=2027-03-31"),
        (plan.as_pm_a, f"{plan.root}/bookings/overview/?from=2027-01-04&to=2027-03-31"),
        (plan.gm, f"{plan.root}/projects-overview/"),
    ]

    def add_people(number):
        for i in range(number):
            user = person(plan.workspace, f"Person {i}")
            for project in (plan.a, plan.b):
                join(project, user)
                add_item(project, user, plan.wang), add_item(project), add_item(project, user, end=None)
                add_item(project, user, group="completed", completed=datetime(2027, 1, 5, tzinfo=timezone.utc))

    def queries():
        counts = []
        for client, url in urls:
            with CaptureQueriesContext(connection) as captured:
                assert client.get(url).status_code == 200
            counts.append(len(captured))
        return counts

    add_people(1)
    few = queries()
    add_people(6)
    assert queries() == few
