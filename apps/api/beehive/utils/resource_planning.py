# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Who is planned for what, and whether they still have the time.

Conflicts and availability are shown to project members, who may learn which
project takes a person's time and who manages it, and nothing else of that
project: what is built for them here has no ids, titles or notes.

Which days and hours count is decided in ``beehive.utils.work_calendar``, and what
work items take in ``beehive.utils.planned_work``. Ordinary bookings share the
available hours of a day, overtime comes on top of them.
"""

# Python imports
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

# Django imports
from django.db.models import BooleanField, Case, Exists, OuterRef, Value, When

# Module imports
from beehive.app.permissions.base import ROLE
from beehive.db.models import Project, ProjectMember, ResourceBooking, WorkspaceMember
from beehive.utils.planned_work import (
    EVERY_DAY,
    as_number,
    by_member_and_day,
    counted_hours,
    split_hours,
    taken_work,
)
from beehive.utils.work_calendar import (
    HOURS_OF_A_DAY,
    ZERO,
    absences,
    absences_by_member,
    daily_hours_by_member,
    format_time,
    load_calendar,
    matching_days,
)

MAX_BOOKING_DAYS = 731
MAX_CONFLICT_DAYS = 31
# Work items can last for ever, but nobody plans further ahead than ten years
MAX_CHECKED_DAYS = 3660
# Hours of work items are split into parts like thirds, whose sum can miss a whole number by a hair
TOLERANCE = Decimal("0.005")


def bookings(slug):
    """The workspace's bookings with is_member_active, which is null for open positions"""
    project_member = ProjectMember.objects.filter(
        project_id=OuterRef("project_id"), member_id=OuterRef("member_id"), is_active=True
    )
    workspace_member = WorkspaceMember.objects.filter(
        workspace_id=OuterRef("workspace_id"), member_id=OuterRef("member_id"), is_active=True
    )
    return ResourceBooking.objects.filter(workspace__slug=slug, project__deleted_at__isnull=True).annotate(
        is_member_active=Case(
            When(member__isnull=True, then=Value(None)),
            default=Exists(project_member) & Exists(workspace_member),
            output_field=BooleanField(null=True),
        )
    )


def taken_bookings(slug):
    """The bookings that take somebody's time"""
    return bookings(slug).filter(project__archived_at__isnull=True, is_member_active=True)


def open_bookings(slug):
    """The positions that nobody has yet"""
    return bookings(slug).filter(project__archived_at__isnull=True, member__isnull=True)


def in_range(queryset, start=None, end=None):
    if start:
        queryset = queryset.filter(end_date__gte=start)
    if end:
        queryset = queryset.filter(start_date__lte=end)
    return queryset


def days_in_range(booking, start, end, calendar):
    """The days in the range on which a booking takes place"""
    return calendar.counted_days(
        max(booking.start_date, start), min(booking.end_date, end), booking.weekdays, booking.is_overtime
    )


def project_leads(projects):
    """The users who lead each project, by project id: its project_lead or, if that is no admin of it, its admins.

    A platform admin becomes a project admin by joining, so they only count where nobody else leads. Without any admin
    it is the project_lead after all. ProjectListSerializer.get_lead_ids does the same.
    Select project_lead__avatar_asset with the projects, or each costs a query.
    """
    admins, platform_admins = defaultdict(list), defaultdict(list)
    is_platform_admin = WorkspaceMember.objects.filter(
        workspace_id=OuterRef("workspace_id"), member_id=OuterRef("member_id"), role=ROLE.ADMIN.value, is_active=True
    )
    for admin in (
        ProjectMember.objects.filter(
            project_id__in=[project.id for project in projects],
            role=ROLE.ADMIN.value,
            is_active=True,
            member__is_bot=False,
        )
        .annotate(is_platform_admin=Exists(is_platform_admin))
        .select_related("member__avatar_asset")
        .order_by("member__display_name", "member_id")
    ):
        (platform_admins if admin.is_platform_admin else admins)[admin.project_id].append(admin.member)
    leads = {}
    for project in projects:
        named = [project.project_lead] if project.project_lead else []
        if named and named[0] in admins[project.id] + platform_admins[project.id]:
            leads[project.id] = named
        else:
            leads[project.id] = admins[project.id] or platform_admins[project.id] or named
    return leads


