# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Resource planning: who may see and change the bookings of a project, when a
person's time counts as taken, and what a project admin learns of the projects
that took it. "Case A" is the project under test, "Case B" somebody else's."""

import json
import threading
from datetime import date, time, timedelta
from time import sleep
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.db import connection, connections
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from beehive.app.views.resource_booking import base as views
from beehive.db.models import (
    Absence,
    CalendarDay,
    Project,
    ProjectMember,
    ResourceBooking,
    WorkCalendar,
    Workspace,
    WorkspaceMember,
)
from beehive.tests.factories import UserFactory

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

# Monday to Friday
WEEK = {"start_date": "2027-01-04", "end_date": "2027-01-08", "hours_per_day": 8}
SECRET_TITLE = "Secret title of B"
SECRET_NOTE = "Secret note of B"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def person(workspace, name=None, role=15):
    user = UserFactory(**({"display_name": name} if name else {}))
    if role:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def join(project, user, role=15, **fields):
    return ProjectMember.objects.create(project=project, member=user, role=role, **fields)


def bookings_url(project, booking_id=None):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/bookings/"
    return f"{url}{booking_id}/" if booking_id else url


def book(project, member=None, **fields):
    values = {
        "title": "" if member else "Backend engineer",
        "start_date": date(2027, 1, 4),
        "end_date": date(2027, 1, 8),
        "hours_per_day": 8,
        **fields,
    }
    return ResourceBooking.objects.create(project=project, member=member, **values)


@pytest.fixture
def plan(workspace, create_user):
    """Two cases, their managers, and Wang, who works on both. The GM is in neither."""
    a = Project.objects.create(name="Case A", identifier="AAA", workspace=workspace)
    b = Project.objects.create(name="Case B", identifier="BBB", workspace=workspace)
    pm_a, pm_b = person(workspace, "Chen"), person(workspace, "Lin")
    wang = person(workspace, "Wang")
    join(a, pm_a, 20), join(b, pm_b, 20), join(a, wang), join(b, wang)
    return SimpleNamespace(
        workspace=workspace,
        slug=workspace.slug,
        a=a,
        b=b,
        pm_a=pm_a,
        pm_b=pm_b,
        wang=wang,
        gm=client_for(create_user),
        as_pm_a=client_for(pm_a),
        as_pm_b=client_for(pm_b),
    )


def post(client, project, member=None, /, **data):
    body = {**WEEK, "member_id": str(member.id) if member else None, **data}
    return client.post(bookings_url(project), body, format="json")


def patch(client, booking, /, **data):
    return client.patch(bookings_url(booking.project, booking.id), data, format="json")


def availability(client, project, expected=200, **params):
    query = {"from": "2027-01-04", "to": "2027-01-08", **params}
    response = client.get(f"{bookings_url(project)}availability/", query)
    assert response.status_code == expected, response.data
    return {row["member_id"]: row for row in response.data} if expected == 200 else response


def overview(plan, **params):
    query = {"from": "2027-01-04", "to": "2027-01-10", **params}
    response = plan.gm.get(f"/api/workspaces/{plan.slug}/bookings/overview/", query)
    assert response.status_code == 200, response.data
    return json.loads(response.content)


def row_of(plan, user):
    return next(row for row in overview(plan)["members"] if row["member_id"] == str(user.id))


def assert_nothing_of_b_but_its_name(response, plan, *booked):
    """On the whole answer, not on the fields that are known to be there"""
    text = response.content.decode()
    booked_ids = [str(booking.id) for booking in booked]
    for secret in [SECRET_TITLE, SECRET_NOTE, str(plan.b.id), plan.b.identifier, str(plan.pm_b.id), *booked_ids]:
        assert secret not in text


class TestRights:
    @pytest.mark.parametrize(
        "who, read, write",
        [
            ("gm", 200, True),
            ("gm in the project as a member", 200, True),
            ("pm", 200, True),
            ("member", 200, False),
            ("guest", 403, False),
            ("pm of another project", 403, False),
            ("workspace member", 403, False),
            ("pm who left the project", 403, False),
            ("pm who left the workspace", 403, False),
            ("gm who left the workspace", 403, False),
            ("admin of another workspace", 403, False),
        ],
    )
    def test_project_bookings(self, plan, who, read, write):
        user = person(plan.workspace, role={"gm": 20, "guest": 5}.get(who.split()[0], 15))
        if who == "gm in the project as a member":
            join(plan.a, user, 15)
        elif who in ("pm", "member", "guest"):
            join(plan.a, user, {"pm": 20, "member": 15, "guest": 5}[who])
        elif who == "pm of another project":
            join(plan.b, user, 20)
        elif who == "pm who left the project":
            join(plan.a, user, 20, is_active=False)
        elif who == "pm who left the workspace":
            join(plan.a, user, 20)
        elif who == "admin of another workspace":
            WorkspaceMember.objects.filter(member=user).delete()
            other = Workspace.objects.create(name="Other", slug="other", owner=user)
            WorkspaceMember.objects.create(workspace=other, member=user, role=20)
        if who.endswith("left the workspace"):
            WorkspaceMember.objects.filter(member=user).update(is_active=False)
        client = client_for(user)
        booking = book(plan.a)

        assert client.get(bookings_url(plan.a)).status_code == read
        availability(client, plan.a, expected=read)
        assert post(client, plan.a, title="Tester").status_code == (201 if write else 403)
        assert patch(client, booking, note="x").status_code == (200 if write else 403)
        assert client.delete(bookings_url(plan.a, booking.id)).status_code == (204 if write else 403)
        assert ResourceBooking.objects.count() == 1

    @pytest.mark.parametrize("path", ["overview/?from=2027-01-04&to=2027-01-10", "me/"])
    @pytest.mark.parametrize(
        "role, project_role, expected",
        [
            (20, None, (200, 200)),
            (15, 20, (200, 200)),
            (15, 15, (403, 200)),
            (15, None, (403, 200)),
            (5, None, (403, 403)),
            (0, None, (403, 403)),
        ],
    )
    def test_workspace_endpoints(self, plan, path, role, project_role, expected):
        user = person(plan.workspace, role=role)
        if project_role:
            join(plan.a, user, project_role)
        response = client_for(user).get(f"/api/workspaces/{plan.slug}/bookings/{path}")
        assert response.status_code == expected[path == "me/"]

    def test_signed_out(self, plan, api_client):
        for url in (bookings_url(plan.a), f"/api/workspaces/{plan.slug}/bookings/me/"):
            assert APIClient().get(url).status_code == 401


