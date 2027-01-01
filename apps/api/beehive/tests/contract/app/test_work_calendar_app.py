# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The working time of the workspace, its holidays, and when people are away: who may see and change what.
The people are those of beehive.tests.company."""

import json
from datetime import date, time
from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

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
from beehive.tests.company import allowed

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

MEMBERS = {"ada", "dora", "finn", "sam", "sue", "lea", "max", "otto"}
MONDAY, FRIDAY = date(2027, 1, 4), date(2027, 1, 8)
WHOLE_WEEK = {"start_date": "2027-01-04", "end_date": "2027-01-08"}
DEFAULTS = {
    "weekdays": [1, 2, 3, 4, 5],
    "day_start": "09:00",
    "day_end": "18:00",
    "lunch_start": "12:00",
    "lunch_end": "13:00",
    "daily_hours": 8.0,
}


def new_day(company, day=MONDAY, kind="off", name="Holiday"):
    return CalendarDay.objects.create(workspace=company.workspace, date=day, kind=kind, name=name)


def away(company, name="max", start=MONDAY, end=FRIDAY, **times):
    return Absence.objects.create(
        workspace=company.workspace, member=getattr(company, name), start_date=start, end_date=end, **times
    )


def book(project, member, **fields):
    values = {"start_date": MONDAY, "end_date": FRIDAY, "hours_per_day": 8, **fields}
    return ResourceBooking.objects.create(project=project, member=member, **values)


def other_project(company, name="Case B", **fields):
    return Project.objects.create(name=name, identifier=name[-1] * 3, workspace=company.workspace, **fields)


def content(response, status=200):
    assert response.status_code == status, response.content
    return json.loads(response.content)


class TestCalendar:
    def test_who_reads_it(self, company):
        allowed(MEMBERS, lambda name: company.app(name).get(f"{company.root}/calendar/"))

    def test_who_changes_it(self, company):
        """Only the platform admin, not even who has all rights"""
        url = f"{company.root}/calendar/"
        file = {"content": b"date,name\n2027-01-01,New Year\n", "name": "days.csv"}
        requests = [
            lambda app: app.patch(url, {"day_end": "17:00"}, format="json"),
            lambda app: app.post(f"{url}days/", {"date": "2027-01-04", "kind": "off", "name": "x"}, format="json"),
            lambda app: app.post(f"{url}import/", {"file": SimpleUploadedFile(**file)}, format="multipart"),
            lambda app: app.delete(f"{url}days/{new_day(company, date(2027, 5, 1)).id}/"),
        ]
        for request in requests:

            def of(name):
                CalendarDay.objects.all().delete()
                return request(company.app(name))

            allowed({"ada"}, of)

    def test_defaults_and_changes(self, company):
        app, url = company.app("ada"), f"{company.root}/calendar/"
        assert content(app.get(url)) == {**DEFAULTS, "days": []}
        changed = {**DEFAULTS, "weekdays": [1, 6], "day_end": "17:30", "daily_hours": 7.5}
        assert content(app.patch(url, {"weekdays": [6, 1, 6], "day_end": "17:30"}, format="json")) == changed
        assert content(app.get(url)) == {**changed, "days": []}
        no_lunch = {**changed, "lunch_start": None, "lunch_end": None, "daily_hours": 8.5}
        assert content(app.patch(url, {"lunch_start": None, "lunch_end": None}, format="json")) == no_lunch
        assert WorkCalendar.objects.count() == 1

    @pytest.mark.parametrize(
        "data",
        [
            {"weekdays": []},
            {"weekdays": [0]},
            {"weekdays": None},
            {"day_start": "18:00"},
            {"day_start": "12:30"},
            {"day_end": "12:30"},
            {"day_end": "17:15"},
            {"day_end": "17:00:30"},
            {"day_end": None},
            {"day_end": "24:00"},
            {"lunch_start": None},
            {"lunch_start": "13:00"},
            {"lunch_start": "09:00", "lunch_end": "18:00"},
        ],
    )
    def test_invalid(self, company, data):
        response = company.app("ada").patch(f"{company.root}/calendar/", data, format="json")
        assert content(response, 400)["code"] == "INVALID"
        assert not WorkCalendar.objects.exists()

    def test_days(self, company):
        app, url = company.app("ada"), f"{company.root}/calendar/"
        body = {"date": "2027-01-09", "kind": "working", "name": " Moved "}
        first = content(app.post(f"{url}days/", body, format="json"), 201)
        assert first == {"id": first["id"], "date": "2027-01-09", "kind": "working", "name": "Moved"}
        # An existing date is replaced
        second = content(app.post(f"{url}days/", {"date": "2027-01-09", "kind": "off"}, format="json"), 201)
        assert second == {"id": first["id"], "date": "2027-01-09", "kind": "off", "name": ""}
        new_day(company, date(2027, 2, 1))
        assert content(app.get(url, {"from": "2027-01-01", "to": "2027-01-31"}))["days"] == [second]
        assert len(content(app.get(url))["days"]) == 2
        assert app.get(url, {"from": "x"}).status_code == 400

        assert app.delete(f"{url}days/{first['id']}/").status_code == 204
        assert app.delete(f"{url}days/{first['id']}/").status_code == 404
        # The date can be set again
        assert app.post(f"{url}days/", body, format="json").status_code == 201

    @pytest.mark.parametrize(
        "change", [{"date": "x"}, {"date": "0001-01-01"}, {"kind": "half"}, {"name": "x" * 256}, {"name": "a\0"}]
    )
    def test_invalid_days(self, company, change):
        body = {"date": "2027-01-09", "kind": "off", "name": "x", **change}
        response = company.app("ada").post(f"{company.root}/calendar/days/", body, format="json")
        assert content(response, 400)["code"] == "INVALID"

    def test_of_another_workspace(self, company):
        other = Workspace.objects.create(name="Other", slug="other", owner=company.otto)
        theirs = CalendarDay.objects.create(workspace=other, date=MONDAY, kind="off", name="Secret")
        WorkCalendar.objects.create(workspace=other, weekdays=[7])
        app = company.app("ada")
        assert content(app.get(f"{company.root}/calendar/")) == {**DEFAULTS, "days": []}
        assert app.delete(f"{company.root}/calendar/days/{theirs.id}/").status_code == 404
        assert app.get("/api/workspaces/other/calendar/").status_code == 403


class TestImport:
    FILE = "date,name,kind\n2027-01-01,New Year,off\n2027-01-04,Same,off\n2027-01-05,New name,off\nsoon,x,off\n"

    def send(self, company, text=FILE, status=200, **data):
        text = text if isinstance(text, bytes) else text.encode()
        body = {"file": SimpleUploadedFile("days.csv", text), **data}
        return content(company.app("ada").post(f"{company.root}/calendar/import/", body, format="multipart"), status)

    @pytest.fixture(autouse=True)
    def existing(self, company):
        new_day(company, MONDAY, name="Same"), new_day(company, date(2027, 1, 5), name="Old name")
        new_day(company, date(2027, 3, 1), name="Not in the file")

    def names(self):
        return dict(CalendarDay.objects.values_list("name", "date"))

    # Without dry_run nothing is saved, though forms leave out what is false
    @pytest.mark.parametrize("data", [{}, {"dry_run": "true"}])
    def test_dry_run(self, company, data):
        before = self.names()
        assert self.send(company, **data) == {
            "days": [
                {"date": "2027-01-01", "kind": "off", "name": "New Year", "change": "new"},
                {"date": "2027-01-04", "kind": "off", "name": "Same", "change": "same"},
                {"date": "2027-01-05", "kind": "off", "name": "New name", "change": "changed"},
            ],
            "skipped": [{"line": 5, "reason": "bad_date"}],
        }
        assert self.names() == before

    def test_save(self, company):
        preview = self.send(company)
        assert self.send(company, dry_run="false") == preview
        assert set(self.names()) == {"New Year", "Same", "New name", "Not in the file"}
        assert {day["change"] for day in self.send(company)["days"]} == {"same"}
        assert CalendarDay.objects.get(name="New Year").created_by == company.ada

    def test_big5(self, company):
        text = "西元日期,星期,是否放假,備註\n20270101,五,2,開國紀念日\n20270206,六,0,補行上班\n"
        days = self.send(company, text.encode("big5"), dry_run="false")["days"]
        assert [(day["kind"], day["name"]) for day in days] == [("off", "開國紀念日"), ("working", "補行上班")]
        assert CalendarDay.objects.get(date=date(2027, 2, 6)).kind == "working"

    def test_the_weekdays_of_the_workspace_count(self, company):
        text = "date,name,kind\n2027-01-09,,off\n"
        assert self.send(company, text)["days"] == []
        WorkCalendar.objects.create(workspace=company.workspace, weekdays=[6])
        assert len(self.send(company, text)["days"]) == 1

    @pytest.mark.parametrize(
        "text, code",
        [
            ("x" * (1024 * 1024 + 1), "FILE_TOO_LARGE"),
            ("date,name\n" + "x,y\n" * 2001, "TOO_MANY_DAYS"),
            ("", "INVALID"),
            (b"\x00\xff", "UNREADABLE_FILE"),
        ],
    )
    def test_refused(self, company, text, code):
        before = self.names()
        found = self.send(company, text, 400, dry_run="false")
        # The parser drops empty files or keeps them
        assert found["code"] == code or (text == "" and found["code"] == "UNREADABLE_FILE")
        assert self.names() == before

    def test_no_file(self, company):
        app, url = company.app("ada"), f"{company.root}/calendar/import/"
        for body in ({}, {"file": "date,name"}, {"dry_run": "maybe"}):
            assert content(app.post(url, body, format="multipart"), 400)["code"] == "INVALID"
        assert app.post(url, {"file": "x"}, format="json").status_code == 415


class TestWhoIsAway:
    def test_who_sees_and_changes_the_absence_of_max(self, company):
        """Max, who leads him, and who manages bookings. Not Sam, who is an engineer of the project."""
        absence = away(company)
        url = f"{company.root}/absences/"
        may = {"ada", "dora", "finn", "lea", "max"}
        for name in MEMBERS:
            rows = content(company.app(name).get(url, {"from": "2027-01-01", "to": "2027-01-31"}))
            assert [row["id"] for row in rows] == ([str(absence.id)] if name in may else []), name
            asked = content(company.app(name).get(url, {"member_id": str(company.max.id)}))
            assert asked == rows
        for name in ("gus", "stranger"):
            assert company.app(name).get(url).status_code == 403

        body = {"member_id": str(company.max.id), **WHOLE_WEEK}
        allowed(may, lambda name: company.app(name).post(url, body, format="json"))
        allowed(
            may, lambda name: company.app(name).patch(f"{url}{absence.id}/", {"end_date": "2027-01-07"}, format="json")
        )
        allowed(may, lambda name: company.app(name).delete(f"{url}{away(company).id}/"))

    @pytest.mark.parametrize("why", ["left the project", "archived", "deleted", "guest in it", "no longer leads"])
    def test_a_lead_only_for_the_people_of_the_project(self, company, why):
        absence = away(company)
        in_project = ProjectMember.objects.filter(project=company.project)
        if why == "left the project":
            in_project.filter(member=company.max).update(is_active=False)
        elif why == "guest in it":
            in_project.filter(member=company.max).update(role=5)
        elif why == "no longer leads":
            in_project.filter(member=company.lea).update(role=15)
        else:
            Project.objects.filter(id=company.project.id).update(**{f"{why}_at": timezone.now()})
        app, url = company.app("lea"), f"{company.root}/absences/"
        assert content(app.get(url)) == []
        assert app.post(url, {"member_id": str(company.max.id), **WHOLE_WEEK}, format="json").status_code == 403
        assert app.delete(f"{url}{absence.id}/").status_code == 403

    def test_nobody_learns_whether_somebody_exists(self, company):
        url, answers = f"{company.root}/absences/", set()
        ids = [uuid4(), company.stranger.id, company.otto.id, company.gus.id]
        for member_id in ids:
            response = company.app("lea").post(url, {"member_id": str(member_id), **WHOLE_WEEK}, format="json")
            answers.add((response.status_code, response.content))
            assert content(company.app("lea").get(url, {"member_id": str(member_id)})) == []
        assert len(answers) == 1 and answers.pop()[0] == 403
        # Nor can anybody be away who is not a member
        for member_id in (uuid4(), company.stranger.id, company.gus.id):
            body = {"member_id": str(member_id), **WHOLE_WEEK}
            assert company.app("ada").post(url, body, format="json").status_code == 403
        assert not Absence.objects.exists()

    def test_people_who_left_the_workspace(self, company):
        away(company)
        WorkspaceMember.objects.filter(member=company.max).update(is_active=False)
        assert content(company.app("ada").get(f"{company.root}/absences/")) == []
        assert company.app("max").get(f"{company.root}/absences/").status_code == 403

    def test_of_another_workspace(self, company):
        other = Workspace.objects.create(name="Other", slug="other", owner=company.ada)
        WorkspaceMember.objects.create(workspace=other, member=company.max, role=15)
        WorkspaceMember.objects.create(workspace=other, member=company.sue, role=20)
        absence = away(company)
        url = "/api/workspaces/other/absences/"
        for name in ("sue", "max"):
            assert content(company.app(name).get(url)) == []
            assert company.app(name).delete(f"{url}{absence.id}/").status_code == 404

    def test_what_others_are_told(self, company):
        """In the planning, that somebody is away and for how long, without an id or who entered it"""
        absence = away(company, start_time=time(9), end_time=time(12))
        params = {"from": "2027-01-04", "to": "2027-01-08", "hours_per_day": 6}
        response = company.app("sam").get(f"{company.url}/bookings/availability/", params)
        row = next(row for row in content(response) if row["member_id"] == str(company.max.id))
        assert row["absent"] == [
            {"start_date": "2027-01-04", "end_date": "2027-01-08", "start_time": "09:00", "end_time": "12:00"}
        ]
        assert (row["is_available"], row["free_hours_min"], row["conflict_count"]) == (False, 5, 5)
        assert "is_over_limit" not in row
        overview = company.app("sam").get(f"{company.root}/bookings/overview/", params)
        for answer in (response, overview):
            assert str(absence.id) not in answer.content.decode()


class TestAbsence:
    def post(self, company, name="max", status=201, **data):
        body = {**WHOLE_WEEK, **data}
        return content(company.app(name).post(f"{company.root}/absences/", body, format="json"), status)

    def test_the_answer(self, company):
        new_day(company, date(2027, 1, 5))
        found = self.post(company)
        assert found == {
            "id": found["id"],
            "member_id": str(company.max.id),
            **WHOLE_WEEK,
            "start_time": None,
            "end_time": None,
            "hours": 32.0,
            "may_change": True,
            "collisions": [],
        }
        changed = company.app("max").patch(
            f"{company.root}/absences/{found['id']}/", {"start_time": "13:00", "end_time": "18:00"}, format="json"
        )
        assert content(changed) == {**found, "start_time": "13:00", "end_time": "18:00", "hours": 20.0}
        listed = {key: value for key, value in content(changed).items() if key != "collisions"}
        assert content(company.app("max").get(f"{company.root}/absences/")) == [listed]
        whole = company.app("max").patch(
            f"{company.root}/absences/{found['id']}/", {"start_time": None, "end_time": None}, format="json"
        )
        assert content(whole) == found

    @pytest.mark.parametrize(
        "data",
        [
            {"start_date": None},
            {"end_date": "2027-01-03"},
            {"end_date": "2028-01-05"},
            {"start_time": "09:00"},
            {"start_time": "09:00", "end_time": "09:00"},
            {"start_time": "09:15", "end_time": "10:00"},
            {"start_time": "x", "end_time": "10:00"},
            {"member_id": "somebody"},
            {"member_id": None},
        ],
    )
    def test_invalid(self, company, data):
        assert self.post(company, status=400, **data)["code"] == "INVALID"
        assert not Absence.objects.exists()

    def test_the_longest(self, company):
        assert self.post(company, end_date="2028-01-04")

    def test_changes_are_checked_with_the_stored_values(self, company):
        absence = away(company, start_time=time(9), end_time=time(12))
        url = f"{company.root}/absences/{absence.id}/"
        for data in (
            {"end_date": "2027-01-01"},
            {"end_time": None},
            {"start_time": "12:00"},
            {"member_id": str(company.lea.id)},
        ):
            assert content(company.app("max").patch(url, data, format="json"), 400)["code"] == "INVALID"
        assert company.app("max").patch(url, {"member_id": str(company.max.id)}, format="json").status_code == 200

    def test_range(self, company):
        away(company), away(company, start=date(2027, 2, 1), end=date(2027, 2, 1))
        get = company.app("max").get
        url = f"{company.root}/absences/"
        assert len(content(get(url))) == 2
        assert len(content(get(url, {"from": "2027-01-08", "to": "2027-01-31"}))) == 1
        assert content(get(url, {"from": "2027-01-09", "to": "2027-01-31"})) == []
        assert get(url, {"from": "2027-02-01", "to": "2027-01-01"}).status_code == 400
        assert get(url, {"member_id": "x"}).status_code == 400

    def test_collisions(self, company):
        """Saved all the same. Lea is told the name of the project she is not in, and no more."""
        case_b = other_project(company)
        ProjectMember.objects.create(project=case_b, member=company.max, role=15)
        new_day(company, date(2027, 1, 6))
        book(company.project, company.max, hours_per_day=4, title="Secret", weekdays=[1, 2, 3])
        book(case_b, company.max, hours_per_day=2, weekdays=[1])
        # Not within the working hours, so there is nothing to collide with
        book(case_b, company.max, hours_per_day=3, weekdays=[4], is_overtime=True)
        found = self.post(company, name="lea", member_id=str(company.max.id), start_time="09:00", end_time="12:00")
        assert found["collisions"] == [
            {"date": "2027-01-04", "absent_hours": 3.0, "project_name": "Case A", "hours": 4.0},
            {"date": "2027-01-04", "absent_hours": 3.0, "project_name": "Case B", "hours": 2.0},
        ]
        # Together with another absence, Tuesday has not enough time left either
        away(company, start=date(2027, 1, 5), end=date(2027, 1, 5), start_time=time(13), end_time=time(15))
        found = company.app("max").patch(f"{company.root}/absences/{found['id']}/", {}, format="json")
        assert [(row["date"], row["absent_hours"]) for row in content(found)["collisions"]] == [
            ("2027-01-04", 3.0),
            ("2027-01-04", 3.0),
            ("2027-01-05", 5.0),
        ]

    def test_at_most_31_collisions(self, company):
        book(company.project, company.max, end_date=date(2027, 12, 31))
        assert len(self.post(company, end_date="2027-12-31")["collisions"]) == 31

    def test_the_number_of_queries_does_not_grow(self, company):
        def queries(end):
            with CaptureQueriesContext(connection) as captured:
                self.post(company, end_date=end)
            return len(captured)

        book(company.project, company.max, end_date=date(2027, 12, 31))
        few = queries("2027-01-04")
        for _ in range(5):
            book(company.project, company.max, end_date=date(2027, 12, 31))
        assert queries("2027-12-31") == few