def project_descriptions(project_ids, own_project_id):
    """What a project member may know of the projects that take a person's time"""
    projects = Project.objects.filter(id__in=project_ids).select_related("project_lead__avatar_asset")
    leads = project_leads(projects)
    return {
        project.id: {
            "project_name": project.name,
            "managers": [user.display_name for user in leads[project.id]],
            "is_this_project": project.id == own_project_id,
        }
        for project in projects
    }


def _conflict(day, requested, by_project, absent_hours, daily_hours, projects):
    """What to tell if the requested hours do not fit on a day, or None. by_project is what takes hours already."""
    taken_hours = sum(by_project.values(), ZERO)
    available_hours = daily_hours - absent_hours
    free_hours = max(available_hours - taken_hours, ZERO)
    if requested - free_hours <= TOLERANCE:
        return None
    return {
        "date": day.isoformat(),
        "taken_hours": as_number(taken_hours),
        "available_hours": as_number(available_hours),
        "absent_hours": as_number(absent_hours),
        "free_hours": as_number(free_hours),
        "requested_hours": as_number(requested),
        "taken_by": [{**projects[taking_id], "hours": as_number(hours)} for taking_id, hours in by_project.items()],
    }


def availability(slug, project_id, member_ids, pattern, calendar, exclude=None):
    """For each member, what already takes their time on the days of an ordinary booking.

    pattern has start_date, end_date, weekdays and hours_per_day. exclude is a
    booking of the project that is not counted, because it is being changed.
    Work items of the project itself do not count either: they are what the
    person is booked for.
    is_over_limit is for the server: too much, even if nobody was away.
    """
    start, end = pattern["start_date"], pattern["end_date"]
    requested = pattern["hours_per_day"]
    limits = daily_hours_by_member(slug, member_ids, calendar.daily_hours)
    days = calendar.counted_days(start, end, pattern["weekdays"], False)
    # Overtime of others may also be on the days off among them
    wanted = set(matching_days(start, end, pattern["weekdays"]))

    booked = in_range(taken_bookings(slug), start, end).filter(member_id__in=member_ids)
    if exclude:
        booked = booked.exclude(id=exclude, project_id=project_id)
    booked = list(booked)
    work = [one for one in taken_work(slug, start, end, member_ids=member_ids) if one.project_id != project_id]
    taken_of = defaultdict(list)
    for one in [*booked, *work]:
        if not wanted.isdisjoint(days_in_range(one, start, end, calendar)):
            taken_of[one.member_id].append(one)
    hours_of = by_member_and_day(counted_hours(booked, work, start, end, calendar).ordinary)
    projects = project_descriptions({one.project_id for found in taken_of.values() for one in found}, project_id)
    absences_of = absences_by_member(slug, start, end, member_ids)

    result = {}
    for member_id in member_ids:
        daily_hours = limits[member_id]
        conflicts = []
        is_over_limit = False
        # Nobody has working hours on days off
        least_free = daily_hours if days else ZERO
        absent = calendar.absent_hours(absences_of[member_id], start, end, daily_hours=daily_hours)
        for day in days:
            by_project = hours_of[member_id].get(day, {})
            absent_hours = absent.get(day, ZERO)
            taken_hours = sum(by_project.values(), ZERO)
            least_free = min(least_free, max(daily_hours - absent_hours - taken_hours, ZERO))
            conflict = _conflict(day, requested, by_project, absent_hours, daily_hours, projects)
            if conflict:
                is_over_limit = is_over_limit or requested - (daily_hours - taken_hours) > TOLERANCE
                conflicts.append(conflict)
        result[member_id] = {
            "is_available": not conflicts,
            "is_over_limit": is_over_limit,
            "daily_limit": float(daily_hours),
            "free_hours_min": as_number(least_free),
            "conflict_count": len(conflicts),
            "conflicts": conflicts[:MAX_CONFLICT_DAYS],
            "taken": [
                {
                    **projects[one.project_id],
                    "start_date": one.start_date.isoformat(),
                    "end_date": one.end_date.isoformat(),
                    "weekdays": one.weekdays,
                    "hours_per_day": as_number(one.hours_per_day),
                    "is_overtime": one.is_overtime,
                }
                for one in taken_of[member_id]
            ],
            "absent": [
                {
                    "start_date": absence.start_date.isoformat(),
                    "end_date": absence.end_date.isoformat(),
                    "start_time": format_time(absence.start_time),
                    "end_time": format_time(absence.end_time),
                }
                for absence in absences_of[member_id]
            ],
        }
    return result


