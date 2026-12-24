# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

# Django imports
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, Right, allow_permission, has_right
from plane.db.models import Issue, Project, ProjectMember, ProjectNetwork, StateGroup
from plane.utils.directory_groups import is_managed_by_directory
from plane.utils.resource_planning import days_in_range, in_range, open_bookings, project_leads, taken_bookings
from ..base import BaseAPIView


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


def work_item_counts(project_ids, today, week_end):
    """The numbers of work items by project id, without projects that have none"""
    is_done = Q(state__group__in=[StateGroup.COMPLETED.value, StateGroup.CANCELLED.value])
    rows = (
        Issue.issue_objects.filter(project_id__in=project_ids)
        .values("project_id")
        .annotate(
            total=Count("id", filter=~Q(state__group=StateGroup.CANCELLED.value)),
            completed=Count("id", filter=Q(state__group=StateGroup.COMPLETED.value)),
            in_progress=Count("id", filter=Q(state__group=StateGroup.STARTED.value)),
            overdue=Count("id", filter=~is_done & Q(target_date__lt=today)),
            due_this_week=Count("id", filter=~is_done & Q(target_date__range=(today, week_end))),
        )
    )
    return {row.pop("project_id"): row for row in rows}


def planned_hours(queryset, project_ids, start, end):
    """The hours of the bookings from start to end, by project id"""
    hours = defaultdict(Decimal)
    for booking in in_range(queryset, start, end).filter(project_id__in=project_ids):
        hours[booking.project_id] += booking.hours_per_day * len(days_in_range(booking, start, end))
    return hours


class WorkspaceProjectsOverviewEndpoint(BaseAPIView):
    """The state of each project in numbers, without anything of its content"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        # In the timezone of the user, which TimezoneMixin has activated
        today = timezone.localdate()
        week_start = today - timedelta(days=today.weekday())
        week_end = week_start + timedelta(days=6)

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
        counts = work_item_counts(project_ids, today, week_end)
        no_work_items = {"total": 0, "completed": 0, "in_progress": 0, "overdue": 0, "due_this_week": 0}
        week_hours = planned_hours(taken_bookings(slug), project_ids, week_start, week_end)
        week_open_hours = planned_hours(open_bookings(slug), project_ids, week_start, week_end)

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
