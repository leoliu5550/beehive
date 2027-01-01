# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for project work item Excel template download and import endpoints."""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
import json
from uuid import uuid4
from zipfile import ZipFile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from rest_framework import status
from rest_framework.test import APIClient

from beehive.bgtasks.gitlab_sync_task import push_work_items_to_gitlab
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.bgtasks.issue_description_version_task import issue_description_version_task
from beehive.bgtasks.webhook_task import model_activity
from beehive.db.models import (
    Cycle,
    CycleIssue,
    GitlabConnection,
    GitlabIssueSwitch,
    GitlabProjectSync,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueDescriptionVersion,
    IssueLabel,
    IssueSequence,
    IssueSubscriber,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)
from beehive.utils.issue_excel_import import REFERENCE_SHEET_NAME, SHEET_NAME, TEMPLATE_COLUMNS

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


def _row(**values) -> list:
    """The cells of a row by their column, with underscores for the spaces"""
    return [values.get(column.replace(" ", "_")) for column in TEMPLATE_COLUMNS]


@pytest.fixture(autouse=True)
def _web_url(settings):
    settings.APP_BASE_URL = settings.WEB_URL = "http://testserver"


@pytest.fixture
def post_import(session_client, project_setup, django_capture_on_commit_callbacks):
    """Upload rows, and run what is to happen once the transaction has committed"""

    def post(rows, dry_run=False):
        url = f"/api/workspaces/{project_setup['workspace'].slug}/projects/{project_setup['project'].id}/issues/import/"
        with django_capture_on_commit_callbacks(execute=True):
            return session_client.post(
                url, {"file": _xlsx_upload(rows), "dry_run": str(dry_run).lower()}, format="multipart"
            )

    return post


@pytest.fixture
def queued(mocker):
    """The tasks that a successful import queues, by their name"""
    return {
        "activity": mocker.patch.object(issue_activity, "delay"),
        "webhook": mocker.patch.object(model_activity, "delay"),
        "description": mocker.patch.object(issue_description_version_task, "delay"),
    }


@pytest.fixture
def project_setup(db, workspace, create_user):
    project = Project.objects.create(name="Core", identifier="COR", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)

    todo = State.objects.create(name="Todo", group="unstarted", default=True, project=project, workspace=workspace)
    done = State.objects.create(name="Done", group="completed", default=False, project=project, workspace=workspace)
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
        assert resp_preview.data["errors"] == [
            {
                "row": 3,
                "column": "Labels",
                "code": "UNKNOWN_LABEL",
                "message": "Label not found in project: OtherLabel",
                "value": "OtherLabel",
            }
        ]

        resp_commit = session_client.post(
            url,
            {"file": _xlsx_upload(rows), "dry_run": "false"},
            format="multipart",
        )
        assert resp_commit.status_code == status.HTTP_400_BAD_REQUEST
        assert resp_commit.data["code"] == "VALIDATION_ERRORS"
        assert Issue.objects.filter(project=project).count() == 0