def named_days_off(days, calendar):
    """To tell why nothing takes place on them"""
    return [
        {"date": day.isoformat(), "name": calendar.days[day].name if day in calendar.days else ""}
        for day in days[:MAX_CONFLICT_DAYS]
    ]


def check_work_item(slug, project_id, values, issue_id=None):
    """Whether a work item would be scheduled, and who of its assignees would not have the time for it.

    values has estimated_hours, start_date, target_date, is_overtime, assignee_ids and hour_shares. issue_id is the
    saved work item, which is not counted. Only a warning, so it does not lock anybody.
    """
    hours, start, end = values["estimated_hours"], values["start_date"], values["target_date"]
    is_overtime = values["is_overtime"]
    result = {"status": "scheduled", "days": 0, "days_off": [], "people": []}
    has_dates = start is not None and end is not None and start <= end
    if has_dates:
        calendar = load_calendar(slug, start, end)
        result["days"] = calendar.count_days(start, end, is_overtime)
    if hours is None:
        return {**result, "status": "no_hours"}
    if not has_dates:
        return {**result, "status": "no_dates"}
    last = start + timedelta(days=min((end - start).days, MAX_CHECKED_DAYS - 1))
    if not result["days"]:
        first_days = matching_days(start, last, EVERY_DAY)
        return {**result, "status": "days_off", "days_off": named_days_off(first_days, calendar)}

    hours_of = split_hours(hours, values["assignee_ids"], values["hour_shares"])
    conflicts_of = defaultdict(list)
    if hours_of and not is_overtime:
        conflicts_of = _work_item_conflicts(
            slug,
            project_id,
            {member_id: share / result["days"] for member_id, share in hours_of.items()},
            start,
            last,
            calendar,
            issue_id,
        )
    result["people"] = [
        {
            "member_id": str(member_id),
            "hours": as_number(share),
            "hours_per_day": as_number(share / result["days"]),
            "is_available": not conflicts_of[member_id],
            "conflicts": conflicts_of[member_id][:MAX_CONFLICT_DAYS],
            "conflict_count": len(conflicts_of[member_id]),
        }
        for member_id, share in hours_of.items()
    ]
    return result