class TestIdsOfOthers:
    def test_a_booking_of_another_project(self, plan):
        theirs = book(plan.b, plan.wang)
        url = bookings_url(plan.a, theirs.id)
        assert plan.as_pm_a.patch(url, {"note": "x"}, format="json").status_code == 404
        assert plan.as_pm_a.delete(url).status_code == 404
        assert ResourceBooking.objects.get(pk=theirs.id).note == ""

    def test_a_project_under_another_workspace(self, plan):
        """An admin of another workspace, through its slug and through this one"""
        admin = UserFactory()
        other = Workspace.objects.create(name="Other", slug="other", owner=admin)
        WorkspaceMember.objects.create(workspace=other, member=admin, role=20)
        client = client_for(admin)
        booking = book(plan.a, plan.wang)
        for slug, expected in ((plan.slug, 403), ("other", 404)):
            url = f"/api/workspaces/{slug}/projects/{plan.a.id}/bookings/"
            assert client.get(url).status_code == expected
            assert client.get(f"{url}availability/?from=2027-01-04&to=2027-01-08").status_code == expected
            assert client.post(url, {**WEEK, "title": "x"}, format="json").status_code == expected
            assert client.patch(f"{url}{booking.id}/", {"note": "x"}, format="json").status_code == expected
            assert client.delete(f"{url}{booking.id}/").status_code == expected
        overview_url = f"/api/workspaces/other/bookings/overview/?from=2027-01-04&to=2027-01-08&project_id={plan.a.id}"
        assert client.get(overview_url).status_code == 404

    def test_the_body_cannot_name_a_project_a_workspace_or_an_id(self, plan):
        extra = {"id": str(uuid4()), "project_id": str(plan.b.id), "project": str(plan.b.id), "is_forced": True}
        created = post(plan.as_pm_a, plan.a, plan.wang, **extra)
        assert created.status_code == 201
        booking = ResourceBooking.objects.get()
        assert (booking.project_id, booking.is_forced) == (plan.a.id, False)
        assert str(booking.id) != extra["id"]
        assert patch(plan.as_pm_a, booking, **extra).status_code == 200
        booking.refresh_from_db()
        assert (booking.project_id, booking.is_forced) == (plan.a.id, False)

    def test_people_who_cannot_be_booked_all_look_the_same(self, plan):
        """Or a project admin could find out who has an account"""
        guest, left = person(plan.workspace), person(plan.workspace)
        join(plan.a, guest, 5), join(plan.a, left, is_active=False)
        left_workspace = person(plan.workspace)
        join(plan.a, left_workspace)
        WorkspaceMember.objects.filter(member=left_workspace).update(is_active=False)
        ids = [uuid4(), UserFactory().id, plan.pm_b.id, guest.id, left.id, left_workspace.id]
        position = book(plan.a)
        answers = set()
        for client in (plan.as_pm_a, plan.gm):
            for user_id in ids:
                created = post(client, plan.a, SimpleNamespace(id=user_id))
                filled = patch(client, position, member_id=str(user_id))
                assert (created.status_code, filled.status_code) == (400, 400)
                answers |= {created.content, filled.content}
        assert len(answers) == 1 and json.loads(answers.pop())["code"] == "NOT_PROJECT_MEMBER"

    def test_exclude_is_only_for_bookings_of_the_project(self, plan):
        theirs, own = book(plan.b, plan.wang, hours_per_day=4), book(plan.a, plan.wang, hours_per_day=4)
        wang = str(plan.wang.id)
        assert availability(plan.as_pm_a, plan.a, exclude=str(theirs.id))[wang]["free_hours_min"] == 0
        assert availability(plan.as_pm_a, plan.a, exclude=str(own.id))[wang]["free_hours_min"] == 4


class TestCreate:
    def test_person(self, plan):
        response = post(plan.as_pm_a, plan.a, plan.wang, title=" API ", note="Two endpoints", weekdays=[3, 1, 3])
        assert response.status_code == 201
        booking = ResourceBooking.objects.get()
        data = json.loads(response.content)
        assert data[0].pop("created_at") and data[0].pop("updated_at")
        assert data == [
            {
                "id": str(booking.id),
                "project_id": str(plan.a.id),
                "member_id": str(plan.wang.id),
                "title": "API",
                "start_date": "2027-01-04",
                "end_date": "2027-01-08",
                "weekdays": [1, 3],
                "hours_per_day": 8.0,
                "note": "Two endpoints",
                "is_forced": False,
                "is_overtime": False,
                "is_member_active": True,
                "created_by": str(plan.pm_a.id),
            }
        ]
        assert booking.workspace_id == plan.workspace.id

    def test_open_positions(self, plan):
        response = post(plan.as_pm_a, plan.a, title="Tester", count=3, hours_per_day=24)
        assert response.status_code == 201 and len(response.data) == 3
        assert ResourceBooking.objects.filter(member=None, title="Tester").count() == 3
        assert {row["is_member_active"] for row in response.data} == {None}
        assert response.data[0]["weekdays"] == [1, 2, 3, 4, 5]

    @pytest.mark.parametrize(
        "data",
        [
            {"start_date": None},
            {"start_date": "soon"},
            {"end_date": "2027-01-03"},
            {"end_date": "2029-01-04"},
            {"weekdays": []},
            {"weekdays": [0]},
            {"weekdays": [8]},
            {"weekdays": ["Monday"]},
            {"weekdays": 1},
            {"weekdays": [6, 7]},
            {"hours_per_day": 0},
            {"hours_per_day": -1},
            {"hours_per_day": 24.25},
            {"hours_per_day": 7.1},
            {"hours_per_day": None},
            {"hours_per_day": "NaN"},
            {"title": ""},
            {"title": "  "},
            {"title": "x" * 256},
            {"count": 0},
            {"count": 21},
            {"member_id": "somebody"},
        ],
    )
    def test_invalid(self, plan, data):
        response = plan.as_pm_a.post(bookings_url(plan.a), {**WEEK, "title": "Tester", **data}, format="json")
        assert response.status_code == 400
        assert response.data["code"] == "INVALID" and isinstance(response.data["error"], str)
        assert not ResourceBooking.objects.exists()

    def test_no_title_at_all_and_no_object(self, plan):
        assert post(plan.as_pm_a, plan.a).status_code == 400
        assert plan.as_pm_a.post(bookings_url(plan.a), [1], format="json").status_code == 400

    def test_several_only_for_open_positions(self, plan):
        assert post(plan.as_pm_a, plan.a, plan.wang, count=2).status_code == 400

    def test_the_longest(self, plan):
        assert post(plan.as_pm_a, plan.a, plan.wang, end_date="2029-01-03").status_code == 201
        conflict = post(plan.as_pm_b, plan.b, plan.wang, end_date="2029-01-03")
        assert (len(conflict.data["conflicts"]), conflict.data["conflict_count"]) == (31, 523)

    def test_archived_project(self, plan):
        booking = book(plan.a)
        Project.objects.filter(pk=plan.a.id).update(archived_at=timezone.now())
        for client in (plan.as_pm_a, plan.gm):
            assert post(client, plan.a, title="x").data["code"] == "PROJECT_ARCHIVED"
            assert patch(client, booking, note="x").data["code"] == "PROJECT_ARCHIVED"
        assert plan.as_pm_a.get(bookings_url(plan.a)).status_code == 200


