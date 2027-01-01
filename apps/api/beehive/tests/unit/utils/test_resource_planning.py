# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date
from types import SimpleNamespace

import pytest
from django.db import IntegrityError, transaction

from beehive.app.serializers import BookingPatternSerializer
from beehive.db.models import Project, ResourceBooking, WorkCalendar
from beehive.utils.resource_planning import days_in_range
from beehive.utils.work_calendar import Calendar, matching_days

pytestmark = pytest.mark.unit


def test_matching_days_includes_both_ends():
    monday, next_monday = date(2027, 1, 4), date(2027, 1, 11)
    assert matching_days(monday, next_monday, [1]) == [monday, next_monday]
    assert matching_days(monday, monday, [1, 2]) == [monday]
    assert matching_days(monday, monday, [2]) == []
    assert matching_days(next_monday, monday, [1]) == []


def test_matching_days_at_the_end_of_the_calendar():
    assert matching_days(date.max, date.max, range(1, 8)) == [date.max]


def test_days_in_range_of_a_booking():
    calendar = Calendar(WorkCalendar())
    booking = SimpleNamespace(
        start_date=date(2027, 1, 4), end_date=date(2027, 1, 20), weekdays=[1, 3], is_overtime=False
    )
    wednesday, monday = date(2027, 1, 6), date(2027, 1, 11)
    assert days_in_range(booking, date(2027, 1, 5), monday, calendar) == [wednesday, monday]
    assert days_in_range(booking, date(2027, 2, 1), date(2027, 2, 28), calendar) == []


@pytest.mark.parametrize("end, valid", [("2027-01-04", True), ("2029-01-03", True), ("2029-01-04", False)])
def test_longest_booking(end, valid):
    """731 days, both ends included"""
    data = {"start_date": "2027-01-04", "end_date": end, "hours_per_day": 1}
    assert BookingPatternSerializer(data=data).is_valid() is valid


@pytest.mark.django_db
@pytest.mark.parametrize(
    "values", [{"end_date": date(2027, 1, 3)}, {"hours_per_day": 0}, {"hours_per_day": 24.25}, {"title": ""}]
)
def test_the_database_refuses_what_cannot_be(workspace, values):
    project = Project.objects.create(name="Case A", identifier="AAA", workspace=workspace)
    valid = {"title": "x", "start_date": date(2027, 1, 4), "end_date": date(2027, 1, 4), "hours_per_day": 8}
    ResourceBooking.objects.create(project=project, **valid)
    with pytest.raises(IntegrityError), transaction.atomic():
        ResourceBooking.objects.create(project=project, **{**valid, **values})


@pytest.mark.django_db
def test_new_projects_are_private(workspace):
    assert Project.objects.create(name="Case A", identifier="AAA", workspace=workspace).network == 0
