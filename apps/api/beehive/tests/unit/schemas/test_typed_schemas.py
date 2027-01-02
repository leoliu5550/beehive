# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for typed InputSchema / OutputSchema dataclass primitives."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from beehive.app.schemas import (
    UNSET,
    StateOutput,
    StateUpdateInput,
    UnreadNotificationCountsOutput,
)


@pytest.mark.unit
def test_input_schema_provided_fields_omits_unset_and_keeps_explicit_values():
    payload = StateUpdateInput(name="Renamed", description="")
    assert payload.provided_fields() == {"name": "Renamed", "description": ""}
    assert payload.color is UNSET
    assert payload.group is UNSET


@pytest.mark.unit
def test_output_schema_to_dict_omits_unset_and_supports_field_projection():
    state_id, project_id, workspace_id = uuid4(), uuid4(), uuid4()
    output = StateOutput(
        id=state_id,
        project_id=project_id,
        workspace_id=workspace_id,
        name="Backlog",
        color="#60646C",
        group="backlog",
        default=True,
        description="",
        sequence=15000.0,
    )

    full = output.to_dict()
    assert "order" not in full
    assert full["id"] == str(state_id)
    assert full["default"] is True

    projected = output.to_dict(only={"id", "name"})
    assert projected == {"id": str(state_id), "name": "Backlog"}


@pytest.mark.unit
def test_output_schema_serializes_nested_and_primitives():
    counts = UnreadNotificationCountsOutput(
        total_unread_notifications_count=3,
        mention_unread_notifications_count=1,
    )
    assert counts.to_dict() == {
        "total_unread_notifications_count": 3,
        "mention_unread_notifications_count": 1,
    }
    assert isinstance(datetime.now(timezone.utc), datetime)
