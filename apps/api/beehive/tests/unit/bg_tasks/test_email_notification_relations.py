# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The work item update email says which work item waits for which, from the side of the one it is about."""

import json
import re

import pytest
from django.template.loader import render_to_string

from beehive.bgtasks.email_notification_task import create_payload
from beehive.bgtasks.issue_activities_task import create_issue_relation_activity, delete_issue_relation_activity
from beehive.db.models import Issue, Project

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


def email_about(activity):
    values = {name: getattr(activity, name) for name in ("field", "old_value", "new_value")}
    changes = create_payload({"actor": [{"issue_activity": {**values, "activity_time": "2026-12-25T10:00:00Z"}}]})
    html = render_to_string(
        "emails/notifications/issue-updates.html", {"data": [{"changes": changes["actor"]}], "comments": []}
    )
    return " ".join(re.sub(r"<!--.*?-->|<[^>]*>", " ", html, flags=re.DOTALL).split()), html


@pytest.mark.parametrize("relation, inverse", [("blocked_by", "blocking"), ("blocking", "blocked_by")])
@pytest.mark.parametrize("change", ["added", "removed"])
def test_both_sides(workspace, create_user, relation, inverse, change):
    project = Project.objects.create(name="Case", identifier="CASE", workspace=workspace)
    first, second = (Issue.objects.create(name=name, project=project, workspace=workspace) for name in "ab")
    names = {issue.id: f"CASE-{issue.sequence_id}" for issue in (first, second)}
    record, data = {
        "added": (create_issue_relation_activity, {"relation_type": relation, "issues": [str(second.id)]}),
        "removed": (delete_issue_relation_activity, {"relation_type": relation, "related_issue": str(second.id)}),
    }[change]
    activities = []
    record(json.dumps(data), None, str(first.id), str(project.id), str(workspace.id), create_user.id, activities, 0)

    labels = {"blocked_by": "Blocked by:", "blocking": "Blocking:"}
    for activity, kind, other in zip(activities, (relation, inverse), (second, first), strict=True):
        text, html = email_about(activity)
        assert f"{labels[kind]} {names[other.id]}" in text
        assert labels[{"blocked_by": "blocking", "blocking": "blocked_by"}[kind]] not in text
        assert ("line-through" in html) is (change == "removed")
