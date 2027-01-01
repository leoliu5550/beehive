# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
import random
import string

# Django imports
from django.core.exceptions import ValidationError
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from ..base import BaseAPIView
from beehive.app.permissions import ROLE, ProjectEntityPermission, allow_permission
from beehive.app.serializers import (
    EstimatePointSerializer,
    EstimatePointWriteSerializer,
    EstimateReadSerializer,
)
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.db.models import Estimate, EstimatePoint, Issue, Project
from beehive.utils.cache import invalidate_cache
from beehive.utils.estimate import NON_NUMERIC_ESTIMATE_ERROR, is_numeric_estimate


class EstimateValidationError(Exception):
    """Raised when an estimate or estimate-point mutation violates a business rule."""


class EstimateNotFoundError(Exception):
    """Raised when an estimate or estimate point cannot be found in scope."""


def generate_random_name(length=10):
    letters = string.ascii_lowercase
    return "".join(random.choice(letters) for _ in range(length))


def list_project_active_estimate_points(*, slug, project_id):
    project = Project.objects.get(workspace__slug=slug, pk=project_id)
    if project.estimate_id is None:
        return []
    return EstimatePoint.objects.filter(
        estimate_id=project.estimate_id,
        project_id=project_id,
        workspace__slug=slug,
    )


def list_project_estimates(*, slug, project_id):
    return (
        Estimate.objects.filter(workspace__slug=slug, project_id=project_id)
        .prefetch_related("points")
        .select_related("workspace", "project")
    )


def get_project_estimate(*, slug, project_id, estimate_id):
    return Estimate.objects.get(pk=estimate_id, workspace__slug=slug, project_id=project_id)


def create_estimate_with_points(*, project_id, user, name, estimate_type, last_used, points_data):
    estimate = Estimate.objects.create(
        name=name,
        project_id=project_id,
        last_used=last_used,
        type=estimate_type,
    )
    EstimatePoint.objects.bulk_create(
        [
            EstimatePoint(
                estimate=estimate,
                key=point.get("key", 0),
                value=point.get("value", ""),
                description=point.get("description", ""),
                project_id=project_id,
                workspace_id=estimate.workspace_id,
                created_by=user,
                updated_by=user,
            )
            for point in points_data
        ],
        batch_size=10,
        ignore_conflicts=True,
    )
    return estimate


def update_estimate_with_points(*, slug, project_id, estimate_id, estimate_payload, estimate_points_data):
    if not estimate_points_data:
        raise EstimateValidationError("Estimate points are required")

    estimate = get_project_estimate(slug=slug, project_id=project_id, estimate_id=estimate_id)

    if estimate_payload:
        estimate.name = estimate_payload.get("name", estimate.name)
        estimate.type = estimate_payload.get("type", estimate.type)

    # Every point of the estimate, not just the ones in the payload: a points estimate must end up all numeric
    estimate_points = list(
        EstimatePoint.objects.filter(
            workspace__slug=slug,
            project_id=project_id,
            estimate_id=estimate_id,
        )
    )

    updated_estimate_points = []
    for estimate_point in estimate_points:
        matching = [point for point in estimate_points_data if point.get("id") == str(estimate_point.id)]
        if matching:
            estimate_point.value = matching[0].get("value", estimate_point.value)
            estimate_point.key = matching[0].get("key", estimate_point.key)
            updated_estimate_points.append(estimate_point)

    # Nothing is saved before this check
    if estimate.type == "points" and not all(is_numeric_estimate(point.value) for point in estimate_points):
        raise EstimateValidationError(NON_NUMERIC_ESTIMATE_ERROR)

    if estimate_payload:
        estimate.save()
    EstimatePoint.objects.bulk_update(updated_estimate_points, ["key", "value"], batch_size=10)
    return estimate


def create_estimate_point(*, slug, project_id, estimate_id, key, value):
    if not key or not value:
        raise EstimateValidationError("Key and value are required")

    # Verify the estimate belongs to this workspace and project before creating a point
    estimate = Estimate.objects.filter(
        pk=estimate_id,
        workspace__slug=slug,
        project_id=project_id,
    ).first()
    if not estimate:
        raise EstimateNotFoundError("Estimate not found")

    if estimate.type == "points" and not is_numeric_estimate(value):
        raise EstimateValidationError(NON_NUMERIC_ESTIMATE_ERROR)

    return EstimatePoint.objects.create(
        estimate_id=estimate_id,
        project_id=project_id,
        key=key,
        value=value,
    )


def update_estimate_point(*, estimate_point, data):
    for field, value in data.items():
        setattr(estimate_point, field, value)
    estimate_point.save()
    return estimate_point


