# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""When people work: the one place that decides which days and hours count.

A workspace has working days of the week and special days, which win over them. Absences take hours away from the
working time of a day. What is planned for people is in ``beehive.utils.resource_planning``.
"""

# Python imports
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from decimal import Decimal

# Module imports
from beehive.db.models import Absence, CalendarDay, WorkCalendar, WorkspaceMember

ZERO = Decimal(0)
# Whatever is planned, a day has no more
HOURS_OF_A_DAY = 24
MAX_ABSENCE_DAYS = 366


def matching_days(start, end, weekdays):
    """The dates from start to end, both included, that are one of the ISO weekdays"""
    days = (start + timedelta(days=offset) for offset in range((end - start).days + 1))
    return [day for day in days if day.isoweekday() in weekdays]


def _minutes(value: time):
    return value.hour * 60 + value.minute


def _hours(minutes):
    return Decimal(minutes) / 60


def format_time(value):
    return value.strftime("%H:%M") if value else None


@dataclass(frozen=True)
class Calendar:
    """The working time of a workspace. It only knows the special days it was loaded with."""

    week: WorkCalendar
    days: dict[date, CalendarDay] = field(default_factory=dict)

    @property
    def weekdays(self):
        return self.week.weekdays

    @property
    def working_spans(self):
        """The parts of a working day, in minutes since midnight"""
        week = self.week
        start, end = _minutes(week.day_start), _minutes(week.day_end)
        if week.lunch_start is None:
            return [(start, end)]
        return [(start, _minutes(week.lunch_start)), (_minutes(week.lunch_end), end)]

    @property
    def daily_hours(self):
        return _hours(sum(end - start for start, end in self.working_spans))

    def is_working(self, day):
        special = self.days.get(day)
        return special.kind == CalendarDay.Kind.WORKING if special else day.isoweekday() in self.weekdays

    def working_days(self, start, end):
        return [day for day in matching_days(start, end, range(1, 8)) if self.is_working(day)]

    def counted_days(self, start, end, weekdays, is_overtime):
        """The days on which something planned for these weekdays takes place"""
        days = matching_days(start, end, weekdays)
        return days if is_overtime else [day for day in days if self.is_working(day)]

    def count_days(self, start, end, is_overtime):
        """How many counted_days there are from start to end on all weekdays. Quick for any range."""
        total = max((end - start).days + 1, 0)
        if is_overtime:
            return total
        weeks, rest = divmod(total, 7)
        count = weeks * len(set(self.weekdays))
        count += sum((start + timedelta(days=offset)).isoweekday() in self.weekdays for offset in range(rest))
        for day in self.days:
            if start <= day <= end:
                count += self.is_working(day) - (day.isoweekday() in self.weekdays)
        return count

    def _absent_hours_of_a_day(self, times, daily_hours=None):
        """times are the from and to of absences, None and None for a whole day"""
        limit = self.daily_hours if daily_hours is None else daily_hours
        if (None, None) in times:
            return limit
        away = sorted((_minutes(start), _minutes(end)) for start, end in times)
        total = 0
        for span_start, span_end in self.working_spans:
            counted_to = span_start
            for start, end in away:
                start, end = max(start, counted_to), min(end, span_end)
                if end > start:
                    total += end - start
                    counted_to = end
        return min(_hours(total), limit)

    def absent_hours(self, absences, start, end, daily_hours=None):
        """By date, the working hours that one person's absences take from start to end, without days of none."""
        times_of = defaultdict(set)
        for absence in absences:
            for day in self.working_days(max(absence.start_date, start), min(absence.end_date, end)):
                times_of[day].add((absence.start_time, absence.end_time))
        hours_of_times = {
            times: self._absent_hours_of_a_day(times, daily_hours=daily_hours)
            for times in {frozenset(found) for found in times_of.values()}
        }
        hours = {day: hours_of_times[frozenset(times_of[day])] for day in sorted(times_of)}
        return {day: absent for day, absent in hours.items() if absent}


def week_of_workspace(slug):
    return WorkCalendar.objects.filter(workspace__slug=slug).first() or WorkCalendar()


def special_days(slug, start=None, end=None):
    days = CalendarDay.objects.filter(workspace__slug=slug)
    if start:
        days = days.filter(date__gte=start)
    if end:
        days = days.filter(date__lte=end)
    return days


def load_calendar(slug, start=None, end=None):
    """The calendar for the days from start to end, or for all days. Two queries."""
    return Calendar(week_of_workspace(slug), {day.date: day for day in special_days(slug, start, end)})


def absences(slug, start=None, end=None):
    """Those that touch the range"""
    found = Absence.objects.filter(workspace__slug=slug)
    if start:
        found = found.filter(end_date__gte=start)
    if end:
        found = found.filter(start_date__lte=end)
    return found


def absences_by_member(slug, start, end, member_ids):
    by_member = defaultdict(list)
    for absence in absences(slug, start, end).filter(member_id__in=member_ids):
        by_member[absence.member_id].append(absence)
    return by_member


def daily_hours_by_member(slug, member_ids, default_hours):
    """Effective daily working hours for each member, falling back to the workspace calendar."""
    overrides = dict(
        WorkspaceMember.objects.filter(
            workspace__slug=slug,
            member_id__in=member_ids,
            is_active=True,
            daily_hours__isnull=False,
        ).values_list("member_id", "daily_hours")
    )
    return {member_id: overrides.get(member_id, default_hours) for member_id in member_ids}