class TestConflicts:
    def test_what_a_pm_is_told(self, plan):
        theirs = book(plan.b, plan.wang, title=SECRET_TITLE, note=SECRET_NOTE, weekdays=[1, 2, 3])
        response = post(plan.as_pm_a, plan.a, plan.wang)
        assert response.status_code == 409
        data = json.loads(response.content)
        assert isinstance(data.pop("error"), str)
        taken_by = [{"project_name": "Case B", "managers": ["Lin"], "is_this_project": False, "hours": 8.0}]
        assert data == {
            "code": "BOOKING_CONFLICT",
            "daily_limit": 8,
            "conflict_count": 3,
            "conflicts": [
                {
                    "date": day,
                    "taken_hours": 8.0,
                    "available_hours": 8.0,
                    "absent_hours": 0.0,
                    "free_hours": 0.0,
                    "requested_hours": 8.0,
                    "taken_by": taken_by,
                }
                for day in ("2027-01-04", "2027-01-05", "2027-01-06")
            ],
        }
        assert_nothing_of_b_but_its_name(response, plan, theirs)
        assert ResourceBooking.objects.count() == 1

        filled = patch(plan.as_pm_a, book(plan.a), member_id=str(plan.wang.id))
        assert filled.status_code == 409
        assert_nothing_of_b_but_its_name(filled, plan, theirs)

    def test_the_lead_is_the_manager(self, plan):
        huang = person(plan.workspace, "Huang")
        plan.b.project_lead = huang
        plan.b.save()
        book(plan.b, plan.wang)

        def managers():
            conflict = post(plan.as_pm_a, plan.a, plan.wang).data["conflicts"][0]
            return conflict["taken_by"][0]["managers"]

        # Named, but does not lead
        assert managers() == ["Lin"]
        join(plan.b, huang, 20)
        assert managers() == ["Huang"]

    def test_part_of_a_day(self, plan):
        assert post(plan.as_pm_b, plan.b, plan.wang, hours_per_day=4).status_code == 201
        assert post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=4.25).status_code == 409
        response = post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=5)
        assert response.status_code == 409
        day = response.data["conflicts"][0]
        assert (day["taken_hours"], day["free_hours"], day["requested_hours"]) == (4, 4, 5)
        assert post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=4).status_code == 201
        assert post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=0.25).status_code == 409

    def test_the_same_project_counts_too(self, plan):
        book(plan.a, plan.wang, hours_per_day=3)
        book(plan.a, plan.wang, hours_per_day=3)
        taken_by = post(plan.as_pm_a, plan.a, plan.wang).data["conflicts"][0]["taken_by"]
        assert taken_by == [{"project_name": "Case A", "managers": ["Chen"], "is_this_project": True, "hours": 6.0}]

    def test_more_than_a_day_has(self, plan):
        response = post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=8.25)
        assert response.status_code == 409
        assert response.data["conflicts"][0]["taken_by"] == []

    def test_other_weekdays_of_the_same_weeks(self, plan):
        fortnight = {"end_date": "2027-01-15"}
        assert post(plan.as_pm_b, plan.b, plan.wang, weekdays=[1, 2, 3], **fortnight).status_code == 201
        assert post(plan.as_pm_a, plan.a, plan.wang, weekdays=[4, 5], **fortnight).status_code == 201
        assert post(plan.as_pm_a, plan.a, plan.wang, weekdays=[3], **fortnight).status_code == 409

    def test_the_first_and_the_last_day_count(self, plan):
        book(plan.b, plan.wang)
        friday = {"start_date": "2027-01-08", "end_date": "2027-01-11"}
        response = post(plan.as_pm_a, plan.a, plan.wang, **friday)
        assert [day["date"] for day in response.data["conflicts"]] == ["2027-01-08"]
        monday = {"start_date": "2027-01-09", "end_date": "2027-01-11"}
        assert post(plan.as_pm_a, plan.a, plan.wang, **monday).status_code == 201

    def test_open_positions_never_conflict(self, plan):
        book(plan.a, hours_per_day=8), book(plan.b, hours_per_day=8)
        book(plan.b, plan.wang)
        assert post(plan.as_pm_a, plan.a, title="Tester").status_code == 201
        assert post(plan.as_pm_a, plan.a, plan.pm_a).status_code == 201

    @pytest.mark.parametrize(
        "why",
        ["project archived", "project deleted", "left the project", "booking deleted", "another workspace"],
    )
    def test_what_takes_no_time(self, plan, why):
        booking = book(plan.b, plan.wang)
        assert post(plan.as_pm_a, plan.a, plan.wang).status_code == 409
        if why == "project archived":
            Project.objects.filter(pk=plan.b.id).update(archived_at=timezone.now())
        elif why == "project deleted":
            Project.objects.filter(pk=plan.b.id).update(deleted_at=timezone.now())
        elif why == "left the project":
            ProjectMember.objects.filter(project=plan.b, member=plan.wang).update(is_active=False)
        elif why == "booking deleted":
            assert plan.as_pm_b.delete(bookings_url(plan.b, booking.id)).status_code == 204
        else:
            other = Workspace.objects.create(name="Other", slug="other", owner=plan.pm_b)
            WorkspaceMember.objects.create(workspace=other, member=plan.wang, role=15)
            Project.objects.filter(pk=plan.b.id).update(workspace=other)
            ResourceBooking.objects.filter(pk=booking.id).update(workspace=other)
        assert availability(plan.as_pm_a, plan.a)[str(plan.wang.id)]["taken"] == []
        assert [row for row in overview(plan)["members"] if row["bookings"]] == []
        assert post(plan.as_pm_a, plan.a, plan.wang).status_code == 201

    def test_force(self, plan):
        book(plan.b, plan.wang, title=SECRET_TITLE)
        refused = post(plan.as_pm_a, plan.a, plan.wang, force=True)
        assert (refused.status_code, refused.data["code"]) == (403, "FORCE_NOT_ALLOWED")
        assert ResourceBooking.objects.count() == 1
        assert post(plan.gm, plan.a, plan.wang).status_code == 409
        forced = post(plan.gm, plan.a, plan.wang, force=True)
        assert forced.status_code == 201 and forced.data[0]["is_forced"] is True

    def test_force_without_a_conflict_is_a_normal_booking(self, plan):
        for client, member in ((plan.as_pm_a, plan.wang), (plan.gm, plan.pm_a)):
            response = post(client, plan.a, member, force=True)
            assert response.status_code == 201 and response.data[0]["is_forced"] is False


