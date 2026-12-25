# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Who is planned for what, and whether they still have the time.

Conflicts and availability are shown to project members, who may learn which
project takes a person's time and who manages it, and nothing else of that
project: what is built for them here has no ids, titles or notes.

Which days and hours count is decided in ``plane.utils.work_calendar``. Ordinary
bookings share the available hours of a day, overtime comes on top of them.
"""

# Python imports
from collections import defaultdict
from decimal import Decimal

# Django imports
from django.db.models import BooleanField, Case, Exists, OuterRef, Value, When

# Module imports
from plane.app.permissions.base import ROLE
from plane.db.models import Project, ProjectMember, ResourceBooking, WorkspaceMember
from plane.utils.work_calendar import (
    HOURS_OF_A_DAY,
    ZERO,
    absences,
    absences_by_member,
    format_time,
    load_calendar,
    matching_days,
)

MAX_BOOKING_DAYS = 731
MAX_CONFLICT_DAYS = 31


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


def availability(slug, project_id, member_ids, pattern, calendar, exclude=None):
    """For each member, what already takes their time on the days of an ordinary booking.

    pattern has start_date, end_date, weekdays and hours_per_day. exclude is a
    booking of the project that is not counted, because it is being changed.
    is_over_limit is for the server: too much, even if nobody was away.
    """
    start, end = pattern["start_date"], pattern["end_date"]
    requested = pattern["hours_per_day"]
    daily_hours = calendar.daily_hours
    days = calendar.counted_days(start, end, pattern["weekdays"], False)
    # Overtime of others may also be on the days off among them
    wanted = set(matching_days(start, end, pattern["weekdays"]))

    taken = in_range(taken_bookings(slug), start, end).filter(member_id__in=member_ids)
    if exclude:
        taken = taken.exclude(id=exclude, project_id=project_id)
    # A person's bookings, and their ordinary hours by day and project
    bookings_of = defaultdict(list)
    hours_of = defaultdict(lambda: defaultdict(lambda: defaultdict(Decimal)))
    for booking in taken:
        shared = [day for day in days_in_range(booking, start, end, calendar) if day in wanted]
        if not shared:
            continue
        bookings_of[booking.member_id].append(booking)
        if booking.is_overtime:
            continue
        for day in shared:
            hours_of[booking.member_id][day][booking.project_id] += booking.hours_per_day
    projects = project_descriptions({b.project_id for found in bookings_of.values() for b in found}, project_id)
    absences_of = absences_by_member(slug, start, end, member_ids)

    result = {}
    for member_id in member_ids:
        conflicts = []
        is_over_limit = False
        # Nobody has working hours on days off
        least_free = daily_hours if days else ZERO
        absent = calendar.absent_hours(absences_of[member_id], start, end)
        for day in days:
            by_project = hours_of[member_id].get(day, {})
            taken_hours = sum(by_project.values(), ZERO)
            absent_hours = absent.get(day, ZERO)
            available_hours = daily_hours - absent_hours
            free_hours = max(available_hours - taken_hours, ZERO)
            least_free = min(least_free, free_hours)
            if requested <= free_hours:
                continue
            is_over_limit = is_over_limit or requested > daily_hours - taken_hours
            conflicts.append(
                {
                    "date": day.isoformat(),
                    "taken_hours": float(taken_hours),
                    "available_hours": float(available_hours),
                    "absent_hours": float(absent_hours),
                    "free_hours": float(free_hours),
                    "requested_hours": float(requested),
                    "taken_by": [
                        {**projects[taking_id], "hours": float(hours)} for taking_id, hours in by_project.items()
                    ],
                }
            )
        result[member_id] = {
            "is_available": not conflicts,
            "is_over_limit": is_over_limit,
            "free_hours_min": float(least_free),
            "conflict_count": len(conflicts),
            "conflicts": conflicts[:MAX_CONFLICT_DAYS],
            "taken": [
                {
                    **projects[booking.project_id],
                    "start_date": booking.start_date.isoformat(),
                    "end_date": booking.end_date.isoformat(),
                    "weekdays": booking.weekdays,
                    "hours_per_day": float(booking.hours_per_day),
                    "is_overtime": booking.is_overtime,
                }
                for booking in bookings_of[member_id]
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


def is_more_than_a_day(slug, pattern, calendar, exclude=None):
    """Whether a person would have more than 24 hours on a day with a booking, ordinary hours and overtime together"""
    start, end = pattern["start_date"], pattern["end_date"]
    others = in_range(taken_bookings(slug), start, end).filter(member_id=pattern["member_id"]).exclude(id=exclude)
    hours = defaultdict(Decimal)
    for booking in others:
        for day in days_in_range(booking, start, end, calendar):
            hours[day] += booking.hours_per_day
    days = calendar.counted_days(start, end, pattern["weekdays"], pattern["is_overtime"])
    return any(hours[day] + pattern["hours_per_day"] > HOURS_OF_A_DAY for day in days)


def absence_collisions(slug, absence):
    """What is planned for the person on the days of a saved absence for which too few hours are left"""
    start, end, member_id = absence.start_date, absence.end_date, absence.member_id
    calendar = load_calendar(slug, start, end)
    affected = calendar.absent_hours([absence], start, end)
    # Together with the other absences on these days
    absent = calendar.absent_hours(absences(slug, start, end).filter(member_id=member_id), start, end)
    planned = in_range(taken_bookings(slug), start, end).filter(member_id=member_id, is_overtime=False)
    hours_of, names = defaultdict(lambda: defaultdict(Decimal)), {}
    for booking in planned.select_related("project"):
        names[booking.project_id] = booking.project.name
        for day in days_in_range(booking, start, end, calendar):
            if day in affected:
                hours_of[day][booking.project_id] += booking.hours_per_day
    collisions = [
        {
            "date": day.isoformat(),
            "absent_hours": float(absent[day]),
            "project_name": names[project_id],
            "hours": float(hours),
        }
        for day in sorted(hours_of)
        if sum(hours_of[day].values()) > calendar.daily_hours - absent[day]
        for project_id, hours in sorted(hours_of[day].items(), key=lambda item: (names[item[0]], str(item[0])))
    ]
    return collisions[:MAX_CONFLICT_DAYS]