def _work_item_conflicts(slug, project_id, requested_of, start, end, calendar, issue_id):
    """By member, the days on which a work item of the project does not fit. requested_of are the hours a day."""
    member_ids = list(requested_of)
    booked = in_range(taken_bookings(slug), start, end).filter(member_id__in=member_ids)
    # An id from elsewhere changes nothing, or the answer would tell about it
    work = [
        one
        for one in taken_work(slug, start, end, member_ids=member_ids)
        if one.project_id != project_id or one.issue.id != issue_id
    ]
    own_booked, own_work, other_booked, other_work = [], [], [], []
    for one in booked:
        (own_booked if one.project_id == project_id else other_booked).append(one)
    for one in work:
        (own_work if one.project_id == project_id else other_work).append(one)

    def hours_a_day(booked, work):
        return by_member_and_day(counted_hours(booked, work, start, end, calendar).ordinary)

    others_of = hours_a_day(other_booked, other_work)
    own_booked_of, own_work_of = hours_a_day(own_booked, []), hours_a_day([], own_work)
    projects = project_descriptions({project_id, *(one.project_id for one in [*other_booked, *other_work])}, project_id)
    absences_of = absences_by_member(slug, start, end, member_ids)
    limits = daily_hours_by_member(slug, member_ids, calendar.daily_hours)
    days = calendar.counted_days(start, end, EVERY_DAY, False)

    conflicts_of = defaultdict(list)
    for member_id, requested in requested_of.items():
        daily_hours = limits[member_id]
        absent = calendar.absent_hours(absences_of[member_id], start, end, daily_hours=daily_hours)
        for day in days:
            by_project = dict(others_of[member_id].get(day, {}))
            booked_hours = own_booked_of[member_id].get(day, {}).get(project_id, ZERO)
            work_hours = own_work_of[member_id].get(day, {}).get(project_id, ZERO)
            # What the project takes besides this work item, which its bookings cover
            own_hours = max(booked_hours, work_hours + requested) - requested
            if own_hours > TOLERANCE:
                by_project[project_id] = own_hours
            conflict = _conflict(day, requested, by_project, absent.get(day, ZERO), daily_hours, projects)
            if conflict:
                conflicts_of[member_id].append(conflict)
    return conflicts_of


def is_more_than_a_day(slug, project_id, pattern, calendar, exclude=None):
    """Whether a person would have more than 24 hours on a day with a booking, ordinary hours and overtime together"""
    start, end, member_id = pattern["start_date"], pattern["end_date"], pattern["member_id"]
    booked = in_range(taken_bookings(slug), start, end).filter(member_id=member_id).exclude(id=exclude)
    # As in availability, a booking covers the work items of its project
    work = [one for one in taken_work(slug, start, end, member_ids=[member_id]) if one.project_id != project_id]
    hours_of = defaultdict(Decimal)
    for counted in counted_hours(booked, work, start, end, calendar):
        for (_, day, _), hours in counted.items():
            hours_of[day] += hours
    days = calendar.counted_days(start, end, pattern["weekdays"], pattern["is_overtime"])
    return any(hours_of[day] + pattern["hours_per_day"] - HOURS_OF_A_DAY > TOLERANCE for day in days)


def absence_collisions(slug, absence):
    """What is planned for the person on the days of a saved absence for which too few hours are left"""
    start, end, member_id = absence.start_date, absence.end_date, absence.member_id
    calendar = load_calendar(slug, start, end)
    member_daily_hours = daily_hours_by_member(slug, [member_id], calendar.daily_hours)[member_id]
    affected = calendar.absent_hours([absence], start, end, daily_hours=member_daily_hours)
    # Together with the other absences on these days
    absent = calendar.absent_hours(
        absences(slug, start, end).filter(member_id=member_id), start, end, daily_hours=member_daily_hours
    )
    booked = in_range(taken_bookings(slug), start, end).filter(member_id=member_id)
    work = taken_work(slug, start, end, member_ids=[member_id])
    hours_of = by_member_and_day(counted_hours(booked, work, start, end, calendar).ordinary)[member_id]
    project_ids = {project_id for by_project in hours_of.values() for project_id in by_project}
    names = dict(Project.objects.filter(id__in=project_ids).values_list("id", "name"))
    collisions = [
        {
            "date": day.isoformat(),
            "absent_hours": float(absent[day]),
            "project_name": names[project_id],
            "hours": as_number(hours),
        }
        for day in sorted(affected)
        if sum(hours_of[day].values()) - (member_daily_hours - absent[day]) > TOLERANCE
        for project_id, hours in sorted(hours_of[day].items(), key=lambda item: (names[item[0]], str(item[0])))
    ]
    return collisions[:MAX_CONFLICT_DAYS]