class TestEdit:
    def test_fill_and_reopen(self, plan):
        position = book(plan.a, title="Backend engineer")
        filled = patch(plan.as_pm_a, position, member_id=str(plan.wang.id))
        assert filled.status_code == 200
        assert (filled.data["member_id"], filled.data["is_member_active"]) == (str(plan.wang.id), True)
        assert post(plan.as_pm_b, plan.b, plan.wang).status_code == 409

        assert patch(plan.as_pm_a, position, member_id=None, title="").status_code == 400
        opened = patch(plan.as_pm_a, position, member_id=None)
        assert opened.data["member_id"] is None and opened.data["title"] == "Backend engineer"
        assert post(plan.as_pm_b, plan.b, plan.wang).status_code == 201

    def test_reopening_needs_a_title(self, plan):
        booking = book(plan.a, plan.wang)
        assert patch(plan.as_pm_a, booking, member_id=None).status_code == 400
        assert patch(plan.as_pm_a, booking, member_id=None, title="Tester").status_code == 200

    def test_does_not_conflict_with_itself(self, plan):
        booking = book(plan.a, plan.wang)
        response = patch(plan.as_pm_a, booking, end_date="2027-01-15", hours_per_day=7.5)
        assert response.status_code == 200
        assert (response.data["end_date"], response.data["hours_per_day"]) == ("2027-01-15", 7.5)

    @pytest.mark.parametrize(
        "change",
        [{"weekdays": [1, 2, 3]}, {"hours_per_day": 4.25}, {"start_date": "2027-01-06"}, {"end_date": "2027-01-11"}],
    )
    def test_every_change_of_time_is_checked(self, plan, change):
        book(plan.b, plan.wang, start_date=date(2027, 1, 6), end_date=date(2027, 1, 11), hours_per_day=4)
        initial = {"weekdays": [1, 2], "hours_per_day": 8}
        if "hours_per_day" in change:
            initial = {"hours_per_day": 4}
        if "start_date" in change or "end_date" in change:
            initial = {"weekdays": [1, 2, 3, 4, 5], "end_date": date(2027, 1, 5)}
            change = {"end_date": "2027-01-06", **change}
        booking = book(plan.a, plan.wang, **initial)
        assert patch(plan.as_pm_a, booking, **change).status_code == 409
        unchanged = ResourceBooking.objects.get(pk=booking.id)
        assert (unchanged.end_date, float(unchanged.hours_per_day)) == (booking.end_date, booking.hours_per_day)

    def test_validity_is_checked_with_the_stored_values(self, plan):
        booking = book(plan.a, plan.wang)
        for data in ({"end_date": "2027-01-01"}, {"weekdays": [7]}, {"end_date": "2030-01-01"}, {"hours_per_day": 0}):
            assert patch(plan.as_pm_a, booking, **data).status_code == 400

    def test_a_forced_booking(self, plan):
        book(plan.b, plan.wang)
        booking = book(plan.a, plan.wang, is_forced=True)
        # The dialog sends all fields again
        same = {**WEEK, "weekdays": [1, 2, 3, 4, 5], "member_id": str(plan.wang.id), "note": "x"}
        response = patch(plan.as_pm_a, booking, **same)
        assert response.status_code == 200 and response.data["is_forced"] is True
        assert patch(plan.as_pm_a, booking, hours_per_day=4).status_code == 409
        assert patch(plan.as_pm_a, booking, hours_per_day=4, force=True).status_code == 403
        assert patch(plan.gm, booking, hours_per_day=4, force=True).data["is_forced"] is True
        moved = patch(plan.as_pm_a, booking, start_date="2027-01-11", end_date="2027-01-15")
        assert moved.data["is_forced"] is False

    def test_the_person_left(self, plan):
        booking = book(plan.a, plan.wang)
        ProjectMember.objects.filter(project=plan.a, member=plan.wang).update(is_active=False)
        assert plan.as_pm_a.get(bookings_url(plan.a)).data[0]["is_member_active"] is False
        assert patch(plan.as_pm_a, booking, note="x").data["is_member_active"] is False
        assert patch(plan.as_pm_a, booking, hours_per_day=4).data["code"] == "NOT_PROJECT_MEMBER"
        assert patch(plan.as_pm_a, booking, member_id=str(plan.pm_a.id)).data["is_member_active"] is True


class TestList:
    def test_range(self, plan):
        january, february = book(plan.a), book(plan.a, start_date=date(2027, 1, 8), end_date=date(2027, 2, 5))
        book(plan.b)

        def ids(**params):
            return [str(row["id"]) for row in plan.as_pm_a.get(bookings_url(plan.a), params).data]

        assert ids() == [str(january.id), str(february.id)]
        assert ids(**{"from": "2027-01-08"}) == [str(january.id), str(february.id)]
        assert ids(**{"from": "2027-01-09"}) == [str(february.id)]
        assert ids(to="2027-01-07") == [str(january.id)]
        assert plan.as_pm_a.get(bookings_url(plan.a), {"from": "x"}).status_code == 400
        assert plan.as_pm_a.get(bookings_url(plan.a), {"from": "2027-02-01", "to": "2027-01-01"}).status_code == 400


