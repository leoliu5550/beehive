# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from datetime import timedelta

# Django imports
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from beehive.app.permissions import ROLE, allow_permission
from beehive.db.models import Issue, ProjectMember
from beehive.utils.work_item_conditions import (
    by_due_date,
    is_assigned_to,
    is_due,
    is_open,
    is_overdue,
    week_of,
    work_item_row,
)
from ..base import BaseAPIView

MAX_ITEMS = 20


def my_work_items(slug, user):
    """The open work items assigned to the user that they can open"""
    membership = ProjectMember.objects.filter(project_id=OuterRef("project_id"), member=user, is_active=True)
    sees_all = membership.filter(Q(role__gt=ROLE.GUEST.value) | Q(project__guest_view_all_features=True))
    return Issue.issue_objects.filter(
        Q(Exists(sees_all)) | Q(Exists(membership), created_by=user),
        is_open(),
        is_assigned_to(user),
        workspace__slug=slug,
        project__deleted_at__isnull=True,
    )


class WorkspaceMyWorkItemsEndpoint(BaseAPIView):
    """What is due for the user, over all of their projects"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        today = timezone.localdate()
        sunday = week_of(today)[1]
        parts = {
            "overdue": is_overdue(today),
            "today_items": is_due(today, today),
            "this_week": is_due(today + timedelta(days=1), sunday),
        }
        work_items = my_work_items(slug, request.user)
        totals = work_items.aggregate(**{key: Count("id", filter=condition) for key, condition in parts.items()})
        return Response(
            {
                "today": today.isoformat(),
                **{
                    key: {"total": totals[key], "items": self.rows(work_items.filter(condition))}
                    for key, condition in parts.items()
                },
            },
            status=status.HTTP_200_OK,
        )

    def rows(self, work_items):
        return [
            {
                **work_item_row(work_item),
                "project": {
                    "id": str(work_item.project_id),
                    "name": work_item.project.name,
                    "identifier": work_item.project.identifier,
                    "logo_props": work_item.project.logo_props,
                },
            }
            for work_item in by_due_date(work_items, with_project=True)[:MAX_ITEMS]
        ]
