# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
import random
import string
from uuid import UUID

# Django imports
from django.core.exceptions import ValidationError
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from ..base import BaseAPIView
from beehive.app.permissions import ROLE, ProjectEntityPermission, allow_permission
from beehive.app.schemas import (
    UNSET,
    EstimateCreateInput,
    EstimateOutput,
    EstimatePointCreateInput,
    EstimatePointOutput,
    EstimatePointPatchItemInput,
    EstimatePointUpdateInput,
    EstimateUpdateInput,
)
from beehive.app.serializers import EstimatePointWriteSerializer
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.db.models import Estimate, EstimatePoint, Issue, Project, User
from beehive.utils.cache import invalidate_cache
from beehive.utils.estimate import NON_NUMERIC_ESTIMATE_ERROR, is_numeric_estimate


class EstimateValidationError(Exception):
    """Raised when an estimate or estimate-point mutation violates a business rule."""


class EstimateNotFoundError(Exception):
    """Raised when an estimate or estimate point cannot be found in scope."""


def generate_random_name(length: int = 10) -> str:
    letters = string.ascii_lowercase
    return "".join(random.choice(letters) for _ in range(length))


def list_project_active_estimate_points(*, slug: str, project_id: UUID) -> list[EstimatePointOutput]:
    project = Project.objects.get(workspace__slug=slug, pk=project_id)
    if project.estimate_id is None:
        return []
    points = EstimatePoint.objects.filter(
        estimate_id=project.estimate_id,
        project_id=project_id,
        workspace__slug=slug,
    )
    return [EstimatePointOutput.from_model(point) for point in points]


def list_project_estimates(*, slug: str, project_id: UUID) -> list[EstimateOutput]:
    estimates = (
        Estimate.objects.filter(workspace__slug=slug, project_id=project_id)
        .prefetch_related("points")
        .select_related("workspace", "project")
    )
    return [EstimateOutput.from_model(estimate) for estimate in estimates]


def get_project_estimate(*, slug: str, project_id: UUID, estimate_id: UUID) -> Estimate:
    return Estimate.objects.prefetch_related("points").get(pk=estimate_id, workspace__slug=slug, project_id=project_id)


def create_estimate_with_points(
    *, project_id: UUID, user: User, payload: EstimateCreateInput
) -> EstimateOutput:
    estimate = Estimate.objects.create(
        name=payload.name,
        project_id=project_id,
        last_used=payload.last_used,
        type=payload.estimate_type,
    )
    EstimatePoint.objects.bulk_create(
        [
            EstimatePoint(
                estimate=estimate,
                key=point.key,
                value=point.value,
                description=point.description,
                project_id=project_id,
                workspace_id=estimate.workspace_id,
                created_by=user,
                updated_by=user,
            )
            for point in payload.points
        ],
        batch_size=10,
        ignore_conflicts=True,
    )
    return EstimateOutput.from_model(estimate)


def update_estimate_with_points(
    *, slug: str, project_id: UUID, estimate_id: UUID, payload: EstimateUpdateInput
) -> EstimateOutput:
    if not payload.points:
        raise EstimateValidationError("Estimate points are required")

    estimate = get_project_estimate(slug=slug, project_id=project_id, estimate_id=estimate_id)

    if payload.name is not UNSET:
        estimate.name = payload.name
    if payload.estimate_type is not UNSET:
        estimate.type = payload.estimate_type

    # Every point of the estimate, not just the ones in the payload: a points estimate must end up all numeric
    estimate_points = list(
        EstimatePoint.objects.filter(
            workspace__slug=slug,
            project_id=project_id,
            estimate_id=estimate_id,
        )
    )

    patch_by_id = {point.id: point for point in payload.points if point.id is not None}
    updated_estimate_points: list[EstimatePoint] = []
    for estimate_point in estimate_points:
        patch_item = patch_by_id.get(str(estimate_point.id))
        if patch_item is not None:
            if patch_item.value is not UNSET:
                estimate_point.value = patch_item.value
            if patch_item.key is not UNSET:
                estimate_point.key = patch_item.key
            updated_estimate_points.append(estimate_point)

    # Nothing is saved before this check
    if estimate.type == "points" and not all(is_numeric_estimate(point.value) for point in estimate_points):
        raise EstimateValidationError(NON_NUMERIC_ESTIMATE_ERROR)

    if payload.has_estimate_payload:
        estimate.save()
    EstimatePoint.objects.bulk_update(updated_estimate_points, ["key", "value"], batch_size=10)
    estimate = get_project_estimate(slug=slug, project_id=project_id, estimate_id=estimate_id)
    return EstimateOutput.from_model(estimate)


def create_estimate_point(
    *, slug: str, project_id: UUID, estimate_id: UUID, payload: EstimatePointCreateInput
) -> EstimatePointOutput:
    if not payload.key or not payload.value:
        raise EstimateValidationError("Key and value are required")

    # Verify the estimate belongs to this workspace and project before creating a point
    estimate = Estimate.objects.filter(
        pk=estimate_id,
        workspace__slug=slug,
        project_id=project_id,
    ).first()
    if not estimate:
        raise EstimateNotFoundError("Estimate not found")

    if estimate.type == "points" and not is_numeric_estimate(payload.value):
        raise EstimateValidationError(NON_NUMERIC_ESTIMATE_ERROR)

    estimate_point = EstimatePoint.objects.create(
        estimate_id=estimate_id,
        project_id=project_id,
        key=payload.key,
        value=payload.value,
    )
    return EstimatePointOutput.from_model(estimate_point)