class TestAvailability:
    def test_what_a_pm_is_told(self, plan):
        guest = person(plan.workspace)
        join(plan.a, guest, 5)
        theirs = book(plan.b, plan.wang, title=SECRET_TITLE, note=SECRET_NOTE, weekdays=[3], hours_per_day=6)
        url = f"{bookings_url(plan.a)}availability/"
        response = plan.as_pm_a.get(url, {"from": "2027-01-04", "to": "2027-01-15", "hours_per_day": 4})
        assert_nothing_of_b_but_its_name(response, plan, theirs)
        case_b = {"project_name": "Case B", "managers": ["Lin"], "is_this_project": False}
        assert json.loads(response.content) == [
            {
                "member_id": str(plan.pm_a.id),
                "is_system_engineer": False,
                "is_available": True,
                "daily_limit": 8.0,
                "free_hours_min": 8.0,
                "conflict_count": 0,
                "conflicts": [],
                "taken": [],
                "absent": [],
            },
            {
                "member_id": str(plan.wang.id),
                "is_system_engineer": False,
                "is_available": False,
                "daily_limit": 8.0,
                "free_hours_min": 2.0,
                "conflict_count": 1,
                "conflicts": [
                    {
                        "date": "2027-01-06",
                        "taken_hours": 6.0,
                        "available_hours": 8.0,
                        "absent_hours": 0.0,
                        "free_hours": 2.0,
                        "requested_hours": 4.0,
                        "taken_by": [{**case_b, "hours": 6.0}],
                    }
                ],
                "taken": [
                    {
                        **case_b,
                        "start_date": "2027-01-04",
                        "end_date": "2027-01-08",
                        "weekdays": [3],
                        "hours_per_day": 6.0,
                        "is_overtime": False,
                    }
                ],
                "absent": [],
            },
        ]

    def test_only_the_asked_weekdays(self, plan):
        book(plan.b, plan.wang, weekdays=[1, 2, 3])
        wang = availability(plan.as_pm_a, plan.a, weekdays="4,5")[str(plan.wang.id)]
        assert wang["is_available"] and wang["taken"] == []

    def test_part_of_the_day_is_free(self, plan):
        book(plan.b, plan.wang, hours_per_day=4)
        for hours, expected in ((4, True), (5, False)):
            wang = availability(plan.as_pm_a, plan.a, hours_per_day=hours)[str(plan.wang.id)]
            assert (wang["is_available"], wang["free_hours_min"]) == (expected, 4)

    def test_overbooked_is_not_less_than_nothing(self, plan):
        book(plan.a, plan.wang), book(plan.b, plan.wang)
        assert availability(plan.as_pm_a, plan.a)[str(plan.wang.id)]["free_hours_min"] == 0

    @pytest.mark.parametrize(
        "params", [{"from": ""}, {"to": ""}, {"weekdays": "x"}, {"hours_per_day": "x"}, {"exclude": "x"}]
    )
    def test_invalid(self, plan, params):
        assert availability(plan.as_pm_a, plan.a, expected=400, **params).data["code"] == "INVALID"


class TestOverview:
    def test_all(self, plan, create_user):
        in_a = book(plan.a, plan.wang, weekdays=[1, 2], hours_per_day=2.5, start_date=date(2026, 12, 1))
        in_b = book(plan.b, plan.wang, weekdays=[2], hours_per_day=6)
        position = book(plan.b)
        guest = person(plan.workspace, role=5)
        data = overview(plan)
        assert data["daily_limit"] == 8
        assert data["calendar"] == {"daily_hours": 8.0, "weekdays": [1, 2, 3, 4, 5], "days": []}
        assert [(project["name"], project["identifier"]) for project in data["projects"]] == [
            ("Case A", "AAA"),
            ("Case B", "BBB"),
        ]
        assert set(data["projects"][0]) == {"id", "name", "identifier", "logo_props", "is_other"}
        assert data["scope"] == "all"
        members = {row["member_id"]: row for row in data["members"]}
        # Everybody, also those without a booking
        assert set(members) == {str(user.id) for user in (create_user, plan.pm_a, plan.pm_b, plan.wang)}
        assert str(guest.id) not in members
        wang = members[str(plan.wang.id)]
        assert [booking["id"] for booking in wang.pop("bookings")] == [str(in_a.id), str(in_b.id)]
        a, b = str(plan.a.id), str(plan.b.id)
        assert wang == {
            "member_id": str(plan.wang.id),
            "daily_hours": 8.0,
            "work_items": [],
            "days": {
                "2027-01-04": {"hours": 2.5, "by_project": {a: 2.5}, "overtime_by_project": {}},
                "2027-01-05": {"hours": 8.5, "by_project": {a: 2.5, b: 6.0}, "overtime_by_project": {}},
            },
            "time": {},
            "total_hours": 11.0,
            "overtime_hours": 0.0,
            "capacity_hours": 40,
        }
        assert members[str(plan.pm_a.id)] == {
            "member_id": str(plan.pm_a.id),
            "daily_hours": 8.0,
            "bookings": [],
            "work_items": [],
            "days": {},
            "time": {},
            "total_hours": 0.0,
            "overtime_hours": 0.0,
            "capacity_hours": 40,
        }
        assert [row["id"] for row in data["open_positions"]] == [str(position.id)]
        assert data["open_work_items"] == []

    def test_one_project(self, plan):
        book(plan.a, plan.wang, hours_per_day=2), book(plan.b, plan.wang, hours_per_day=3)
        book(plan.b, plan.pm_b), book(plan.b), book(plan.a)
        data = overview(plan, project_id=str(plan.a.id))
        assert [row["member_id"] for row in data["members"]] == [str(plan.wang.id)]
        assert data["members"][0]["days"]["2027-01-04"]["hours"] == 5
        assert {row["project_id"] for row in data["open_positions"]} == {str(plan.a.id)}

    @pytest.mark.parametrize("query", ["", "from=2027-01-01", "from=2027-01-01&to=2027-04-04", "from=x&to=2027-01-01"])
    def test_invalid(self, plan, query):
        assert plan.gm.get(f"/api/workspaces/{plan.slug}/bookings/overview/?{query}").status_code == 400

    def test_longest_range(self, plan):
        assert overview(plan, **{"from": "2027-01-01", "to": "2027-04-03"})


class TestMine:
    def test_only_mine_where_i_still_am(self, plan):
        url = f"/api/workspaces/{plan.slug}/bookings/me/"
        book(plan.a, plan.wang, title="API", note="Not for them"), book(plan.b, plan.wang, start_date=date(2027, 1, 5))
        book(plan.a, plan.pm_a), book(plan.a)
        client = client_for(plan.wang)
        assert [row["project_name"] for row in client.get(url).data] == ["Case A", "Case B"]
        ProjectMember.objects.filter(project=plan.b, member=plan.wang).update(is_active=False)
        assert json.loads(client.get(url).content) == [
            {
                "work_item_id": None,
                "project_id": str(plan.a.id),
                "project_name": "Case A",
                "title": "API",
                "start_date": "2027-01-04",
                "end_date": "2027-01-08",
                "weekdays": [1, 2, 3, 4, 5],
                "hours_per_day": 8.0,
                "is_overtime": False,
            }
        ]
        assert client.get(url, {"from": "2027-01-09"}).data == []


def special(plan, day, kind="off", name=""):
    return CalendarDay.objects.create(workspace=plan.workspace, date=day, kind=kind, name=name)


def away(plan, start=date(2027, 1, 4), end=None, start_time=None, end_time=None, member=None):
    return Absence.objects.create(
        workspace=plan.workspace,
        member=member or plan.wang,
        start_date=start,
        end_date=end or start,
        start_time=start_time,
        end_time=end_time,
    )


