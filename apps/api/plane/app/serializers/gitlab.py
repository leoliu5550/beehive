# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from urllib.parse import urlsplit

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import GitlabConnection, GitlabProjectSync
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
    is_active = serializers.BooleanField(default=True)

    def validate(self, attrs):
        if attrs["source_type"] == GitlabProjectSync.SourceType.GROUP and not attrs.get("default_gitlab_project_id"):
            raise serializers.ValidationError("Choose the default GitLab project of the group")
        return attrs
