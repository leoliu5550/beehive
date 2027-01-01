# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The planned hours of a work item in its activity, which notifies nobody"""

import json
from unittest import mock

import pytest
from django.utils import timezone

from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.bgtasks.notification_task import notifications
from beehive.db.models import (
    Issue,
    IssueActivity,
    IssueSubscriber,
    Notification,
    Project,
    ProjectMember,
    State,
    UserNotificationPreference,
)
from beehive.tests.factories import UserFactory

pytestmark = pytest.mark.unit

SAVED = {"estimated_hours": 8.0, "is_overtime": False, "wanted_role": "", "priority": "none"}


@pytest.fixture
def issue(db, workspace, create_user):
    project = Project.objects.create(name="Home", identifier="HOME", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    State.objects.create(project=project, name="Todo", group="unstarted", color="#000000", default=True)
    return Issue.objects.create(name="Home issue", project=project)


def change(issue, actor, requested, saved=SAVED, **options):
    issue_activity(
        type="issue.activity.updated",
        requested_data=json.dumps(requested),
        current_instance=json.dumps(saved),
        issue_id=str(issue.id),
        actor_id=str(actor.id),
        project_id=str(issue.project_id),
        epoch=int(timezone.now().timestamp()),
        **options,
    )


@pytest.mark.parametrize(
    "requested, saved, expected",
    [
        ({"estimated_hours": 12.5}, {}, ("estimated_hours", "8", "12.5")),
        ({"estimated_hours": "100.00"}, {}, ("estimated_hours", "8", "100")),
        ({"estimated_hours": None}, {}, ("estimated_hours", "8", "")),
        ({"estimated_hours": 1}, {"estimated_hours": None}, ("estimated_hours", "", "1")),
        ({"is_overtime": True}, {}, ("is_overtime", "false", "true")),
        ({"wanted_role": "system_engineer"}, {}, ("wanted_role", "", "system_engineer")),
        ({"wanted_role": ""}, {"wanted_role": "system_engineer"}, ("wanted_role", "system_engineer", "")),
        # The same as before
        ({"estimated_hours": "8.00"}, {}, None),
        ({"estimated_hours": 8}, {}, None),
        ({"is_overtime": False, "wanted_role": ""}, {}, None),
        ({"hour_shares": {"x": 1}}, {}, None),
    ],
)
def test_activity(issue, create_user, requested, saved, expected):
    change(issue, create_user, requested, {**SAVED, **saved})
    found = list(IssueActivity.objects.filter(issue=issue).values_list("field", "old_value", "new_value"))
    assert found == ([expected] if expected else [])


def test_nobody_is_notified(issue, create_user):
    subscriber = UserFactory()
    ProjectMember.objects.create(project=issue.project, member=subscriber, role=15)
    IssueSubscriber.objects.create(project=issue.project, issue=issue, subscriber=subscriber)
    UserNotificationPreference.objects.get_or_create(user=subscriber)
    with mock.patch("beehive.bgtasks.issue_activities_task.notifications.delay", side_effect=notifications):
        change(issue, create_user, {"estimated_hours": 4, "priority": "high"}, notification=True)
    assert [row.data["issue_activity"]["field"] for row in Notification.objects.all()] == ["priority"]