@pytest.mark.contract
@pytest.mark.django_db
class TestImportedLikeCreated:
    """What the views do for a new work item also happens for the imported ones"""

    def test_tasks_are_queued(self, post_import, project_setup, queued):
        project, admin, member = project_setup["project"], project_setup["admin"], project_setup["member"]
        cycle, module = project_setup["cycle"], project_setup["module"]

        response = post_import(
            [
                _row(
                    Name="First",
                    Description="Details",
                    Priority="high",
                    Start_Date="2026-06-01",
                    Assignees=member.email,
                    Labels="Bug",
                    Estimated_Hours=1.5,
                    Cycle="Sprint 1",
                    Module="API",
                ),
                _row(Name="Second", Cycle="Sprint 1"),
            ]
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        first, second = Issue.objects.filter(project=project).order_by("sequence_id")

        calls = [call.kwargs for call in queued["activity"].call_args_list]
        for call in calls:
            assert call["actor_id"] == str(admin.id)
            assert call["project_id"] == str(project.id)
            assert call["notification"] is True
            assert call["origin"] == "http://testserver"
            assert isinstance(call["epoch"], int)

        created = [call for call in calls if call["type"] == "issue.activity.created"]
        assert [call["issue_id"] for call in created] == [str(first.id), str(second.id)]
        assert [call["current_instance"] for call in created] == [None, None]
        requested = json.loads(created[0]["requested_data"])
        assert requested == {
            "name": "First",
            "description_html": "<p>Details</p>",
            "state_id": str(project_setup["todo"].id),
            "priority": "high",
            "start_date": "2026-06-01",
            "target_date": None,
            "estimated_hours": "1.50",
            "assignee_ids": [str(member.id)],
            "label_ids": [str(project_setup["label_bug"].id)],
        }
        assert json.loads(created[1]["requested_data"])["assignee_ids"] == []

        (in_module,) = [call for call in calls if call["type"] == "module.activity.created"]
        assert in_module["issue_id"] == str(first.id)
        assert json.loads(in_module["requested_data"]) == {"module_id": str(module.id)}

        (in_cycle,) = [call for call in calls if call["type"] == "cycle.activity.created"]
        assert in_cycle["issue_id"] is None
        assert json.loads(in_cycle["requested_data"]) == {"cycles_list": [str(first.id), str(second.id)]}
        records = json.loads(json.loads(in_cycle["current_instance"])["created_cycle_issues"])
        assert [(record["fields"]["cycle"], record["fields"]["issue"]) for record in records] == [
            (str(cycle.id), str(first.id)),
            (str(cycle.id), str(second.id)),
        ]

        assert queued["webhook"].call_count == queued["description"].call_count == 2
        assert queued["webhook"].call_args_list[0].kwargs == {
            "model_name": "issue",
            "model_id": str(first.id),
            "requested_data": requested,
            "current_instance": None,
            "actor_id": str(admin.id),
            "slug": project_setup["workspace"].slug,
            "origin": "http://testserver",
        }
        assert queued["description"].call_args_list[0].kwargs == {
            "updated_issue": created[0]["requested_data"],
            "issue_id": str(first.id),
            "user_id": str(admin.id),
            "is_creating": True,
        }

    def test_nothing_is_queued_without_an_import(self, post_import, queued):
        assert post_import([_row(Name="Task")], dry_run=True).status_code == status.HTTP_200_OK
        assert post_import([_row(Name="Task", State="Nope")]).status_code == status.HTTP_400_BAD_REQUEST
        for task in queued.values():
            task.assert_not_called()

    def test_queued_only_after_the_commit(
        self, session_client, project_setup, queued, django_capture_on_commit_callbacks
    ):
        url = f"/api/workspaces/{project_setup['workspace'].slug}/projects/{project_setup['project'].id}/issues/import/"
        with django_capture_on_commit_callbacks() as callbacks:
            session_client.post(url, {"file": _xlsx_upload([["Task"]]), "dry_run": "false"}, format="multipart")
        assert Issue.objects.filter(project=project_setup["project"]).count() == 1
        for task in queued.values():
            task.assert_not_called()
        for callback in callbacks:
            callback()
        for task in queued.values():
            task.assert_called_once()

    def test_the_tasks_accept_what_is_queued(self, post_import, project_setup, queued, mocker):
        """Run them, as they log their errors instead of raising them"""
        mocker.patch("celery.app.task.Task.apply_async")
        member = project_setup["member"]
        post_import([_row(Name="Task", Assignees=member.email, Cycle="Sprint 1", Module="API")])
        issue = Issue.objects.get(project=project_setup["project"])

        for call in queued["activity"].call_args_list:
            issue_activity(**call.kwargs)
        for call in queued["description"].call_args_list:
            issue_description_version_task(**call.kwargs)

        assert set(IssueActivity.objects.filter(issue=issue).values_list("verb", "field")) == {
            ("created", None),
            ("updated", "assignees"),
            ("created", "cycles"),
            ("created", "modules"),
        }
        assert IssueSubscriber.objects.filter(issue=issue, subscriber=member).exists()
        assert IssueDescriptionVersion.objects.filter(issue=issue).count() == 1

    @pytest.mark.parametrize("sync_by_default", [True, False])
    def test_gitlab_follows_the_project(self, post_import, project_setup, queued, mocker, sync_by_default):
        project, workspace = project_setup["project"], project_setup["workspace"]
        connection = GitlabConnection.objects.create(
            project=project,
            url="https://gitlab.example.com",
            gitlab_user_id=1,
            gitlab_username="sync",
            actor=project_setup["member"],
        )
        GitlabProjectSync.objects.create(
            project=project,
            workspace=workspace,
            connection=connection,
            source_type="project",
            source_id=1,
            source_path="group/project",
            default_gitlab_project_id=1,
            sync_new_items_by_default=sync_by_default,
        )
        push = mocker.patch.object(push_work_items_to_gitlab, "apply_async")

        post_import([["One"], ["Two"]])

        issues = Issue.objects.filter(project=project).order_by("sequence_id")
        switched_off = GitlabIssueSwitch.objects.filter(issue__in=issues, is_enabled=False)
        assert switched_off.count() == (0 if sync_by_default else 2)
        # Pushed together instead of one by one. The push itself leaves out what is switched off.
        assert push.call_args.args[0][1] == [str(issue.id) for issue in issues]
        assert all(call.kwargs["gitlab_push"] is False for call in queued["activity"].call_args_list)

    def test_default_assignee(self, post_import, project_setup, queued):
        project, member = project_setup["project"], project_setup["member"]
        project.default_assignee = member
        project.save()

        assert post_import([["Task"]], dry_run=True).data["items"][0]["assignees"] == [member.email]
        post_import([["Task"]])
        issue = Issue.objects.get(project=project)
        assert list(IssueAssignee.objects.filter(issue=issue).values_list("assignee_id", flat=True)) == [member.id]

        # Not someone who could not be chosen either
        for change in ({"role": 5}, {"role": 15, "is_active": False}):
            ProjectMember.objects.filter(project=project, member=member).update(**change)
            assert post_import([["Task"]], dry_run=True).data["items"][0]["assignees"] == []


@pytest.mark.contract
@pytest.mark.django_db
class TestCycles:
    def _add(self, project_setup, name, **dates):
        return Cycle.objects.create(
            name=name,
            owned_by=project_setup["admin"],
            project=project_setup["project"],
            workspace=project_setup["workspace"],
            **dates,
        )

    def test_ended_cycles_are_left_out(self, session_client, post_import, project_setup, queued):
        now, day = timezone.now(), timedelta(days=1)
        self._add(project_setup, "Ended", start_date=now - 9 * day, end_date=now - day)
        self._add(project_setup, "Review", start_date=now - 9 * day, end_date=now - day)
        running = self._add(project_setup, "Review", start_date=now - day, end_date=now + day)

        project = project_setup["project"]
        template = session_client.get(
            f"/api/workspaces/{project_setup['workspace'].slug}/projects/{project.id}/issues/import/template/"
        )
        ref = load_workbook(BytesIO(template.content))[REFERENCE_SHEET_NAME]
        names = [value for (value,) in ref.iter_rows(min_row=2, min_col=5, max_col=5, values_only=True) if value]
        assert sorted(names) == ["Review", "Sprint 1"]

        refused = post_import([_row(Name="Task", Cycle="Ended")], dry_run=True)
        assert [error["code"] for error in refused.data["errors"]] == ["UNKNOWN_CYCLE"]

        assert post_import([_row(Name="Task", Cycle="Review")]).status_code == status.HTTP_201_CREATED
        assert CycleIssue.objects.get(issue__project=project).cycle_id == running.id

    def test_cycles_of_the_same_name(self, post_import, project_setup):
        self._add(project_setup, "Sprint 1")
        response = post_import([_row(Name="Task", Cycle="Sprint 1")], dry_run=True)
        assert [error["code"] for error in response.data["errors"]] == ["AMBIGUOUS_NAME"]


@pytest.mark.contract
@pytest.mark.django_db
def test_truncated_sheet_is_a_bad_request(session_client, project_setup):
    out = BytesIO()
    with ZipFile(_xlsx_upload([["Task"]])) as source, ZipFile(out, "w") as target:
        for name in source.namelist():
            data = source.read(name)
            target.writestr(name, data[:-40] if name == "xl/worksheets/sheet1.xml" else data)
    url = f"/api/workspaces/{project_setup['workspace'].slug}/projects/{project_setup['project'].id}/issues/import/"
    response = session_client.post(
        url, {"file": SimpleUploadedFile("broken.xlsx", out.getvalue()), "dry_run": "true"}, format="multipart"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["code"] == "INVALID_FILE"


@pytest.mark.contract
@pytest.mark.django_db
class TestChineseText:
    def _url(self, project_setup):
        project = project_setup["project"]
        return f"/api/workspaces/{project_setup['workspace'].slug}/projects/{project.id}/issues/import/"

    @pytest.mark.parametrize(
        ("identifier", "expected"),
        [
            ("COR", 'attachment; filename="COR-work-items-template.xlsx"'),
            ("ŞĞ", "attachment; filename*=utf-8''%C5%9E%C4%9E-work-items-template.xlsx"),
            ("營運", "attachment; filename*=utf-8''%E7%87%9F%E9%81%8B-work-items-template.xlsx"),
        ],
    )
    def test_name_of_the_template(self, session_client, project_setup, identifier, expected):
        Project.objects.filter(pk=project_setup["project"].pk).update(identifier=identifier)
        response = session_client.get(f"{self._url(project_setup)}template/")
        assert response.status_code == status.HTTP_200_OK
        assert response["Content-Disposition"] == expected

    def test_text_is_stored_unchanged(self, session_client, project_setup, queued):
        project, workspace = project_setup["project"], project_setup["workspace"]
        label = Label.objects.create(name="設計、開發", project=project, workspace=workspace)
        rows = [_row(Name="𠮷野家：「上線」", Description="第一行，𠮷\n　第二行_x0000_", Labels="Bug、設計、開發")]
        response = session_client.post(
            self._url(project_setup),
            {"file": _xlsx_upload(rows, filename="一月份 工作事項（𠮷）.xlsx"), "dry_run": "false"},
            format="multipart",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert response.data["items"][0]["name"] == "𠮷野家：「上線」"

        issue = Issue.objects.get(project=project)
        assert issue.name == "𠮷野家：「上線」"
        assert issue.description_html == "<p>第一行，𠮷</p><p>　第二行</p>"
        assert set(IssueLabel.objects.filter(issue=issue).values_list("label_id", flat=True)) == {
            label.id,
            project_setup["label_bug"].id,
        }

    def test_csv_with_the_extension_of_a_workbook(self, session_client, project_setup):
        upload = SimpleUploadedFile(
            "工作事項.xlsx", "Name,State\r\n任務,待辦\r\n".encode("big5"), content_type=XLSX_MIME
        )
        response = session_client.post(
            self._url(project_setup), {"file": upload, "dry_run": "true"}, format="multipart"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["code"] == "INVALID_FILE"
