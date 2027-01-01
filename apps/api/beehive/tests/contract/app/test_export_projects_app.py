# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which projects an export holds: only those the user is in, and there must be one."""

import json
import uuid
import zipfile
from unittest.mock import patch

import pytest

from beehive.bgtasks.export_task import issue_export_task
from beehive.db.models import ExporterHistory, Issue, Project, ProjectMember
from beehive.tests.company import company  # noqa: F401

pytestmark = pytest.mark.contract


@pytest.fixture
def delay():
    with patch("beehive.app.views.exporter.base.issue_export_task.delay") as delay:
        yield delay


@pytest.fixture
def firm(company):  # noqa: F811
    """max is in Case A, was in Left, and is in Old, which is archived. Nobody is in Secret."""
    others = {
        name: Project.objects.create(name=name, identifier=name.upper()[:5], workspace=company.workspace)
        for name in ("Left", "Old", "Secret")
    }
    ProjectMember.objects.create(project=others["Left"], member=company.max, role=15, is_active=False)
    ProjectMember.objects.create(project=others["Old"], member=company.max, role=15)
    Project.objects.filter(id=others["Old"].id).update(archived_at="2026-12-24")
    company.others = others
    return company


def export(firm, name="max", **data):
    return firm.app(name).post(f"{firm.root}/export-issues/", {"provider": "json", **data}, format="json")


def nothing_to_export(response, delay):
    assert response.status_code == 400 and response.data["code"] == "NO_PROJECTS" and response.data["error"]
    assert not ExporterHistory.objects.exists()
    delay.assert_not_called()


@pytest.mark.parametrize("data", [{}, {"project": []}, {"project": None}])
def test_all_are_those_one_is_in(firm, delay, data):
    assert export(firm, **data).status_code == 200
    assert delay.call_args.kwargs["project_ids"] == [str(firm.project.id)]
    assert ExporterHistory.objects.get().project == [firm.project.id]


# A platform admin too: seeing a project in the overview is not being in it
@pytest.mark.parametrize("name", ["otto", "finn"])
def test_in_no_project(firm, delay, name):
    nothing_to_export(export(firm, name), delay)
    nothing_to_export(export(firm, name, project=[str(firm.project.id)]), delay)


def test_a_platform_admin_in_no_project(firm, delay):
    ProjectMember.objects.filter(member=firm.ada).update(is_active=False)
    nothing_to_export(export(firm, "ada"), delay)
    nothing_to_export(export(firm, "ada", project=[str(firm.project.id)]), delay)


def test_none_of_the_given_ones(firm, delay):
    others = [str(project.id) for project in firm.others.values()]
    for wanted in (others, [str(uuid.uuid4())], ["x"], "x", 5):
        nothing_to_export(export(firm, project=wanted), delay)


def test_only_those_of_the_given_ones_one_is_in(firm, delay):
    wanted = [str(firm.project.id), *(str(project.id) for project in firm.others.values())]
    assert export(firm, project=wanted, multiple=True).status_code == 200
    assert delay.call_args.kwargs["project_ids"] == [str(firm.project.id)]
    assert ExporterHistory.objects.get().project == [firm.project.id]


def test_an_unknown_format(firm, delay):
    response = export(firm, provider="pdf")
    assert response.status_code == 400 and "code" not in response.data
    delay.assert_not_called()


@pytest.mark.parametrize("multiple", [False, True])
def test_the_task_itself_leaves_out_the_others(firm, multiple):
    """Whoever leaves a project before the task runs gets nothing of it"""
    projects = [firm.project, *firm.others.values()]
    for project in projects:
        Issue(name=f"in {project.name}", project=project, workspace=firm.workspace).save(created_by_id=firm.max.id)
    ids = [str(project.id) for project in projects]
    history = ExporterHistory.objects.create(
        workspace=firm.workspace, project=ids, initiated_by=firm.max, provider="json", type="issue_exports"
    )
    with patch("beehive.bgtasks.export_task.upload_to_s3") as upload:
        issue_export_task("json", firm.workspace.id, ids, history.token, multiple, firm.slug)
    with zipfile.ZipFile(upload.call_args.args[0]) as files:
        rows = [row for name in files.namelist() for row in json.loads(files.read(name))]
    assert [row["name"] for row in rows] == ["in Case A"]
