# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from .base import BaseSerializer
from .user import UserLiteSerializer
from beehive.db.models import Notification, UserNotificationPreference

# Third Party imports
from rest_framework import serializers


class NotificationSerializer(BaseSerializer):
    triggered_by_details = UserLiteSerializer(read_only=True, source="triggered_by")
    is_inbox_issue = serializers.BooleanField(read_only=True)
    is_intake_issue = serializers.BooleanField(read_only=True)
    is_mentioned_notification = serializers.BooleanField(read_only=True)

    class Meta:
        model = Notification
        fields = "__all__"


class NotificationSnoozeSerializer(serializers.Serializer):
    """Explicit input schema for updating a notification's snooze time."""

    snoozed_till = serializers.DateTimeField(required=False, allow_null=True)


class UserNotificationPreferenceSerializer(BaseSerializer):
    class Meta:
        model = UserNotificationPreference
        fields = "__all__"
        read_only_fields = ["user", "workspace", "project", "created_by", "updated_by", "deleted_at"]


class UserNotificationPreferenceWriteSerializer(serializers.Serializer):
    """Explicit input schema for updating a user's notification preferences."""

    property_change = serializers.BooleanField(required=False)
    state_change = serializers.BooleanField(required=False)
    comment = serializers.BooleanField(required=False)
    mention = serializers.BooleanField(required=False)
    issue_completed = serializers.BooleanField(required=False)