def update_estimate_point(
    *, estimate_point: EstimatePoint, payload: EstimatePointUpdateInput
) -> EstimatePointOutput:
    for field, value in payload.provided_fields().items():
        setattr(estimate_point, field, value)
    estimate_point.save()
    return EstimatePointOutput.from_model(estimate_point)


def delete_estimate_point(
    *,
    slug: str,
    project_id: UUID,
    estimate_id: UUID,
    estimate_point_id: str,
    new_estimate_id: object,
    actor_id: UUID,
) -> list[EstimatePointOutput]:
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
    updated_estimate_points: list[EstimatePoint] = []
    for estimate_point in estimate_points:
        if estimate_point.key > old_estimate_point.key:
            estimate_point.key -= 1
            updated_estimate_points.append(estimate_point)

    EstimatePoint.objects.bulk_update(updated_estimate_points, ["key"], batch_size=10)
    old_estimate_point.delete()
    return [EstimatePointOutput.from_model(point) for point in updated_estimate_points]


class ProjectEstimatePointEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        outputs = list_project_active_estimate_points(slug=slug, project_id=project_id)
        return Response([item.to_dict() for item in outputs], status=status.HTTP_200_OK)


class ProjectEstimatesEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]

    def get(self, request, slug, project_id):
        outputs = list_project_estimates(slug=slug, project_id=project_id)
        return Response([item.to_dict() for item in outputs], status=status.HTTP_200_OK)

    @invalidate_cache(path="/api/workspaces/:slug/estimates/", url_params=True, user=False)
    def post(self, request, slug, project_id):
        estimate_raw = request.data.get("estimate")
        estimate_type = estimate_raw.get("type", "categories")

        # Validate the points first so a rejected request leaves no estimate behind
        serializer = EstimatePointWriteSerializer(
            data=request.data.get("estimate_points"),
            many=True,
            context={"estimate_type": estimate_type},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        payload = EstimateCreateInput(
            name=estimate_raw.get("name", generate_random_name()),
            estimate_type=estimate_type,
            last_used=estimate_raw.get("last_used", False),
            points=EstimatePointWriteSerializer.to_create_inputs(serializer.validated_data),
        )
        output = create_estimate_with_points(project_id=project_id, user=request.user, payload=payload)
        return Response(output.to_dict(), status=status.HTTP_200_OK)


class ProjectEstimateDetailEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]

    def get(self, request, slug, project_id, estimate_id):
        estimate = get_project_estimate(slug=slug, project_id=project_id, estimate_id=estimate_id)
        return Response(EstimateOutput.from_model(estimate).to_dict(), status=status.HTTP_200_OK)

    @invalidate_cache(path="/api/workspaces/:slug/estimates/", url_params=True, user=False)
    def patch(self, request, slug, project_id, estimate_id):
        estimate_raw = request.data.get("estimate")
        points_raw = request.data.get("estimate_points", [])
        payload = EstimateUpdateInput(
            name=estimate_raw["name"] if estimate_raw and "name" in estimate_raw else UNSET,
            estimate_type=estimate_raw["type"] if estimate_raw and "type" in estimate_raw else UNSET,
            has_estimate_payload=bool(estimate_raw),
            points=[
                EstimatePointPatchItemInput(
                    id=point.get("id"),
                    key=point["key"] if "key" in point else UNSET,
                    value=point["value"] if "value" in point else UNSET,
                )
                for point in points_raw
            ],
        )
        try:
            output = update_estimate_with_points(
                slug=slug,
                project_id=project_id,
                estimate_id=estimate_id,
                payload=payload,
            )
        except EstimateValidationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(output.to_dict(), status=status.HTTP_200_OK)

    @invalidate_cache(path="/api/workspaces/:slug/estimates/", url_params=True, user=False)
    def delete(self, request, slug, project_id, estimate_id):
        estimate = get_project_estimate(slug=slug, project_id=project_id, estimate_id=estimate_id)
        estimate.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EstimatePointsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, estimate_id):
        payload = EstimatePointCreateInput(
            key=request.data.get("key") or 0,
            value=request.data.get("value") or "",
        )
        try:
            output = create_estimate_point(
                slug=slug,
                project_id=project_id,
                estimate_id=estimate_id,
                payload=payload,
            )
        except EstimateValidationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except EstimateNotFoundError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)

        return Response(output.to_dict(), status=status.HTTP_200_OK)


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

        output = update_estimate_point(estimate_point=estimate_point, payload=serializer.to_update_input())
        return Response(output.to_dict(), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, estimate_id, estimate_point_id):
        try:
            outputs = delete_estimate_point(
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

        return Response([item.to_dict() for item in outputs], status=status.HTTP_200_OK)
