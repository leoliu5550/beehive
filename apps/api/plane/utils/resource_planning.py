# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Who is planned for what, and whether they still have the time.

Conflicts and availability are shown to project members, who may learn which
project takes a person's time and who manages it, and nothing else of that
project: what is built for them here has no ids, titles or notes.
"""

# Python imports
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

# Django imports
from django.db.models import BooleanField, Case, Exists, OuterRef, Value, When

# Module imports
from plane.app.permissions.base import ROLE
from plane.db.models import Project, ProjectMember, ResourceBooking, WorkspaceMember

DAILY_LIMIT = 8
MAX_BOOKING_DAYS = 731
MAX_CONFLICT_DAYS = 31


def matching_days(start, end, weekdays):
    """The dates from start to end, both included, that are one of the ISO weekdays"""
    days = (start + timedelta(days=offset) for offset in range((end - start).days + 1))
    return [day for day in days if day.isoweekday() in weekdays]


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


def days_in_range(booking, start, end):
    """The days of a booking that are in the range"""
    return matching_days(max(booking.start_date, start), min(booking.end_date, end), booking.weekdays)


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


def availability(slug, project_id, member_ids, pattern, exclude=None):
    """For each member, what already takes their time on the days of the pattern.

    pattern has start_date, end_date, weekdays and hours_per_day. exclude is a
    booking of the project that is not counted, because it is being changed.
    """
    start, end = pattern["start_date"], pattern["end_date"]
    requested = pattern["hours_per_day"]
    days = matching_days(start, end, pattern["weekdays"])
    wanted = set(days)

    taken = in_range(taken_bookings(slug), start, end).filter(member_id__in=member_ids)
    if exclude:
        taken = taken.exclude(id=exclude, project_id=project_id)
    # A person's bookings, and their hours by day and project
    bookings_of = defaultdict(list)
    hours_of = defaultdict(lambda: defaultdict(lambda: defaultdict(Decimal)))
    for booking in taken:
        shared = [day for day in days_in_range(booking, start, end) if day in wanted]
        if not shared:
            continue
        bookings_of[booking.member_id].append(booking)
        for day in shared:
            hours_of[booking.member_id][day][booking.project_id] += booking.hours_per_day
    projects = project_descriptions({b.project_id for found in bookings_of.values() for b in found}, project_id)

    result = {}
    for member_id in member_ids:
        conflicts = []
        least_free = DAILY_LIMIT
        for day in days:
            by_project = hours_of[member_id].get(day, {})
            taken_hours = sum(by_project.values())
            free_hours = max(DAILY_LIMIT - taken_hours, 0)
            least_free = min(least_free, free_hours)
            if requested <= free_hours:
                continue
            conflicts.append(
                {
                    "date": day.isoformat(),
                    "taken_hours": float(taken_hours),
                    "free_hours": float(free_hours),
                    "requested_hours": float(requested),
                    "taken_by": [
                        {**projects[taking_id], "hours": float(hours)} for taking_id, hours in by_project.items()
                    ],
                }
            )
        result[member_id] = {
            "is_available": not conflicts,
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
                }
                for booking in bookings_of[member_id]
            ],
        }
    return result
