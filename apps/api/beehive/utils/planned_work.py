# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The one place that decides when work items take whose time.

A work item with hours, a start and a due date is spread evenly over the days that count between them, and its hours are
split among its assignees. Without an assignee it is an open position. A person can be booked for a project and have
work items in it. That is the same time seen twice, so of the two the larger one counts, see ``counted_hours``.
"""

# Python imports
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import ClassVar, NamedTuple
from zoneinfo import ZoneInfo

# Django imports
from django.db.models import Exists, F, OuterRef, Prefetch, Q
from django.utils import timezone

# Module imports
from beehive.db.models import Issue, IssueAssignee, ProjectMember, StateGroup, WorkspaceMember
from beehive.utils.work_calendar import ZERO, load_calendar
from beehive.utils.work_item_conditions import confidential_to, is_open, is_unassigned

EVERY_DAY = [1, 2, 3, 4, 5, 6, 7]
MAX_UNSCHEDULED = 100


def as_number(hours):
    """For answers. Until then nothing is rounded."""
    return float(Decimal(hours).quantize(Decimal("0.01"), ROUND_HALF_UP))


@dataclass(frozen=True)
class PlannedWork:
    """What a work item takes of one assignee, or of nobody yet. It has what a ResourceBooking has."""

    issue: Issue
    member_id: object
    # Null without a member, as with bookings
    is_member_active: bool | None
    start_date: date
    # Not after the day on which it was completed
    end_date: date
    # The whole share of this person, also if it was completed early
    hours: Decimal
    hours_per_day: Decimal
    weekdays: ClassVar[list[int]] = EVERY_DAY

    @property
    def project_id(self):
        return self.issue.project_id

    @property
    def is_overtime(self):
        return self.issue.is_overtime

    @property
    def is_completed(self):
        return _is_completed(self.issue)


def _is_completed(issue):
    return issue.state is not None and issue.state.group == StateGroup.COMPLETED.value


def split_hours(hours, assignee_ids, shares):
    """The hours of each assignee. shares are weights, and count if they name exactly the assignees."""
    if not assignee_ids:
        return {}
    if set(shares) == {str(assignee_id) for assignee_id in assignee_ids}:
        weights = {assignee_id: Decimal(str(shares[str(assignee_id)])) for assignee_id in assignee_ids}
    else:
        weights = dict.fromkeys(assignee_ids, Decimal(1))
    total = sum(weights.values())
    return {assignee_id: hours * weight / total for assignee_id, weight in weights.items()}


def _work_items(slug):
    """Those that could take time: not archived, in triage, a draft, deleted or cancelled"""
    return Issue.issue_objects.filter(workspace__slug=slug, project__deleted_at__isnull=True).exclude(
        state__group=StateGroup.CANCELLED.value
    )


def _schedule(issue, calendar):
    """The PlannedWork of a work item, one for each assignee"""
    days = calendar.count_days(issue.start_date, issue.target_date, issue.is_overtime)
    if not days:
        return []
    end = issue.target_date
    if _is_completed(issue) and issue.completed_at:
        # In the timezone of the workspace, so that everybody finds the same days free
        end = min(end, timezone.localtime(issue.completed_at, ZoneInfo(issue.workspace.timezone)).date())
    if end < issue.start_date:
        return []

    is_active = {row.assignee_id: row.is_member_active for row in issue.issue_assignee.all()}
    hours_of = split_hours(issue.estimated_hours, list(is_active), issue.hour_shares) or {None: issue.estimated_hours}
    return [
        PlannedWork(issue, member_id, is_active.get(member_id), issue.start_date, end, hours, hours / days)
        for member_id, hours in hours_of.items()
    ]


def planned_work(slug, start=None, end=None, project_ids=None, member_ids=None, assigned=None):
    """All that is scheduled and touches the range, of anybody or only of these members, or only what is open"""
    work_items = _work_items(slug).filter(
        estimated_hours__isnull=False, start_date__isnull=False, target_date__gte=F("start_date")
    )
    if start:
        work_items = work_items.filter(target_date__gte=start)
    if end:
        work_items = work_items.filter(start_date__lte=end)
    if project_ids is not None:
        work_items = work_items.filter(project_id__in=project_ids)
    if member_ids is not None:
        theirs = IssueAssignee.objects.filter(issue_id=OuterRef("pk"), assignee_id__in=member_ids)
        work_items = work_items.filter(Exists(theirs))
    if assigned is not None:
        work_items = work_items.filter(~is_unassigned() if assigned else is_unassigned())

    project_member = ProjectMember.objects.filter(
        project_id=OuterRef("project_id"), member_id=OuterRef("assignee_id"), is_active=True
    )
    workspace_member = WorkspaceMember.objects.filter(
        workspace_id=OuterRef("workspace_id"), member_id=OuterRef("assignee_id"), is_active=True
    )
    assignees = IssueAssignee.objects.annotate(
        is_member_active=Exists(project_member) & Exists(workspace_member)
    ).order_by("created_at", "id")
    work_items = (
        work_items.select_related("state", "project", "workspace")
        .only(
            "sequence_id",
            "name",
            "start_date",
            "target_date",
            "completed_at",
            "estimated_hours",
            "is_overtime",
            "wanted_role",
            "hour_shares",
            "state__group",
            "project__name",
            "project__identifier",
            "workspace__timezone",
        )
        .prefetch_related(Prefetch("issue_assignee", queryset=assignees))
        .order_by("start_date", "project_id", "sequence_id")
    )
    # Work items can reach far out of the range, and all their days count
    calendar = load_calendar(slug)
    return [
        work
        for issue in work_items
        for work in _schedule(issue, calendar)
        if (start is None or work.end_date >= start) and (member_ids is None or work.member_id in member_ids)
    ]


def taken_work(slug, start=None, end=None, project_ids=None, member_ids=None):
    """What takes somebody's time, as taken_bookings"""
    return [
        work for work in planned_work(slug, start, end, project_ids, member_ids, assigned=True) if work.is_member_active
    ]


