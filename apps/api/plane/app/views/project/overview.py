# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from collections import defaultdict
from decimal import Decimal

# Django imports
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, Right, allow_permission, has_right
from plane.db.models import (
    GitlabIssueSync,
    Issue,
    Project,
    ProjectMember,
    ProjectNetwork,
    StateGroup,
    WorkspaceMember,
)
from plane.utils.directory_groups import is_managed_by_directory
from plane.utils.resource_planning import days_in_range, in_range, open_bookings, project_leads, taken_bookings
from plane.utils.work_calendar import load_calendar
from plane.utils.work_item_conditions import by_due_date, overview_kinds, week_of, work_item_row
from ..base import BaseAPIView

MAX_ITEMS = 100


def overview_projects(slug, user):
    """The projects whose numbers the user may see: all of the workspace, or their own.

    Says nothing about users who may not see the overview at all.
    """
    projects = Project.objects.filter(workspace__slug=slug, archived_at__isnull=True)
    if has_right(user, slug, Right.PROJECTS_OVERVIEW):
        return projects
    return projects.filter(
        Exists(
            ProjectMember.objects.filter(
                project_id=OuterRef("id"), member=user, is_active=True, role__gte=ROLE.MEMBER.value
            )
        )
    )


def work_item_counts(project_ids, today):
    """The numbers of work items by project id, without projects that have none"""
    rows = (
        Issue.issue_objects.filter(project_id__in=project_ids)
        .values("project_id")
        .annotate(
            total=Count("id", filter=~Q(state__group=StateGroup.CANCELLED.value)),
            completed=Count("id", filter=Q(state__group=StateGroup.COMPLETED.value)),
            **{kind: Count("id", filter=condition) for kind, condition in overview_kinds(today).items()},
        )
    )
    return {row.pop("project_id"): row for row in rows}


def planned_hours(queryset, project_ids, start, end, calendar):
    """The hours of the bookings from start to end, ordinary ones and overtime, by project id"""
    hours = defaultdict(Decimal)
    for booking in in_range(queryset, start, end).filter(project_id__in=project_ids):
        hours[booking.project_id] += booking.hours_per_day * len(days_in_range(booking, start, end, calendar))
    return hours


class WorkspaceProjectsOverviewEndpoint(BaseAPIView):
    """The state of each project in numbers, without anything of its content"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        # In the timezone of the user, which TimezoneMixin has activated
        today = timezone.localdate()
        week_start, week_end = week_of(today)

        projects = list(
            overview_projects(slug, request.user)
            .annotate(
                is_member=Exists(
                    ProjectMember.objects.filter(project_id=OuterRef("id"), member=request.user, is_active=True)
                ),
                is_managed=is_managed_by_directory("id"),
            )
            .select_related("project_lead__avatar_asset")
            .order_by("name")
        )
        project_ids = [project.id for project in projects]
        may_join_private = has_right(request.user, slug, Right.PROJECTS_JOIN)
        leads = project_leads(projects)
        counts = work_item_counts(project_ids, today)
        no_work_items = {"total": 0, "completed": 0, **dict.fromkeys(overview_kinds(today), 0)}
        calendar = load_calendar(slug, week_start, week_end)
        week_hours = planned_hours(taken_bookings(slug), project_ids, week_start, week_end, calendar)
        week_open_hours = planned_hours(open_bookings(slug), project_ids, week_start, week_end, calendar)

        return Response(
            {
                "today": today.isoformat(),
                "week": {"start": week_start.isoformat(), "end": week_end.isoformat()},
                "projects": [
                    {
                        "id": str(project.id),
                        "name": project.name,
                        "identifier": project.identifier,
                        "logo_props": project.logo_props,
                        "is_member": project.is_member,
                        "can_join": not project.is_member
                        and not project.is_managed
                        and (may_join_private or project.network == ProjectNetwork.PUBLIC.value),
                        "leads": [
                            {"id": str(user.id), "display_name": user.display_name, "avatar_url": user.avatar_url}
                            for user in leads[project.id]
                        ],
                        **counts.get(project.id, no_work_items),
                        "week_hours": float(week_hours[project.id]),
                        "week_open_hours": float(week_open_hours[project.id]),
                    }
                    for project in projects
                ],
            },
            status=status.HTTP_200_OK,
        )


class ProjectOverviewItemsEndpoint(BaseAPIView):
    """
    The work items behind a number of the overview, for exactly those who see the number. They need not be in the
    project, so they get what work_item_row has and nothing else.
    """

    def get(self, request, slug, project_id):
        # The same people as above, but nobody else learns whether there is such a project
        may_open_overview = WorkspaceMember.objects.filter(
            workspace__slug=slug, member=request.user, role__gte=ROLE.MEMBER.value, is_active=True
        ).exists()
        project = overview_projects(slug, request.user).filter(id=project_id).first() if may_open_overview else None
        if project is None:
            return Response({"error": "The required object does not exist."}, status=status.HTTP_404_NOT_FOUND)

        kind = request.query_params.get("kind")
        kinds = overview_kinds(timezone.localdate())
        if kind not in kinds:
            return Response({"error": f"kind must be one of {', '.join(kinds)}"}, status=status.HTTP_400_BAD_REQUEST)

        work_items = Issue.issue_objects.filter(kinds[kind], project_id=project.id)
        rows = [work_item_row(work_item) for work_item in by_due_date(work_items)[:MAX_ITEMS]]
        self.hide_confidential_titles(project, rows)
        return Response({"kind": kind, "total": work_items.count(), "items": rows}, status=status.HTTP_200_OK)

    def hide_confidential_titles(self, project, rows):
        """GitLab shows the title of a confidential issue to few people, so who is not in the project gets its number"""
        if ProjectMember.objects.filter(project=project, member=self.request.user, is_active=True).exists():
            return
        confidential = GitlabIssueSync.objects.filter(
            project=project, is_confidential=True, issue_id__in=[row["id"] for row in rows]
        )
        hidden = {str(issue_id) for issue_id in confidential.values_list("issue_id", flat=True)}
        for row in rows:
            if row["id"] in hidden:
                row["name"] = f"{project.identifier}-{row['sequence_id']}"
