# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The author of a work item or description version, who need not be a member: the web app knows only those"""

import json
from unittest import mock

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from beehive.app.serializers import IssueDetailSerializer, UserLiteSerializer
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.db.models import (
    Intake,
    IntakeIssue,
    Issue,
    IssueActivity,
    IssueComment,
    IssueDescriptionVersion,
    Project,
    ProjectMember,
    State,
    User,
)

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture
def bot(db):
    return User.objects.create(username="gitlab_bot", email="gitlab_bot@plane.so", display_name="GitLab", is_bot=True)


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Beehive", identifier="BEE", workspace=workspace, intake_view=True)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    State.objects.create(name="Triage", group="triage", project=project, default=True)
    return project


@pytest.fixture
def issue(project, bot):
    issue = Issue(project=project, name="Item", description_html="<p>One</p>")
    issue.save(created_by_id=bot.id)
    return issue


@pytest.fixture
def base(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}"


def as_json(user):
    return json.loads(json.dumps(UserLiteSerializer(user).data, default=str))


def test_work_item(session_client, base, issue, bot, workspace):
    expected = as_json(bot)
    # No more than the author of a comment shows
    comment = IssueComment.objects.create(issue=issue, project=issue.project, actor=bot, comment_html="<p>Hi</p>")
    comments = session_client.get(f"{base}/issues/{issue.id}/history/?activity_type=issue-comment").json()
    assert comments[0]["id"] == str(comment.id) and comments[0]["actor_detail"] == expected
    assert "email" not in expected

    assert session_client.get(f"{base}/issues/{issue.id}/").json()["created_by_detail"] == expected
    by_name = session_client.get(f"/api/workspaces/{workspace.slug}/work-items/BEE-{issue.sequence_id}/")
    assert by_name.json()["created_by_detail"] == expected
    Issue.objects.filter(pk=issue.pk).update(created_by=None)
    assert session_client.get(f"{base}/issues/{issue.id}/").json()["created_by_detail"] is None


def test_archived_work_item(session_client, base, issue, bot):
    Issue.objects.filter(pk=issue.pk).update(archived_at=timezone.now().date())
    response = session_client.get(f"{base}/archived-issues/{issue.id}/")
    if response.status_code == 404:
        response = session_client.get(f"{base}/issues/{issue.id}/archive/")
    assert response.json()["created_by_detail"] == as_json(bot)


def test_intake_work_item(session_client, base, issue, bot, project):
    intake = Intake.objects.create(name="Intake", project=project, is_default=True)
    IntakeIssue.objects.create(intake=intake, issue=issue, project=project)
    response = session_client.get(f"{base}/intake-issues/{issue.id}/")
    assert response.json()["issue"]["created_by_detail"] == as_json(bot)


def test_no_query_of_its_own(issue):
    found = Issue.objects.select_related("created_by__avatar_asset").get(pk=issue.pk)
    without = IssueDetailSerializer.Meta.snapshot_fields
    with CaptureQueriesContext(connection) as before:
        assert "created_by_detail" not in IssueDetailSerializer(found, fields=without).data
    with CaptureQueriesContext(connection) as after:
        assert IssueDetailSerializer(found).data["created_by_detail"]
    assert len(after) == len(before)


def test_cannot_be_written_and_is_not_activity(session_client, base, issue, bot, create_user):
    with mock.patch("beehive.app.views.issue.base.issue_activity") as activity:
        response = session_client.patch(
            f"{base}/issues/{issue.id}/",
            {"name": "New", "created_by_detail": {"id": str(create_user.id)}},
            format="json",
        )
    assert response.status_code == 204
    issue.refresh_from_db()
    assert (issue.name, issue.created_by) == ("New", bot)
    sent = activity.delay.call_args.kwargs
    assert "created_by_detail" not in json.loads(sent["current_instance"])
    with mock.patch("celery.app.task.Task.apply_async"):
        issue_activity(**sent)
    assert list(IssueActivity.objects.filter(issue=issue).values_list("field", flat=True)) == ["name"]


@pytest.mark.parametrize("path", ["work-items", "intake-work-items"])
def test_description_versions(session_client, base, issue, bot, create_user, path):
    for user in (bot, create_user, bot):
        IssueDescriptionVersion.log_issue_description_version(issue, user.id)
    url = f"{base}/{path}/{issue.id}/description-versions/"
    versions = session_client.get(url).json()["results"]
    assert [version["owned_by_detail"] for version in versions] == [as_json(bot), as_json(create_user), as_json(bot)]
    assert [version["owned_by"] for version in versions] == [str(bot.id), str(create_user.id), str(bot.id)]
