# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from .base import BaseSerializer

from beehive.app.schemas import UNSET, EstimatePointCreateInput, EstimatePointUpdateInput
from beehive.db.models import Estimate, EstimatePoint
from beehive.utils.estimate import NON_NUMERIC_ESTIMATE_ERROR, is_numeric_estimate

from rest_framework import serializers


class EstimateSerializer(BaseSerializer):
    class Meta:
        model = Estimate
        fields = "__all__"
        read_only_fields = ["workspace", "project"]


class EstimatePointSerializer(BaseSerializer):
    def validate(self, data):
        if not data:
            raise serializers.ValidationError("Estimate points are required")
        value = data.get("value")
        if value and len(value) > 20:
            raise serializers.ValidationError("Value can't be more than 20 characters")
        estimate_type = self.instance.estimate.type if self.instance else self.context.get("estimate_type")
        if value is not None and estimate_type == "points" and not is_numeric_estimate(value):
            raise serializers.ValidationError(NON_NUMERIC_ESTIMATE_ERROR)
        return data

    class Meta:
        model = EstimatePoint
        fields = "__all__"
        # Audit fields are set server-side by BaseModel.save().
        read_only_fields = ["estimate", "workspace", "project", "created_by", "updated_by"]


class EstimatePointWriteSerializer(serializers.Serializer):
    """Explicit input schema for creating or updating an estimate point."""

    key = serializers.IntegerField(min_value=0, default=0, required=False)
    value = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, data):
        if not data:
            raise serializers.ValidationError("Estimate points are required")
        value = data.get("value")
        if value and len(value) > 20:
            raise serializers.ValidationError("Value can't be more than 20 characters")
        estimate_type = self.context.get("estimate_type")
        if value is not None and estimate_type == "points" and not is_numeric_estimate(value):
            raise serializers.ValidationError(NON_NUMERIC_ESTIMATE_ERROR)
        return data

    @staticmethod
    def to_create_inputs(validated_items) -> list[EstimatePointCreateInput]:
        return [
            EstimatePointCreateInput(
                value=item.get("value", ""),
                key=item.get("key", 0),
                description=item.get("description", ""),
            )
            for item in validated_items
        ]

    def to_update_input(self) -> EstimatePointUpdateInput:
        data = self.validated_data
        return EstimatePointUpdateInput(
            key=data["key"] if "key" in data else UNSET,
            value=data["value"] if "value" in data else UNSET,
            description=data["description"] if "description" in data else UNSET,
        )


class EstimateReadSerializer(BaseSerializer):
    points = EstimatePointSerializer(read_only=True, many=True)

    class Meta:
        model = Estimate
        fields = "__all__"
        read_only_fields = ["points", "name", "description"]


class WorkspaceEstimateSerializer(BaseSerializer):
    points = EstimatePointSerializer(read_only=True, many=True)

    class Meta:
        model = Estimate
        fields = "__all__"
        read_only_fields = ["points", "name", "description"]
