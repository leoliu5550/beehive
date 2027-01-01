# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from rest_framework import serializers

from beehive.db.models import CalendarDay, WorkCalendar
from beehive.utils.planned_work import counted_hours, split_hours
from beehive.utils.work_calendar import Calendar
from beehive.utils.work_item_hours import MAX_SHARES, EstimatedHoursField, HourSharesField

pytestmark = pytest.mark.unit

MONDAY, SUNDAY = date(2027, 1, 4), date(2027, 1, 10)
ANN, BEN = uuid4(), uuid4()


def calendar(**days):
    """d5="off" for 5 January"""
    found = {date(2027, 1, int(day[1:])): CalendarDay(kind=kind) for day, kind in days.items()}
    return Calendar(WorkCalendar(), found)


@pytest.mark.parametrize("is_overtime", [False, True])
@pytest.mark.parametrize("length", [*range(16), 100, 365])
def test_count_days_is_the_number_of_counted_days(is_overtime, length):
    # A holiday, a holiday on a day off, a worked Saturday and a worked day that is worked on anyway
    special = calendar(d5="off", d10="off", d9="working", d6="working")
    for shift in range(7):
        start = MONDAY + timedelta(days=shift)
        end = start + timedelta(days=length)
        expected = len(special.counted_days(start, end, range(1, 8), is_overtime))
        assert special.count_days(start, end, is_overtime) == expected


def test_count_days_of_any_range():
    assert calendar().count_days(date.min, date.max, True) == 3652059
    assert calendar().count_days(date.min, date.max, False) > 2_600_000
    assert calendar().count_days(SUNDAY, MONDAY, False) == calendar().count_days(SUNDAY, MONDAY, True) == 0


@pytest.mark.parametrize(
    "shares, expected",
    [
        ({}, (6, 6)),
        ({ANN: 1, BEN: 2}, (4, 8)),
        ({ANN: 30, BEN: 10}, (9, 3)),
        ({ANN: 0.5, BEN: 1.5}, (3, 9)),
        # Not exactly the assignees
        ({ANN: 5}, (6, 6)),
        ({ANN: 1, BEN: 2, uuid4(): 3}, (6, 6)),
        ({ANN: 1, uuid4(): 2}, (6, 6)),
    ],
)
def test_split(shares, expected):
    shares = {str(user_id): weight for user_id, weight in shares.items()}
    assert split_hours(Decimal(12), [ANN, BEN], shares) == dict(zip((ANN, BEN), expected))


def test_split_among_nobody():
    assert split_hours(Decimal(12), [], {}) == {}


def test_the_larger_one_counts():
    def plan(hours, member=ANN, project="A", is_overtime=False, start=MONDAY, end=MONDAY):
        return SimpleNamespace(
            member_id=member,
            project_id=project,
            start_date=start,
            end_date=end,
            weekdays=[1, 2, 3, 4, 5, 6, 7],
            hours_per_day=Decimal(hours),
            is_overtime=is_overtime,
        )

    tuesday = date(2027, 1, 5)
    booked = [plan(4, end=tuesday), plan(1), plan(2, is_overtime=True), plan(3, project="B"), plan(1, member=None)]
    work = [plan(2), plan(2), plan(6, start=tuesday, end=tuesday), plan(3, is_overtime=True), plan(5, member=None)]
    ordinary, overtime = counted_hours(booked, work, MONDAY, SUNDAY, calendar())
    assert ordinary == {
        (ANN, MONDAY, "A"): 5,
        (ANN, tuesday, "A"): 6,
        (ANN, MONDAY, "B"): 3,
        (None, MONDAY, "A"): 5,
    }
    assert overtime == {(ANN, MONDAY, "A"): 3}


@pytest.mark.parametrize("value", [0.25, "8.00", 8, 9999])
def test_valid_hours(value):
    assert EstimatedHoursField().run_validation(value) == Decimal(str(value))


@pytest.mark.parametrize("value", [0, -1, 0.1, 9999.25, 10000, "x", "NaN", "Infinity", "", True, [], {}])
def test_invalid_hours(value):
    with pytest.raises(serializers.ValidationError):
        EstimatedHoursField().run_validation(value)


def test_valid_shares():
    assert HourSharesField().run_validation({str(ANN).upper(): 1, BEN.hex: 0.5}) == {str(ANN): 1, str(BEN): 0.5}


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        "x",
        {"x": 1},
        {str(ANN): 0},
        {str(ANN): -1},
        {str(ANN): True},
        {str(ANN): "1"},
        {str(ANN): None},
        {str(ANN): float("inf")},
        {str(ANN): float("nan")},
        {str(ANN): 10**400},
        {str(uuid4()): 1 for _ in range(MAX_SHARES + 1)},
    ],
)
def test_invalid_shares(value):
    with pytest.raises(serializers.ValidationError):
        HourSharesField().run_validation(value)
