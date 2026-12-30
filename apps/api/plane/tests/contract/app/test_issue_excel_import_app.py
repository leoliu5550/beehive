# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for project work item Excel template download and import endpoints."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    IssueLabel,
    IssueSequence,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)
from plane.utils.issue_excel_import import REFERENCE_SHEET_NAME, SHEET_NAME, TEMPLATE_COLUMNS

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx_upload(rows, headers=TEMPLATE_COLUMNS, filename="work-items.xlsx") -> SimpleUploadedFile:
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME
    ws.append(list(headers))
    for row in rows:
        ws.append(list(row))
    out = BytesIO()
    wb.save(out)
    return SimpleUploadedFile(filename, out.getvalue(), content_type=XLSX_MIME)


@pytest.fixture
def project_setup(db, workspace, create_user):
    project = Project.objects.create(name="Core", identifier="COR", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)

    todo = State.objects.create(
        name="Todo", group="unstarted", default=True, project=project, workspace=workspace
    )
    done = State.objects.create(
        name="Done", group="completed", default=False, project=project, workspace=workspace
    )
    label_bug = Label.objects.create(name="Bug", project=project, workspace=workspace)
    cycle = Cycle.objects.create(name="Sprint 1", owned_by=create_user, project=project, workspace=workspace)
    module = Module.objects.create(name="API", project=project, workspace=workspace)

    unique = uuid4().hex[:8]
    member = User.objects.create(email=f"member-{unique}@example.com", username=f"member_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
    ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=15)

    guest = User.objects.create(email=f"guest-{unique}@example.com", username=f"guest_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
    ProjectMember.objects.create(project=project, member=guest, workspace=workspace, role=5)

    return {
        "workspace": workspace,
        "project": project,
        "admin": create_user,
        "member": member,
        "guest": guest,
        "todo": todo,
        "done": done,
        "label_bug": label_bug,
        "cycle": cycle,
        "module": module,
    }


@pytest.mark.contract
@pytest.mark.django_db
class TestIssueExcelImportEndpoints:
    def test_download_template(self, session_client, project_setup):
        ws = project_setup["workspace"]
        project = project_setup["project"]

        resp = session_client.get(f"/api/workspaces/{ws.slug}/projects/{project.id}/issues/import/template/")
        assert resp.status_code == status.HTTP_200_OK
        assert XLSX_MIME in resp["Content-Type"]
        assert "COR-work-items-template.xlsx" in resp["Content-Disposition"]

        wb = load_workbook(BytesIO(resp.content))
        assert wb.sheetnames == [SHEET_NAME, REFERENCE_SHEET_NAME]
        assert tuple(cell.value for cell in wb[SHEET_NAME][1]) == TEMPLATE_COLUMNS
        wb.close()

    def test_guest_forbidden(self, project_setup):
        ws = project_setup["workspace"]
        project = project_setup["project"]

        guest_client = APIClient()
        guest_client.force_authenticate(user=project_setup["guest"])

        resp_tpl = guest_client.get(f"/api/workspaces/{ws.slug}/projects/{project.id}/issues/import/template/")
        assert resp_tpl.status_code == status.HTTP_403_FORBIDDEN

        upload = _xlsx_upload([["Task A"]])
        resp_imp = guest_client.post(
            f"/api/workspaces/{ws.slug}/projects/{project.id}/issues/import/",
            {"file": upload, "dry_run": "true"},
            format="multipart",
        )
        assert resp_imp.status_code == status.HTTP_403_FORBIDDEN

    def test_dry_run_preview_and_commit(self, session_client, project_setup):
        ws = project_setup["workspace"]
        project = project_setup["project"]
        member = project_setup["member"]
        url = f"/api/workspaces/{ws.slug}/projects/{project.id}/issues/import/"

        rows = [
            [
                "Implement import",
                "Details line 1\nDetails line 2",
                "Done",
                "high",
                "2026-06-01",
                "2026-06-03",
                member.email,
                "Bug",
                4.25,
                "Sprint 1",
                "API",
            ],
            [
                "Default state item",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ],
        ]

        # Dry run previews without saving
        resp_preview = session_client.post(
            url,
            {"file": _xlsx_upload(rows), "dry_run": "true"},
            format="multipart",
        )
        assert resp_preview.status_code == status.HTTP_200_OK, resp_preview.data
        assert resp_preview.data["total"] == 2
        assert resp_preview.data["valid_count"] == 2
        assert resp_preview.data["error_count"] == 0
        assert resp_preview.data["created_count"] == 0
        assert Issue.objects.filter(project=project).count() == 0

        # Actual import creates all items atomically
        resp_import = session_client.post(
            url,
            {"file": _xlsx_upload(rows), "dry_run": "false"},
            format="multipart",
        )
        assert resp_import.status_code == status.HTTP_201_CREATED, resp_import.data
        assert resp_import.data["created_count"] == 2

        created = list(Issue.objects.filter(project=project).order_by("sequence_id"))
        assert len(created) == 2
        assert [i.sequence_id for i in created] == [1, 2]
        assert list(
            IssueSequence.objects.filter(project=project).order_by("sequence").values_list("sequence", flat=True)
        ) == [1, 2]

        first, second = created
        assert first.name == "Implement import"
        assert first.state_id == project_setup["done"].id
        assert first.completed_at is not None
        assert first.priority == "high"
        assert first.start_date == date(2026, 6, 1)
        assert first.target_date == date(2026, 6, 3)
        assert first.estimated_hours == Decimal("4.25")
        assert IssueAssignee.objects.filter(issue=first, assignee=member).exists()
        assert IssueLabel.objects.filter(issue=first, label=project_setup["label_bug"]).exists()
        assert CycleIssue.objects.filter(issue=first, cycle=project_setup["cycle"]).exists()
        assert ModuleIssue.objects.filter(issue=first, module=project_setup["module"]).exists()

        assert second.name == "Default state item"
        assert second.state_id == project_setup["todo"].id
        assert second.completed_at is None
        assert second.priority == "none"

    def test_validation_errors_block_commit_and_prevent_cross_project_refs(self, session_client, project_setup):
        ws = project_setup["workspace"]
        project = project_setup["project"]

        # Create another project with its own label/state to verify isolation
        other_project = Project.objects.create(name="Other", identifier="OTH", workspace=ws)
        Label.objects.create(name="OtherLabel", project=other_project, workspace=ws)

        url = f"/api/workspaces/{ws.slug}/projects/{project.id}/issues/import/"
        rows = [
            ["Valid item"],
            ["Bad item", "", "", "", "", "", "", "OtherLabel"],
        ]

        resp_preview = session_client.post(
            url,
            {"file": _xlsx_upload(rows), "dry_run": "true"},
            format="multipart",
        )
        assert resp_preview.status_code == status.HTTP_200_OK
        assert resp_preview.data["valid_count"] == 1
        assert resp_preview.data["error_count"] == 1
        assert resp_preview.data["errors"][0]["code"] == "UNKNOWN_LABEL"

        resp_commit = session_client.post(
            url,
            {"file": _xlsx_upload(rows), "dry_run": "false"},
            format="multipart",
        )
        assert resp_commit.status_code == status.HTTP_400_BAD_REQUEST
        assert resp_commit.data["code"] == "VALIDATION_ERRORS"
        assert Issue.objects.filter(project=project).count() == 0
