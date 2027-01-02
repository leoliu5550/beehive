# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from beehive.db.models import Issue

PARENT_CYCLE_ERROR = "A work item cannot be a sub-work item of itself or of one of its own sub-work items"


def get_lineage_ids(issue):
    """The ids of a work item and everything above it.

    Takes one small query per level, and none for a top-level work item. Stops where an existing loop closes.
    """
    lineage_ids = {issue.id}
    parent_id = issue.parent_id
    while parent_id and parent_id not in lineage_ids:
        lineage_ids.add(parent_id)
        parent_id = Issue.objects.filter(pk=parent_id).values_list("parent_id", flat=True).first()
    return lineage_ids


def validate_issue_parent(issue, parent):
    """Refuse a new parent that is the work item itself or one of its descendants.

    An unchanged parent is let through, so that a work item in an existing loop can still be edited.
    """
    if parent.id != issue.parent_id and issue.id in get_lineage_ids(parent):
        raise serializers.ValidationError(PARENT_CYCLE_ERROR)
