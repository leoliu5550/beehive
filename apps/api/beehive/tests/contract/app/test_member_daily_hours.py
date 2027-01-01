# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Per-member daily working hours: admin-only updates, validation, and resource planning capacity."""

from datetime import date, time
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from beehive.db.models import Absence, Project, ProjectMember, ResourceBooking, WorkspaceMember
from beehive.tests.factories import UserFactory
from beehive.utils.resource_planning import absence_collisions, check_work_item

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def member_url(slug, membership_id=None):
    base = f"/api/workspaces/{slug}/members/"
    return f"{base}{membership_id}/" if membership_id else base


def bookings_url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/bookings/"


def overview_url(slug):
    return f"/api/workspaces/{slug}/bookings/overview/"


@pytest.fixture
def team(workspace, create_user):
    admin_membership = WorkspaceMember.objects.get(workspace=workspace, member=create_user)
    alice = UserFactory(display_name="Alice")
    bob = UserFactory(display_name="Bob")
    guest = UserFactory(display_name="Guest")
    alice_m = WorkspaceMember.objects.create(workspace=workspace, member=alice, role=15)
    bob_m = WorkspaceMember.objects.create(workspace=workspace, member=bob, role=15)
    guest_m = WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)

    project = Project.objects.create(name="Alpha", identifier="ALP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    ProjectMember.objects.create(project=project, member=alice, role=15)
    ProjectMember.objects.create(project=project, member=bob, role=15)

    return {
        "workspace": workspace,
        "slug": workspace.slug,
        "project": project,
        "admin": create_user,
        "admin_m": admin_membership,
        "alice": alice,
        "alice_m": alice_m,
        "bob": bob,
        "bob_m": bob_m,
        "guest": guest,
        "guest_m": guest_m,
    }


def test_only_platform_admin_can_update_daily_hours(team):
    slug = team["slug"]
    url = member_url(slug, team["alice_m"].id)

    # Regular member and guest are denied
    assert client_for(team["bob"]).patch(url, {"daily_hours": 10}, format="json").status_code == 403
    assert client_for(team["alice"]).patch(url, {"daily_hours": 10}, format="json").status_code == 403
    assert client_for(team["guest"]).patch(url, {"daily_hours": 10}, format="json").status_code == 403

    # Platform admin can set and reset daily_hours
    res = client_for(team["admin"]).patch(url, {"daily_hours": 10.5}, format="json")
    assert res.status_code == 200
    assert res.data["daily_hours"] == 10.5
    team["alice_m"].refresh_from_db()
    assert team["alice_m"].daily_hours == Decimal("10.50")

    # Platform admin can update their own daily_hours (but still not their own role)
    self_url = member_url(slug, team["admin_m"].id)
    assert client_for(team["admin"]).patch(self_url, {"daily_hours": 9}, format="json").status_code == 200
    assert client_for(team["admin"]).patch(self_url, {"role": 15}, format="json").status_code == 400

    # Platform admin can update daily_hours for a directory-managed member (but not their role)
    team["bob_m"].is_from_directory = True
    team["bob_m"].save(update_fields=["is_from_directory"])
    bob_url = member_url(slug, team["bob_m"].id)
    assert client_for(team["admin"]).patch(bob_url, {"daily_hours": 6}, format="json").status_code == 200
    assert client_for(team["admin"]).patch(bob_url, {"role": 20}, format="json").status_code == 409

    # Platform admin can reset back to workspace default with null
    reset = client_for(team["admin"]).patch(url, {"daily_hours": None}, format="json")
    assert reset.status_code == 200
    assert reset.data["daily_hours"] is None


@pytest.mark.parametrize("bad_value", [0, -2, 24.25, 25, 8.1])
def test_daily_hours_validation(team, bad_value):
    url = member_url(team["slug"], team["alice_m"].id)
    res = client_for(team["admin"]).patch(url, {"daily_hours": bad_value}, format="json")
    assert res.status_code == 400


def test_member_list_exposes_daily_hours_to_non_guests_only(team):
    team["alice_m"].daily_hours = Decimal("10.00")
    team["alice_m"].save(update_fields=["daily_hours"])

    admin_list = client_for(team["admin"]).get(member_url(team["slug"]))
    assert admin_list.status_code == 200
    alice_row = next(row for row in admin_list.data if str(row["id"]) == str(team["alice_m"].id))
    assert alice_row["daily_hours"] == 10.0

    guest_list = client_for(team["guest"]).get(member_url(team["slug"]))
    assert guest_list.status_code == 200
    guest_row = next(row for row in guest_list.data if str(row["id"]) == str(team["alice_m"].id))
    assert "daily_hours" not in guest_row


def test_booking_and_overview_use_per_member_daily_hours(team):
    slug = team["slug"]
    project = team["project"]
    team["alice_m"].daily_hours = Decimal("10.00")
    team["alice_m"].save(update_fields=["daily_hours"])

    # Alice can be booked for 10h/day without conflict (not forced)
    ok = client_for(team["admin"]).post(
        bookings_url(project),
        {
            "member_id": str(team["alice"].id),
            "start_date": "2027-01-04",
            "end_date": "2027-01-08",
            "hours_per_day": 10,
        },
        format="json",
    )
    assert ok.status_code == 201
    assert ok.data[0]["is_forced"] is False

    # Bob (default 8h/day) conflicts at 10h/day with daily_limit=8.0
    bob_conflict = client_for(team["admin"]).post(
        bookings_url(project),
        {
            "member_id": str(team["bob"].id),
            "start_date": "2027-01-04",
            "end_date": "2027-01-08",
            "hours_per_day": 10,
        },
        format="json",
    )
    assert bob_conflict.status_code == 409
    assert bob_conflict.data["daily_limit"] == 8.0

    # Alice conflicts at 11h/day with daily_limit=10.0
    alice_conflict = client_for(team["admin"]).post(
        bookings_url(project),
        {
            "member_id": str(team["alice"].id),
            "start_date": "2027-01-11",
            "end_date": "2027-01-11",
            "hours_per_day": 11,
        },
        format="json",
    )
    assert alice_conflict.status_code == 409
    assert alice_conflict.data["daily_limit"] == 10.0

    # Team overview reports 50h capacity for Alice and 40h for Bob across 5 working days
    overview = client_for(team["admin"]).get(
        overview_url(slug), {"from": "2027-01-04", "to": "2027-01-08"}
    )
    assert overview.status_code == 200
    by_id = {row["member_id"]: row for row in overview.data["members"]}
    assert by_id[str(team["alice"].id)]["daily_hours"] == 10.0
    assert by_id[str(team["alice"].id)]["capacity_hours"] == 50.0
    assert by_id[str(team["bob"].id)]["daily_hours"] == 8.0
    assert by_id[str(team["bob"].id)]["capacity_hours"] == 40.0


def test_absences_and_work_item_checks_respect_member_daily_hours(team):
    slug = team["slug"]
    project = team["project"]
    team["alice_m"].daily_hours = Decimal("10.00")
    team["alice_m"].save(update_fields=["daily_hours"])
    team["bob_m"].daily_hours = Decimal("4.00")
    team["bob_m"].save(update_fields=["daily_hours"])

    # Whole-day absence removes all 10 hours for Alice (0 available, not 2)
    Absence.objects.create(
        workspace=team["workspace"],
        member=team["alice"],
        start_date=date(2027, 1, 4),
        end_date=date(2027, 1, 4),
    )
    # 5-hour absence for part-time Bob (4h/day) caps absent hours at 4 (0 available, not negative)
    Absence.objects.create(
        workspace=team["workspace"],
        member=team["bob"],
        start_date=date(2027, 1, 4),
        end_date=date(2027, 1, 4),
        start_time=time(9, 0),
        end_time=time(15, 0),
    )

    overview = client_for(team["admin"]).get(
        overview_url(slug), {"from": "2027-01-04", "to": "2027-01-08"}
    )
    assert overview.status_code == 200
    by_id = {row["member_id"]: row for row in overview.data["members"]}
    assert by_id[str(team["alice"].id)]["time"]["2027-01-04"]["absent_hours"] == 10.0
    assert by_id[str(team["alice"].id)]["time"]["2027-01-04"]["available_hours"] == 0.0
    assert by_id[str(team["alice"].id)]["capacity_hours"] == 40.0
    assert by_id[str(team["bob"].id)]["time"]["2027-01-04"]["absent_hours"] == 4.0
    assert by_id[str(team["bob"].id)]["time"]["2027-01-04"]["available_hours"] == 0.0
    assert by_id[str(team["bob"].id)]["capacity_hours"] == 16.0

    # Work item with 50h over 5 working days (10h/day) fits Alice on 2027-01-11..15, conflicts for Bob
    checked = check_work_item(
        slug,
        project.id,
        {
            "estimated_hours": Decimal("100"),
            "start_date": date(2027, 1, 11),
            "target_date": date(2027, 1, 15),
            "is_overtime": False,
            "assignee_ids": [team["alice"].id, team["bob"].id],
            "hour_shares": {},
        },
    )
    people = {p["member_id"]: p for p in checked["people"]}
    assert people[str(team["alice"].id)]["is_available"] is True
    assert people[str(team["bob"].id)]["is_available"] is False

    # Absence collision check uses Alice's 10h/day limit: 6h booked + 3h absence = 9h <= 10h (no collision)
    ResourceBooking.objects.create(
        project=project,
        workspace=team["workspace"],
        member=team["alice"],
        start_date=date(2027, 1, 12),
        end_date=date(2027, 1, 12),
        hours_per_day=Decimal("6.00"),
    )
    morning_off = Absence.objects.create(
        workspace=team["workspace"],
        member=team["alice"],
        start_date=date(2027, 1, 12),
        end_date=date(2027, 1, 12),
        start_time=time(9, 0),
        end_time=time(12, 0),
    )
    assert absence_collisions(slug, morning_off) == []