def open_work(slug, start=None, end=None, project_ids=None):
    """What nobody is assigned to yet, as open_bookings"""
    return planned_work(slug, start, end, project_ids, assigned=False)


def unscheduled_work(slug, project_id):
    """The open work items of a project that take no time although they seem meant to"""
    work_items = _work_items(slug).filter(is_open(), project_id=project_id)
    dated = Q(start_date__isnull=False, target_date__isnull=False)
    with_hours = Q(estimated_hours__isnull=False)
    calendar = load_calendar(slug)
    days_off = [
        issue_id
        for issue_id, start, end, is_overtime in work_items.filter(with_hours & dated).values_list(
            "id", "start_date", "target_date", "is_overtime"
        )
        if not calendar.count_days(start, end, is_overtime)
    ]
    return (
        work_items.filter((with_hours & ~dated) | (~with_hours & dated & ~is_unassigned()) | Q(id__in=days_off))
        .only("sequence_id", "name", "estimated_hours", "start_date", "target_date", "wanted_role")
        .prefetch_related(Prefetch("issue_assignee", queryset=IssueAssignee.objects.order_by("created_at", "id")))
        .order_by(F("target_date").asc(nulls_last=True), "sequence_id")
    )


def unscheduled_reason(issue):
    if issue.estimated_hours is None:
        return "no_hours"
    has_dates = issue.start_date and issue.target_date and issue.start_date <= issue.target_date
    return "days_off" if has_dates else "no_dates"


class CountedHours(NamedTuple):
    """Hours by (member id or None, day, project id)"""

    ordinary: dict
    overtime: dict


def _sum_by_day(planned, start, end, calendar):
    sums = CountedHours(defaultdict(Decimal), defaultdict(Decimal))
    for one in planned:
        hours = sums.overtime if one.is_overtime else sums.ordinary
        first, last = max(one.start_date, start), min(one.end_date, end)
        for day in calendar.counted_days(first, last, one.weekdays, one.is_overtime):
            hours[one.member_id, day, one.project_id] += one.hours_per_day
    return sums


def _larger(some, others):
    return {key: max(some.get(key, ZERO), others.get(key, ZERO)) for key in {**some, **others}}


def counted_hours(booked, work, start, end, calendar):
    """What bookings and work items take from start to end.

    For a person, project and day the larger of the two sums counts, never both: the work items are what the person was
    booked for. Ordinary hours and overtime are compared separately, and what is open in the same way.
    """
    booked, work = (_sum_by_day(planned, start, end, calendar) for planned in (booked, work))
    return CountedHours(_larger(booked.ordinary, work.ordinary), _larger(booked.overtime, work.overtime))


def by_member_and_day(hours):
    """hours[member id][day][project id], with nothing for who has none"""
    nested = defaultdict(lambda: defaultdict(dict))
    for (member_id, day, project_id), value in hours.items():
        nested[member_id][day][project_id] = value
    return nested


def planned_work_rows(user, planned, shown_ids=None):
    """What to tell the user. Of projects that are not among shown_ids only when somebody is busy, and how much."""

    def is_other(work):
        return shown_ids is not None and work.project_id not in shown_ids

    numbers_only = confidential_to(user, {work.issue.id for work in planned if not is_other(work)})
    rows = []
    for work in planned:
        issue = work.issue
        row = {
            "id": str(issue.id),
            "project_id": str(work.project_id),
            "sequence_id": issue.sequence_id,
            "name": issue.name,
            "member_id": str(work.member_id) if work.member_id else None,
            "wanted_role": issue.wanted_role,
            "start_date": work.start_date.isoformat(),
            "end_date": work.end_date.isoformat(),
            "weekdays": work.weekdays,
            "hours_per_day": as_number(work.hours_per_day),
            "hours": as_number(work.hours),
            "is_overtime": work.is_overtime,
            "is_completed": work.is_completed,
            "is_member_active": work.is_member_active,
            "is_other": is_other(work),
        }
        if row["is_other"]:
            row.update(id="", sequence_id=0, name="", wanted_role="", is_completed=False)
        elif row["id"] in numbers_only:
            row["name"] = f"{issue.project.identifier}-{issue.sequence_id}"
        rows.append(row)
    return rows
