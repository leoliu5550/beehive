# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from .base import BaseSerializer
from rest_framework import serializers

from beehive.app.schemas import UNSET, StateCreateInput, StateUpdateInput
from beehive.db.models import State, StateGroup


class StateSerializer(BaseSerializer):
    order = serializers.FloatField(required=False)

    class Meta:
        model = State
        fields = [
            "id",
            "project_id",
            "workspace_id",
            "name",
            "color",
            "group",
            "default",
            "description",
            "sequence",
            "order",
        ]
        # Defaults only change through mark_as_default, which also clears the old one
        read_only_fields = ["workspace", "project", "default"]

    def validate(self, attrs):
        if attrs.get("group") == StateGroup.TRIAGE.value:
            raise serializers.ValidationError("Cannot create triage state")
        return attrs


class StateWriteSerializer(serializers.Serializer):
    """Explicit input schema for creating and updating a project state."""

    name = serializers.CharField(max_length=255)
    color = serializers.CharField(max_length=255)
    group = serializers.ChoiceField(choices=StateGroup.choices, default=StateGroup.BACKLOG.value)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    sequence = serializers.FloatField(required=False)

    def validate(self, attrs):
        if attrs.get("group") == StateGroup.TRIAGE.value:
            raise serializers.ValidationError("Cannot create triage state")
        return attrs

    def to_create_input(self) -> StateCreateInput:
        data = self.validated_data
        return StateCreateInput(
            name=data["name"],
            color=data["color"],
            group=data["group"],
            description=data["description"],
            sequence=data["sequence"] if "sequence" in data else UNSET,
        )

    def to_update_input(self) -> StateUpdateInput:
        data = self.validated_data
        return StateUpdateInput(
            name=data["name"] if "name" in data else UNSET,
            color=data["color"] if "color" in data else UNSET,
            group=data["group"] if "group" in data else UNSET,
            description=data["description"] if "description" in data else UNSET,
            sequence=data["sequence"] if "sequence" in data else UNSET,
        )


class StateLiteSerializer(BaseSerializer):
    class Meta:
        model = State
        fields = ["id", "name", "color", "group"]
        read_only_fields = fields