SATURDAY = {"start_date": "2027-01-09", "end_date": "2027-01-09", "weekdays": [6]}


class TestWorkingDays:
    def test_a_booking_over_a_holiday(self, plan):
        """The holiday is no part of it, so another project has no conflict there either"""
        special(plan, date(2027, 1, 5), name="Holiday")
        assert post(plan.as_pm_b, plan.b, plan.wang).status_code == 201
        conflict = post(plan.as_pm_a, plan.a, plan.wang)
        assert conflict.data["conflict_count"] == 4
        assert "2027-01-05" not in {day["date"] for day in conflict.data["conflicts"]}
        assert "2027-01-05" not in row_of(plan, plan.wang)["days"]
        assert row_of(plan, plan.wang)["total_hours"] == row_of(plan, plan.wang)["capacity_hours"] == 32

    @pytest.mark.parametrize("is_open", [False, True])
    def test_no_working_day(self, plan, is_open):
        special(plan, date(2027, 1, 8), name="Founding day")
        days = {"start_date": "2027-01-08", "end_date": "2027-01-10", "weekdays": [5, 6, 7]}
        who = (None,) if is_open else (plan.wang,)
        refused = post(plan.as_pm_a, plan.a, *who, title="Tester", **days)
        assert refused.status_code == 409
        assert isinstance(refused.data.pop("error"), str)
        assert refused.data == {
            "code": "NO_WORKING_DAY",
            "days_off": [
                {"date": "2027-01-08", "name": "Founding day"},
                {"date": "2027-01-09", "name": ""},
                {"date": "2027-01-10", "name": ""},
            ],
        }
        # The answer to the question
        created = post(plan.as_pm_a, plan.a, *who, title="Tester", is_overtime=True, **days)
        assert created.status_code == 201 and created.data[0]["is_overtime"] is True
        booking = ResourceBooking.objects.get()
        assert patch(plan.as_pm_a, booking, is_overtime=False).data["code"] == "NO_WORKING_DAY"
        assert patch(plan.as_pm_a, booking, note="x").status_code == 200

    def test_no_more_than_31_days_off(self, plan):
        days = {"weekdays": [6, 7], "end_date": "2027-12-31"}
        assert len(post(plan.as_pm_a, plan.a, plan.wang, **days).data["days_off"]) == 31

    def test_a_worked_saturday(self, plan):
        special(plan, date(2027, 1, 9), kind="working", name="Moved")
        assert post(plan.as_pm_b, plan.b, plan.wang, **SATURDAY).status_code == 201
        assert post(plan.as_pm_a, plan.a, plan.wang, **SATURDAY).data["code"] == "BOOKING_CONFLICT"
        row = row_of(plan, plan.wang)
        assert row["days"]["2027-01-09"]["hours"] == 8 and row["capacity_hours"] == 48
        data = overview(plan)["calendar"]
        assert data["days"] == [{"date": "2027-01-09", "kind": "working", "name": "Moved"}]

    def test_other_daily_hours(self, plan):
        WorkCalendar.objects.create(workspace=plan.workspace, day_end=time(16))
        refused = post(plan.as_pm_a, plan.a, plan.wang)
        assert (refused.data["code"], refused.data["daily_limit"]) == ("BOOKING_CONFLICT", 6)
        assert refused.data["conflicts"][0]["available_hours"] == 6
        assert post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=6).status_code == 201
        # Without hours, a whole day is asked for
        rows = availability(plan.as_pm_a, plan.a)
        assert rows[str(plan.pm_a.id)]["is_available"] and not rows[str(plan.wang.id)]["is_available"]
        data = overview(plan)
        assert (data["daily_limit"], data["calendar"]["daily_hours"]) == (6, 6)
        assert row_of(plan, plan.wang)["capacity_hours"] == 30

    def test_availability_on_days_off(self, plan):
        rows = availability(plan.as_pm_a, plan.a, **{"from": "2027-01-09", "to": "2027-01-10", "weekdays": "6,7"})
        assert rows[str(plan.wang.id)]["conflicts"] == [] and rows[str(plan.wang.id)]["free_hours_min"] == 0


class TestOvertime:
    def test_on_a_weekend(self, plan):
        assert post(plan.as_pm_a, plan.a, plan.wang, is_overtime=True, hours_per_day=4, **SATURDAY).status_code == 201
        row = row_of(plan, plan.wang)
        assert row["days"] == {
            "2027-01-09": {"hours": 0.0, "by_project": {}, "overtime_by_project": {str(plan.a.id): 4.0}}
        }
        assert row["time"] == {"2027-01-09": {"available_hours": 0.0, "absent_hours": 0.0, "overtime_hours": 4.0}}
        assert (row["total_hours"], row["overtime_hours"], row["capacity_hours"]) == (0, 4, 40)

    def test_on_a_working_day_it_takes_no_ordinary_hours(self, plan):
        monday = {"weekdays": [1]}
        assert post(plan.as_pm_b, plan.b, plan.wang, is_overtime=True, hours_per_day=3, **monday).status_code == 201
        found = availability(plan.as_pm_a, plan.a)[str(plan.wang.id)]
        assert found["is_available"] and found["free_hours_min"] == 8
        assert [(row["project_name"], row["is_overtime"]) for row in found["taken"]] == [("Case B", True)]
        assert post(plan.as_pm_a, plan.a, plan.wang).status_code == 201
        row = row_of(plan, plan.wang)
        assert row["days"]["2027-01-04"] == {
            "hours": 8.0,
            "by_project": {str(plan.a.id): 8.0},
            "overtime_by_project": {str(plan.b.id): 3.0},
        }
        assert row["time"] == {"2027-01-04": {"available_hours": 8.0, "absent_hours": 0.0, "overtime_hours": 3.0}}
        # Also found by the project of the overtime
        one = overview(plan, project_id=str(plan.b.id))["members"]
        assert [member["member_id"] for member in one] == [str(plan.wang.id)]
        # Overtime on top of a full day needs no confirmation, by any lead
        assert post(plan.as_pm_a, plan.a, plan.wang, is_overtime=True, hours_per_day=2).status_code == 201

    def test_at_most_24_hours_a_day(self, plan):
        assert post(plan.as_pm_b, plan.b, plan.wang).status_code == 201
        overtime = {"is_overtime": True, "end_date": "2027-01-10", "weekdays": [1, 2, 3, 4, 5, 6, 7]}
        refused = post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=16.25, **overtime)
        assert (refused.status_code, refused.data["code"]) == (400, "TOO_MANY_HOURS")
        assert post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=16, **overtime).status_code == 201
        # It is the same day for ordinary hours, also for who may book over the limit
        forced = post(plan.gm, plan.a, plan.wang, hours_per_day=1, force=True)
        assert (forced.status_code, forced.data["code"]) == (400, "TOO_MANY_HOURS")
        booking = ResourceBooking.objects.get(is_overtime=True)
        assert patch(plan.as_pm_a, booking, hours_per_day=15).status_code == 200
        assert patch(plan.as_pm_a, booking, hours_per_day=17).data["code"] == "TOO_MANY_HOURS"

    def test_from_ordinary_to_overtime_and_back(self, plan):
        book(plan.b, plan.wang)
        booking = book(plan.a, plan.wang, is_forced=True)
        changed = patch(plan.as_pm_a, booking, is_overtime=True)
        assert (changed.data["is_overtime"], changed.data["is_forced"]) == (True, False)
        assert patch(plan.as_pm_a, booking, is_overtime=False).data["code"] == "BOOKING_CONFLICT"

    def test_in_the_other_lists(self, plan):
        book(plan.a, plan.wang, is_overtime=True)
        mine = client_for(plan.wang).get(f"/api/workspaces/{plan.slug}/bookings/me/").data
        assert mine[0]["is_overtime"] and plan.as_pm_a.get(bookings_url(plan.a)).data[0]["is_overtime"]


