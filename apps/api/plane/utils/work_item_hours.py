# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What may be entered for the hours of a work item, the same in the app API and the public API."""

# Python imports
from decimal import Decimal
from uuid import UUID

# Third party imports
from rest_framework import serializers

MAX_ESTIMATED_HOURS = 9999
MAX_SHARES = 100
MAX_WEIGHT = 1_000_000


class EstimatedHoursField(serializers.DecimalField):
    """More than 0 in steps of a quarter of an hour. A number in answers."""

    def __init__(self, **kwargs):
        super().__init__(max_digits=6, decimal_places=2, max_value=MAX_ESTIMATED_HOURS, **kwargs)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if value <= 0:
            raise serializers.ValidationError("Enter more than 0 hours")
        if value % Decimal("0.25"):
            raise serializers.ValidationError("Enter the hours in steps of 0.25")
        return value

    def to_representation(self, value):
        return float(value)


class HourSharesField(serializers.JSONField):
    """How the hours are split: weights by user id. Whether they name the assignees does not matter here."""

    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError("Enter an object of user ids and numbers")
        if len(data) > MAX_SHARES:
            raise serializers.ValidationError(f"Enter at most {MAX_SHARES} shares")
        shares = {}
        for user_id, weight in data.items():
            try:
                user_id = str(UUID(user_id))
            except (ValueError, TypeError, AttributeError):
                raise serializers.ValidationError("Every key must be the id of a user")
            # Also refuses what is not finite
            if type(weight) not in (int, float) or not 0 < weight <= MAX_WEIGHT:
                raise serializers.ValidationError(f"Every share must be a number above 0 and at most {MAX_WEIGHT}")
            shares[user_id] = weight
        return shares
