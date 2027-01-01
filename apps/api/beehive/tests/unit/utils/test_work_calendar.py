# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date, time
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.db import IntegrityError, transaction

from beehive.db.models import Absence, CalendarDay, WorkCalendar
from beehive.utils.work_calendar import Calendar

pytestmark = pytest.mark.unit

MONDAY, TUESDAY, FRIDAY = date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 8)
SATURDAY, SUNDAY = date(2027, 1, 9), date(2027, 1, 10)


def calendar(*days, **week):
    return Calendar(WorkCalendar(**week), {day: CalendarDay(date=day, kind=kind) for day, kind in days})


def away(start=MONDAY, end=None, start_time=None, end_time=None):
    return SimpleNamespace(start_date=start, end_date=end or start, start_time=start_time, end_time=end_time)


def hours(found, *absences, start=MONDAY, end=SUNDAY):
    return {day: float(absent) for day, absent in found.absent_hours(absences, start, end).items()}


@pytest.mark.parametrize(
    "week, expected",
    [
        ({}, "8"),
        ({"day_end": time(17, 30)}, "7.5"),
        ({"lunch_start": None, "lunch_end": None}, "9"),
        ({"lunch_end": time(13, 30)}, "7.5"),
    ],
)
def test_daily_hours(week, expected):
    assert calendar(**week).daily_hours == Decimal(expected)


def test_special_days_win_over_the_week():
    found = calendar((TUESDAY, "off"), (SATURDAY, "working"))
    assert found.working_days(MONDAY, SUNDAY) == [MONDAY, date(2027, 1, 6), date(2027, 1, 7), FRIDAY, SATURDAY]
    assert calendar(weekdays=[6]).working_days(MONDAY, SUNDAY) == [SATURDAY]


def test_overtime_counts_on_any_day_and_ordinary_hours_only_on_working_days():
    found = calendar((TUESDAY, "off"))
    assert found.counted_days(MONDAY, SUNDAY, [1, 2, 6], False) == [MONDAY]
    assert found.counted_days(MONDAY, SUNDAY, [1, 2, 6], True) == [MONDAY, TUESDAY, SATURDAY]


@pytest.mark.parametrize(
    "start, end, expected",
    [
        (None, None, 8),
        # The shortcuts of the form
        (time(9), time(12), 3),
        (time(13), time(18), 5),
        # Lunch does not count
        (time(9), time(18), 8),
        (time(11, 30), time(13, 30), 1),
        (time(12), time(13), None),
        # Neither does what is before and after work
        (time(7), time(10), 1),
        (time(17, 30), time(23, 30), 0.5),
        (time(19), time(20), None),
    ],
)
def test_absent_hours_of_a_day(start, end, expected):
    assert hours(calendar(), away(MONDAY, None, start, end)) == ({MONDAY: expected} if expected else {})


def test_absences_that_overlap_count_once():
    morning, long_morning = away(MONDAY, TUESDAY, time(9), time(12)), away(MONDAY, None, time(10), time(14))
    evening = away(MONDAY, None, time(17), time(18))
    assert hours(calendar(), morning, long_morning, evening) == {MONDAY: 5, TUESDAY: 3}
    # One within another, in any order
    inner = away(MONDAY, None, time(10), time(11))
    assert hours(calendar(), inner, morning) == hours(calendar(), morning, inner) == {MONDAY: 3, TUESDAY: 3}
    assert hours(calendar(), morning, away(MONDAY), away(MONDAY)) == {MONDAY: 8, TUESDAY: 3}


def test_absences_only_count_on_working_days_in_the_range():
    whole = away(date(2026, 12, 1), date(2027, 3, 1))
    found = calendar((TUESDAY, "off"), (SATURDAY, "working"))
    assert hours(found, whole, start=MONDAY) == {
        MONDAY: 8,
        date(2027, 1, 6): 8,
        date(2027, 1, 7): 8,
        FRIDAY: 8,
        SATURDAY: 8,
    }
    assert hours(found, whole, start=TUESDAY, end=TUESDAY) == {}
    assert hours(found, away(date(2027, 2, 1))) == {}


def test_other_working_times_change_the_hours_of_an_absence():
    morning = away(MONDAY, None, time(9), time(12))
    assert hours(calendar(day_start=time(8), lunch_start=time(11)), morning) == {MONDAY: 2}


def test_the_end_of_the_calendar():
    last = away(date.max)
    assert calendar().absent_hours([last], date.max, date.max) == {date.max: 8}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model, values",
    [
        (Absence, {"end_date": date(2027, 1, 3)}),
        (Absence, {"start_time": time(9)}),
        (Absence, {"end_time": time(9)}),
        (Absence, {"start_time": time(9), "end_time": time(9)}),
        (WorkCalendar, {"day_end": time(9)}),
        (WorkCalendar, {"lunch_start": None}),
        (WorkCalendar, {"lunch_end": time(11)}),
        (WorkCalendar, {"lunch_start": time(8)}),
        (WorkCalendar, {"lunch_end": time(19)}),
    ],
)
def test_the_database_refuses_what_cannot_be(workspace, create_user, model, values):
    if model is Absence:
        values = {"member": create_user, "start_date": MONDAY, "end_date": MONDAY, **values}
    with pytest.raises(IntegrityError), transaction.atomic():
        model.objects.create(workspace=workspace, **values)


@pytest.mark.django_db
def test_one_special_day_per_date_among_the_not_deleted(workspace):
    day = {"workspace": workspace, "date": MONDAY, "kind": "off"}
    CalendarDay.objects.create(**day).delete()
    CalendarDay.objects.create(**day)
    with pytest.raises(IntegrityError), transaction.atomic():
        CalendarDay.objects.create(**day)
