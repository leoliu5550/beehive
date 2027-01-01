# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import uuid

# Third Party imports
from rest_framework import status
from rest_framework.response import Response

from beehive.app.permissions import allow_permission, ROLE
from beehive.app.serializers import ExporterHistorySerializer
from beehive.bgtasks.export_task import issue_export_task
from beehive.db.models import ExporterHistory, Project, Workspace
from beehive.utils.order_queryset import EXPORTER_HISTORY_ORDER_BY_ALLOWLIST, sanitize_order_by

# Module imports
from .. import BaseAPIView


def projects_to_export(user, slug, wanted):
    """Ids of the projects the user is in, of those wanted or, if it is empty, of all"""
    projects = Project.objects.filter(
        workspace__slug=slug,
        project_projectmember__member=user,
        project_projectmember__is_active=True,
        project_projectmember__deleted_at__isnull=True,
        archived_at__isnull=True,
    )
    if wanted:
        ids = set()
        for value in wanted if isinstance(wanted, list) else [wanted]:
            try:
                ids.add(uuid.UUID(str(value)))
            except ValueError:
                # Of no project
                continue
        projects = projects.filter(id__in=ids)
    return [str(project_id) for project_id in projects.order_by("name", "id").values_list("id", flat=True).distinct()]


class ExportIssuesEndpoint(BaseAPIView):
    model = ExporterHistory
    serializer_class = ExporterHistorySerializer

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        # Get the workspace
        workspace = Workspace.objects.get(slug=slug)

        provider = request.data.get("provider", False)
        multiple = request.data.get("multiple", False)

        if provider in ["csv", "xlsx", "json"]:
            project_ids = projects_to_export(request.user, slug, request.data.get("project"))
            if not project_ids:
                return Response(
                    {"code": "NO_PROJECTS", "error": "There is no project of yours to export"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            exporter = ExporterHistory.objects.create(
                workspace=workspace,
                project=project_ids,
                initiated_by=request.user,
                provider=provider,
                type="issue_exports",
            )

            issue_export_task.delay(
                provider=exporter.provider,
                workspace_id=workspace.id,
                project_ids=project_ids,
                token_id=exporter.token,
                multiple=multiple,
                slug=slug,
            )
            return Response(
                {"message": "Once the export is ready you will be able to download it"},
                status=status.HTTP_200_OK,
            )
        else:
            return Response(
                {"error": f"Provider '{provider}' not found."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        # Users see only the exports they initiated.
        exporter_history = ExporterHistory.objects.filter(
            workspace__slug=slug, type="issue_exports", initiated_by=request.user
        ).select_related("workspace", "initiated_by")

        if request.GET.get("per_page", False) and request.GET.get("cursor", False):
            return self.paginate(
                order_by=sanitize_order_by(
                    request.GET.get("order_by", "-created_at"), EXPORTER_HISTORY_ORDER_BY_ALLOWLIST, "-created_at"
                ),
                request=request,
                queryset=exporter_history,
                on_results=lambda exporter_history: ExporterHistorySerializer(exporter_history, many=True).data,
            )
        else:
            return Response(
                {"error": "per_page and cursor are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