class TestAbsences:
    def test_only_too_much_because_somebody_is_away(self, plan):
        away(plan, date(2027, 1, 5), None, time(9), time(12))
        book(plan.b, plan.wang, hours_per_day=2)
        refused = post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=6)
        data = json.loads(refused.content)
        assert refused.status_code == 409 and isinstance(data.pop("error"), str)
        assert data == {
            "code": "BOOKING_ABSENCE",
            "daily_limit": 8,
            "conflict_count": 1,
            "conflicts": [
                {
                    "date": "2027-01-05",
                    "taken_hours": 2.0,
                    "available_hours": 5.0,
                    "absent_hours": 3.0,
                    "free_hours": 3.0,
                    "requested_hours": 6.0,
                    "taken_by": [
                        {"project_name": "Case B", "managers": ["Lin"], "is_this_project": False, "hours": 2.0}
                    ],
                }
            ],
        }
        # force is for the limit
        assert post(plan.gm, plan.a, plan.wang, hours_per_day=6, force=True).data["code"] == "BOOKING_ABSENCE"
        confirmed = post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=6, accept_absence=True)
        assert confirmed.status_code == 201 and confirmed.data[0]["is_forced"] is False

    def test_the_limit_comes_first(self, plan):
        away(plan, date(2027, 1, 4))
        book(plan.b, plan.wang, weekdays=[2])
        refused = post(plan.as_pm_a, plan.a, plan.wang, accept_absence=True)
        assert (refused.data["code"], refused.data["conflict_count"]) == ("BOOKING_CONFLICT", 2)
        assert post(plan.as_pm_a, plan.a, plan.wang, accept_absence=True, force=True).status_code == 403
        assert post(plan.gm, plan.a, plan.wang, force=True).data[0]["is_forced"] is True

    def test_what_still_fits(self, plan):
        away(plan, date(2027, 1, 4), date(2027, 1, 8), time(13), time(18))
        assert post(plan.as_pm_a, plan.a, plan.wang, hours_per_day=3).status_code == 201
        found = availability(plan.as_pm_a, plan.a, hours_per_day=1)[str(plan.wang.id)]
        assert (found["is_available"], found["free_hours_min"]) == (False, 0)

    def test_overtime_does_not_ask(self, plan):
        away(plan)
        assert post(plan.as_pm_a, plan.a, plan.wang, is_overtime=True).status_code == 201

    def test_editing_asks_only_if_the_time_changes(self, plan):
        booking = book(plan.a, plan.wang)
        away(plan)
        assert patch(plan.as_pm_a, booking, title="x", hours_per_day=8).status_code == 200
        assert patch(plan.as_pm_a, booking, hours_per_day=7).data["code"] == "BOOKING_ABSENCE"
        assert patch(plan.as_pm_a, booking, hours_per_day=7, accept_absence=True).status_code == 200

    def test_overview(self, plan):
        special(plan, date(2027, 1, 6))
        # Over lunch, twice, and on a day off
        away(plan, date(2027, 1, 5), date(2027, 1, 6), time(11), time(14))
        away(plan, date(2027, 1, 5), None, time(13), time(15))
        away(plan, date(2027, 1, 9))
        row = row_of(plan, plan.wang)
        assert row["time"] == {"2027-01-05": {"available_hours": 5.0, "absent_hours": 3.0, "overtime_hours": 0.0}}
        assert row["capacity_hours"] == 29 and row["days"] == {}


