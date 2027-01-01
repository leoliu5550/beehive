# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from beehive.app.permissions.rights import NEEDS, Right
from beehive.db.models import WorkspaceChange, WorkspaceRole
from .base import BaseSerializer


class WorkspaceRoleSerializer(BaseSerializer):
    # Of an annotation, as the queries of the views have it
    member_count = serializers.IntegerField(read_only=True, default=0)
    rights = serializers.ListField(child=serializers.CharField(), required=False)

    class Meta:
        model = WorkspaceRole
        fields = ["id", "key", "name", "description", "rights", "member_count"]
        read_only_fields = ["id", "key"]
        # The database refuses names that are taken, see the views
        validators = []

    def validate_rights(self, value):
        if unknown := set(value) - set(Right):
            raise serializers.ValidationError(f"There is no right {min(unknown)}")
        for right in value:
            if NEEDS.get(right, right) not in value:
                raise serializers.ValidationError(f"{right} needs {NEEDS[right]}")
        return [right.value for right in Right if right in value]

    def validate(self, attrs):
        name = attrs.get("name", self.instance.name if self.instance else "")
        if not name and not (self.instance and self.instance.key):
            raise serializers.ValidationError("Enter a name")
        return attrs


class WorkspaceChangeSerializer(BaseSerializer):
    actor = serializers.SerializerMethodField()

    class Meta:
        model = WorkspaceChange
        fields = ["id", "kind", "actor", "data", "created_at"]
        read_only_fields = fields

    def get_actor(self, change):
        user = change.actor
        return user and {"id": str(user.id), "display_name": user.display_name, "avatar_url": user.avatar_url}
