# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from urllib.parse import urlsplit

# Third party imports
from rest_framework import serializers

# Module imports
from beehive.db.models import GitlabConnection, GitlabIssueSync, GitlabProjectSync
from .base import BaseSerializer


class GitlabConnectionSerializer(BaseSerializer):
    # The token is write-only, so it is not a field here
    class Meta:
        model = GitlabConnection
        fields = ["id", "url", "gitlab_username"]
        read_only_fields = fields


class GitlabConnectionWriteSerializer(serializers.Serializer):
    url = serializers.CharField(max_length=1024)
    # Visible ASCII only: anything else could not be sent in a header
    token = serializers.RegexField(r"\A[!-~]+\Z", max_length=1024)

    def validate_url(self, value):
        try:
            parts = urlsplit(value)
            parts.port
        except ValueError:
            raise serializers.ValidationError("Enter a valid URL")
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise serializers.ValidationError("The GitLab URL must start with https:// or http://")
        if parts.username is not None or parts.password is not None or parts.query or parts.fragment:
            raise serializers.ValidationError("Enter only the address of the GitLab server")
        return value.rstrip("/")


class GitlabProjectSyncSerializer(BaseSerializer):
    class Meta:
        model = GitlabProjectSync
        fields = [
            "id",
            "source_type",
            "source_id",
            "source_path",
            "default_gitlab_project_id",
            "include_confidential",
            "sync_new_items_by_default",
            "is_active",
            "last_synced_at",
            "last_error",
        ]
        read_only_fields = fields


class GitlabProjectSyncWriteSerializer(serializers.Serializer):
    source_type = serializers.ChoiceField(choices=GitlabProjectSync.SourceType.choices)
    source_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    default_gitlab_project_id = serializers.IntegerField(required=False, allow_null=True)
    include_confidential = serializers.BooleanField(default=False)
    # Left out, or null, it stays as it is
    sync_new_items_by_default = serializers.BooleanField(required=False, allow_null=True)
    is_active = serializers.BooleanField(default=True)

    def validate(self, attrs):
        if attrs["source_type"] == GitlabProjectSync.SourceType.GROUP and not attrs.get("default_gitlab_project_id"):
            raise serializers.ValidationError("Choose the default GitLab project of the group")
        return attrs


class GitlabProjectSyncDefaultWriteSerializer(serializers.Serializer):
    """The one option that can be changed by itself"""

    sync_new_items_by_default = serializers.BooleanField()

    def validate(self, attrs):
        # Or whoever sends the rest of the mapping along would take it for saved
        if others := sorted(set(self.initial_data) - set(self.fields)):
            raise serializers.ValidationError(f"{others[0]} cannot be changed here")
        return attrs


class GitlabStateChoiceSerializer(serializers.Serializer):
    state_id = serializers.UUIDField()
    # Null for the default. GitLab separates labels by commas, so none has one.
    label = serializers.RegexField(r"\A[^,]+\Z", max_length=255, allow_null=True)


class GitlabStateLabelsWriteSerializer(serializers.Serializer):
    states = GitlabStateChoiceSerializer(many=True, allow_empty=False)

    def validate_states(self, value):
        if len({choice["state_id"] for choice in value}) != len(value):
            raise serializers.ValidationError("A state is given more than once")
        return value


class GitlabWorkItemSerializer(BaseSerializer):
    web_url = serializers.CharField(source="url")

    class Meta:
        model = GitlabIssueSync
        fields = ["web_url", "time_estimate", "time_spent"]
        read_only_fields = fields


class GitlabWorkItemSyncWriteSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()


def validate_minutes(value):
    if value % 60:
        raise serializers.ValidationError("Enter whole minutes")


class GitlabTimeWriteSerializer(serializers.Serializer):
    # GitLab stores up to 2^31 - 1 seconds, and cuts off what is more
    time_estimate = serializers.IntegerField(
        required=False, min_value=0, max_value=2**31 - 1, validators=[validate_minutes]
    )
    add_time_spent = serializers.IntegerField(
        required=False, min_value=-(2**31 - 1), max_value=2**31 - 1, validators=[validate_minutes]
    )

    def validate_add_time_spent(self, value):
        if value == 0:
            raise serializers.ValidationError("Enter the time to add or subtract")
        return value

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Enter an estimate or the time spent")
        return attrs