class TestRestore:
    def restore(self, client, booking, **data):
        return client.post(f"{bookings_url(booking.project, booking.id)}restore/", data, format="json")

    def deleted(self, plan, booking, ago=timedelta(minutes=1)):
        ResourceBooking.objects.filter(pk=booking.id).update(deleted_at=timezone.now() - ago)
        return booking

    def test_takes_back_a_deletion(self, plan):
        booking = book(plan.a, plan.wang, title="API", note="x")
        assert self.restore(plan.as_pm_a, booking).status_code == 404
        before = plan.as_pm_a.get(bookings_url(plan.a)).data[0]
        assert plan.as_pm_a.delete(bookings_url(plan.a, booking.id)).status_code == 204
        restored = self.restore(plan.as_pm_a, booking)
        assert restored.status_code == 200
        assert {**restored.data, "updated_at": None} == {**before, "updated_at": None}
        assert ResourceBooking.objects.get().id == booking.id
        assert self.restore(plan.as_pm_a, booking).status_code == 404

    def test_a_late_task_does_not_delete_it_again(self, plan, monkeypatch):
        from beehive.bgtasks.deletion_task import soft_delete_related_objects

        started = []
        monkeypatch.setattr(soft_delete_related_objects, "delay", lambda *args, **kwargs: started.append(args))
        booking = book(plan.a, plan.wang)
        assert plan.as_pm_a.delete(bookings_url(plan.a, booking.id)).status_code == 204
        assert started == []

    def test_open_position(self, plan):
        assert self.restore(plan.as_pm_a, self.deleted(plan, book(plan.a))).status_code == 200

    def test_only_for_an_hour(self, plan):
        old = self.deleted(plan, book(plan.a), timedelta(minutes=61))
        assert self.restore(plan.as_pm_a, old).status_code == 404
        assert self.restore(plan.as_pm_a, self.deleted(plan, book(plan.a), timedelta(minutes=59))).status_code == 200

    def test_who(self, plan):
        booking = self.deleted(plan, book(plan.a, plan.wang))
        for user in (plan.wang, plan.pm_b, person(plan.workspace, role=5)):
            assert self.restore(client_for(user), booking).status_code == 403
        theirs = f"{bookings_url(plan.b, booking.id)}restore/"
        assert plan.as_pm_b.post(theirs, {}, format="json").status_code == 404
        assert self.restore(plan.gm, booking).status_code == 200

    def test_the_same_checks_as_a_new_one(self, plan):
        booking = self.deleted(plan, book(plan.a, plan.wang))
        theirs = book(plan.b, plan.wang)
        assert self.restore(plan.as_pm_a, booking).data["code"] == "BOOKING_CONFLICT"
        assert self.restore(plan.as_pm_a, booking, force=True).status_code == 403
        theirs.delete()
        away(plan)
        assert self.restore(plan.as_pm_a, booking).data["code"] == "BOOKING_ABSENCE"
        assert not ResourceBooking.objects.exists()
        assert self.restore(plan.as_pm_a, booking, accept_absence=True).status_code == 200

    def test_not_on_days_that_became_holidays(self, plan):
        booking = self.deleted(plan, book(plan.a, plan.wang, weekdays=[1]))
        special(plan, date(2027, 1, 4))
        assert self.restore(plan.as_pm_a, booking).data["code"] == "NO_WORKING_DAY"

    @pytest.mark.parametrize("model", [ProjectMember, WorkspaceMember])
    def test_not_of_a_person_who_left(self, plan, model):
        booking = self.deleted(plan, book(plan.a, plan.wang))
        model.objects.filter(member=plan.wang).update(is_active=False)
        refused = self.restore(plan.as_pm_a, booking)
        assert (refused.status_code, refused.data["code"]) == (400, "NOT_PROJECT_MEMBER")
        assert not ResourceBooking.objects.exists()

    def test_not_of_a_project_that_is_gone(self, plan):
        booking = self.deleted(plan, book(plan.a, plan.wang))
        Project.objects.filter(pk=plan.a.id).update(archived_at=timezone.now())
        assert self.restore(plan.gm, booking).data["code"] == "PROJECT_ARCHIVED"
        Project.objects.filter(pk=plan.a.id).update(deleted_at=timezone.now())
        assert self.restore(plan.gm, booking).status_code == 404
        assert not ResourceBooking.objects.exists()


def test_the_number_of_queries_does_not_grow_with_people(plan):
    urls = [
        (plan.as_pm_a, bookings_url(plan.a)),
        (plan.as_pm_a, f"{bookings_url(plan.a)}availability/?from=2027-01-04&to=2027-03-31"),
        (plan.gm, f"/api/workspaces/{plan.slug}/bookings/overview/?from=2027-01-04&to=2027-03-31"),
        (plan.gm, f"/api/workspaces/{plan.slug}/absences/?from=2027-01-04&to=2027-03-31"),
        (plan.as_pm_a, f"/api/workspaces/{plan.slug}/absences/?from=2027-01-04&to=2027-03-31"),
    ]

    def add_people(number):
        for i in range(number):
            user = person(plan.workspace)
            join(plan.a, user), join(plan.b, user)
            book(plan.a, user, weekdays=[1, 2]), book(plan.b, user, hours_per_day=6)
            book(plan.a, user, weekdays=[6], end_date=date(2027, 2, 28), is_overtime=True)
            Absence.objects.create(
                workspace=plan.workspace, member=user, start_date=date(2027, 1, 5), end_date=date(2027, 1, 6)
            )

    def queries():
        counts = []
        for client, url in urls:
            with CaptureQueriesContext(connection) as captured:
                assert client.get(url).status_code == 200
            counts.append(len(captured))
        return counts

    add_people(2)
    few = queries()
    add_people(10)
    assert queries() == few


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("fills_position", [False, True])
def test_two_bookings_of_one_person_at_the_same_moment(plan, monkeypatch, fills_position):
    """Both wait for each other between checking and saving. The lock keeps the
    second from checking before the first has saved, so the wait times out; if
    both could check first, both would find the person free."""
    both_checked = threading.Barrier(2)
    check = views.availability

    def check_then_wait(*args, **kwargs):
        found = check(*args, **kwargs)
        try:
            both_checked.wait(timeout=2)
        except threading.BrokenBarrierError:
            pass
        return found

    monkeypatch.setattr(views, "availability", check_then_wait)
    position = book(plan.a)
    statuses = []

    def run(request):
        try:
            statuses.append(request().status_code)
        finally:
            connections.close_all()

    first = (
        (lambda: patch(plan.as_pm_a, position, member_id=str(plan.wang.id)))
        if fills_position
        else (lambda: post(plan.as_pm_a, plan.a, plan.wang))
    )
    threads = [
        threading.Thread(target=run, args=(request,))
        for request in (first, lambda: post(plan.as_pm_b, plan.b, plan.wang))
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert len(statuses) == 2 and statuses.count(409) == 1
    assert ResourceBooking.objects.filter(member=plan.wang).count() == 1


@pytest.mark.django_db(transaction=True)
def test_a_booking_and_an_absence_at_the_same_moment(plan, monkeypatch):
    """Whoever comes second is told of the other: the booking asks, or the absence names the booking"""
    saving = threading.Event()
    check = views.availability

    def check_slowly(*args, **kwargs):
        found = check(*args, **kwargs)
        saving.set()
        # Time enough for the absence, if nothing held it back
        sleep(1)
        return found

    monkeypatch.setattr(views, "availability", check_slowly)
    answers = {}

    def run(name, request):
        try:
            answers[name] = request()
        finally:
            connections.close_all()

    def enter():
        saving.wait(timeout=10)
        body = {"start_date": "2027-01-04", "end_date": "2027-01-04"}
        return client_for(plan.wang).post(f"/api/workspaces/{plan.slug}/absences/", body, format="json")

    threads = [
        threading.Thread(target=run, args=("booking", lambda: post(plan.as_pm_a, plan.a, plan.wang))),
        threading.Thread(target=run, args=("absence", enter)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert answers["booking"].status_code == answers["absence"].status_code == 201
    assert [row["project_name"] for row in answers["absence"].data["collisions"]] == ["Case A"]


def test_deleting_a_project_deletes_its_bookings(plan):
    from beehive.bgtasks.deletion_task import soft_delete_related_objects

    booking = book(plan.a, plan.wang)
    plan.a.delete()
    soft_delete_related_objects("db", "project", plan.a.id)
    assert ResourceBooking.all_objects.get(pk=booking.id).deleted_at is not None
