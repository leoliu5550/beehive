# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.http import HttpResponse
from django.utils.http import content_disposition_header

# Third party imports
from rest_framework import serializers, status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

# Module imports
from beehive.app.permissions import ROLE, allow_permission
from beehive.db.models import Project
from beehive.utils.host import base_host
from beehive.utils.issue_excel_import import (
    MAX_FILE_SIZE,
    IssueExcelImportError,
    build_issue_import_template,
    bulk_create_imported_issues,
    parse_issue_excel,
)
from beehive.utils.path_validator import sanitize_filename
from ..base import BaseAPIView

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class IssueImportTemplateEndpoint(BaseAPIView):
    """Download an Excel template pre-populated with this project's reference lists."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="PROJECT")
    def get(self, request, slug, project_id):
        project = Project.objects.select_related("workspace").get(pk=project_id, workspace__slug=slug)
        content = build_issue_import_template(project)
        identifier = sanitize_filename(project.identifier or "project") or "project"
        filename = f"{identifier}-work-items-template.xlsx"

        response = HttpResponse(content, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = content_disposition_header(as_attachment=True, filename=filename)
        return response


class IssueImportEndpoint(BaseAPIView):
    """Validate (dry_run=true) or create (dry_run=false) work items from an Excel file."""

    parser_classes = [MultiPartParser]

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="PROJECT")
    def post(self, request, slug, project_id):
        try:
            is_dry_run = serializers.BooleanField().run_validation(request.data.get("dry_run", True))
        except serializers.ValidationError as exc:
            return Response(
                {"code": "INVALID_DRY_RUN", "error": f"dry_run: {exc.detail[0]}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        uploaded = request.FILES.get("file")
        if uploaded is None:
            return Response(
                {"code": "NO_FILE", "error": "Choose an Excel (.xlsx) file to import"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if uploaded.size > MAX_FILE_SIZE:
            return Response(
                {"code": "FILE_TOO_LARGE", "error": "The file can have at most 5 MB"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        project = Project.objects.select_related("workspace").get(pk=project_id, workspace__slug=slug)
        content = uploaded.read()

        try:
            parsed = parse_issue_excel(content, project)
        except IssueExcelImportError as exc:
            safe_error_messages = {
                "INVALID_FILE": "The uploaded file is invalid. Please use the provided template.",
                "INVALID_HEADERS": "The spreadsheet headers are invalid. Please use the provided template.",
                "INVALID_DATA": "Some rows contain invalid data. Please review and try again.",
            }
            return Response(
                {
                    "code": exc.code,
                    "error": safe_error_messages.get(
                        exc.code, "Unable to process the spreadsheet. Please review the file and try again."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        created_count = 0
        if not is_dry_run:
            if parsed.errors:
                return Response(
                    {
                        "code": "VALIDATION_ERRORS",
                        "error": "Fix the errors in the spreadsheet before importing",
                        "total": parsed.total,
                        "valid_count": len(parsed.rows),
                        "error_count": len(parsed.errors),
                        "items": [row.to_preview_dict() for row in parsed.rows],
                        "errors": [err.to_dict() for err in parsed.errors],
                        "created_count": 0,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            created = bulk_create_imported_issues(
                project,
                request.user,
                parsed.rows,
                origin=base_host(request=request, is_app=True),
            )
            created_count = len(created)

        return Response(
            {
                "total": parsed.total,
                "valid_count": len(parsed.rows),
                "error_count": len(parsed.errors),
                "items": [row.to_preview_dict() for row in parsed.rows],
                "errors": [err.to_dict() for err in parsed.errors],
                "created_count": created_count,
            },
            status=status.HTTP_201_CREATED if not is_dry_run else status.HTTP_200_OK,
        )