def delete_estimate_point(*, slug, project_id, estimate_id, estimate_point_id, new_estimate_id, actor_id):
    estimate_points = EstimatePoint.objects.filter(
        estimate_id=estimate_id, project_id=project_id, workspace__slug=slug
    )
    # Resolve both points within this estimate/project/workspace before anything is written
    old_estimate_point = estimate_points.filter(pk=estimate_point_id).first()
    if not old_estimate_point:
        raise EstimateNotFoundError("Estimate point not found")

    if new_estimate_id:
        try:
            replacement_exists = estimate_points.filter(pk=new_estimate_id).exclude(pk=old_estimate_point.pk).exists()
        except ValidationError:  # not a UUID
            replacement_exists = False
        if not replacement_exists:
            raise EstimateValidationError("Replacement estimate point not found")

    # Record activity and update affected issues
    issues_qs = Issue.objects.filter(
        project_id=project_id,
        workspace__slug=slug,
        estimate_point_id=estimate_point_id,
    )
    issues = list(issues_qs)
    target_value = str(new_estimate_id) if new_estimate_id else None
    for issue in issues:
        issue_activity.delay(
            type="issue.activity.updated",
            requested_data=json.dumps({"estimate_point": target_value}),
            actor_id=str(actor_id),
            issue_id=issue.id,
            project_id=str(project_id),
            current_instance=json.dumps(
                {"estimate_point": str(issue.estimate_point_id) if issue.estimate_point_id else None}
            ),
            epoch=int(timezone.now().timestamp()),
        )
    if new_estimate_id and issues:
        issues_qs.update(estimate_point_id=new_estimate_id)

    # Rearrange the remaining estimate points
    updated_estimate_points = []
    for estimate_point in estimate_points:
        if estimate_point.key > old_estimate_point.key:
            estimate_point.key -= 1
            updated_estimate_points.append(estimate_point)

    EstimatePoint.objects.bulk_update(updated_estimate_points, ["key"], batch_size=10)
    old_estimate_point.delete()
    return updated_estimate_points


class ProjectEstimatePointEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        estimate_points = list_project_active_estimate_points(slug=slug, project_id=project_id)
        if not estimate_points:
            return Response([], status=status.HTTP_200_OK)
        return Response(EstimatePointSerializer(estimate_points, many=True).data, status=status.HTTP_200_OK)


class ProjectEstimatesEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]

    def get(self, request, slug, project_id):
        estimates = list_project_estimates(slug=slug, project_id=project_id)
        return Response(EstimateReadSerializer(estimates, many=True).data, status=status.HTTP_200_OK)

    @invalidate_cache(path="/api/workspaces/:slug/estimates/", url_params=True, user=False)
    def post(self, request, slug, project_id):
        estimate_payload = request.data.get("estimate")
        estimate_name = estimate_payload.get("name", generate_random_name())
        estimate_type = estimate_payload.get("type", "categories")
        last_used = estimate_payload.get("last_used", False)

        # Validate the points first so a rejected request leaves no estimate behind
        serializer = EstimatePointWriteSerializer(
            data=request.data.get("estimate_points"),
            many=True,
            context={"estimate_type": estimate_type},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        estimate = create_estimate_with_points(
            project_id=project_id,
            user=request.user,
            name=estimate_name,
            estimate_type=estimate_type,
            last_used=last_used,
            points_data=serializer.validated_data,
        )
        return Response(EstimateReadSerializer(estimate).data, status=status.HTTP_200_OK)


class ProjectEstimateDetailEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]

    def get(self, request, slug, project_id, estimate_id):
        estimate = get_project_estimate(slug=slug, project_id=project_id, estimate_id=estimate_id)
        return Response(EstimateReadSerializer(estimate).data, status=status.HTTP_200_OK)

    @invalidate_cache(path="/api/workspaces/:slug/estimates/", url_params=True, user=False)
    def patch(self, request, slug, project_id, estimate_id):
        try:
            estimate = update_estimate_with_points(
                slug=slug,
                project_id=project_id,
                estimate_id=estimate_id,
                estimate_payload=request.data.get("estimate"),
                estimate_points_data=request.data.get("estimate_points", []),
            )
        except EstimateValidationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(EstimateReadSerializer(estimate).data, status=status.HTTP_200_OK)

    @invalidate_cache(path="/api/workspaces/:slug/estimates/", url_params=True, user=False)
    def delete(self, request, slug, project_id, estimate_id):
        estimate = get_project_estimate(slug=slug, project_id=project_id, estimate_id=estimate_id)
        estimate.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EstimatePointsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, estimate_id):
        try:
            estimate_point = create_estimate_point(
                slug=slug,
                project_id=project_id,
                estimate_id=estimate_id,
                key=request.data.get("key"),
                value=request.data.get("value"),
            )
        except EstimateValidationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except EstimateNotFoundError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)

        return Response(EstimatePointSerializer(estimate_point).data, status=status.HTTP_200_OK)


class EstimatePointDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, estimate_id, estimate_point_id):
        estimate_point = EstimatePoint.objects.select_related("estimate").get(
            pk=estimate_point_id,
            estimate_id=estimate_id,
            project_id=project_id,
            workspace__slug=slug,
        )
        serializer = EstimatePointWriteSerializer(
            data=request.data,
            partial=True,
            context={"estimate_type": estimate_point.estimate.type},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        estimate_point = update_estimate_point(estimate_point=estimate_point, data=serializer.validated_data)
        return Response(EstimatePointSerializer(estimate_point).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, estimate_id, estimate_point_id):
        try:
            updated_estimate_points = delete_estimate_point(
                slug=slug,
                project_id=project_id,
                estimate_id=estimate_id,
                estimate_point_id=estimate_point_id,
                new_estimate_id=request.data.get("new_estimate_id", None),
                actor_id=request.user.id,
            )
        except EstimateNotFoundError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except EstimateValidationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            EstimatePointSerializer(updated_estimate_points, many=True).data,
            status=status.HTTP_200_OK,
        )
