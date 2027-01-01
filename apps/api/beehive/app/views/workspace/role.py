# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from uuid import UUID

# Django imports
from django.db import IntegrityError, transaction
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from beehive.app.permissions import ROLE, Right, allow_permission, can_run_gitlab, has_right
from beehive.app.serializers import WorkspaceChangeSerializer, WorkspaceRoleSerializer
from beehive.app.views.base import BaseAPIView
from beehive.db.models import DirectoryGroupRole, Workspace, WorkspaceChange, WorkspaceMember, WorkspaceRole
from beehive.utils.workspace_roles import (
    denied,
    lock_memberships,
    record_role_change,
    role_name,
    role_watchers,
    user_name,
)

ROLE_KINDS = (
    "role_created",
    "role_updated",
    "role_deleted",
    "member_role_changed",
    "project_engineer_changed",
    "directory_changed",
    "directory_project_changed",
    "directory_members_changed",
)
GITLAB_KINDS = ("gitlab_connected", "gitlab_changed", "gitlab_disconnected", "gitlab_mapping_changed")
CHANGES_PER_PAGE = 20


def invalid(serializer):
    """The first error, in the shape of the other refusals"""
    field, messages = next(iter(serializer.errors.items()))
    # Of an item in a list, its errors are under the index
    message = next(iter(messages.values())) if isinstance(messages, dict) else messages
    message = str(message[0])
    return Response(
        {"code": "INVALID", "error": message if field in ("non_field_errors", "rights") else f"{field}: {message}"},
        status=status.HTTP_400_BAD_REQUEST,
    )


def name_taken():
    return Response(
        {"code": "ROLE_NAME_TAKEN", "error": "The workspace has a role with this name"},
        status=status.HTTP_409_CONFLICT,
    )


class WorkspaceRoleBaseEndpoint(BaseAPIView):
    def roles(self, slug):
        # Somebody from the directory can have several
        holders = (
            WorkspaceMember.objects.filter(
                Q(custom_role=OuterRef("pk")) | Q(directory_roles=OuterRef("pk")), workspace__slug=slug, is_active=True
            )
            .order_by()
            .values("workspace_id")
            .annotate(count=Count("id", distinct=True))
        )
        return WorkspaceRole.objects.filter(workspace__slug=slug).annotate(
            member_count=Coalesce(Subquery(holders.values("count"), output_field=IntegerField()), 0)
        )

    def answer(self, slug, pk, code=status.HTTP_200_OK):
        return Response(WorkspaceRoleSerializer(self.roles(slug).get(pk=pk)).data, status=code)


class WorkspaceRolesEndpoint(WorkspaceRoleBaseEndpoint):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        # By key too: the prepared ones may be of the same microsecond
        roles = self.roles(slug).order_by("created_at", "key", "id")
        return Response(WorkspaceRoleSerializer(roles, many=True).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        serializer = WorkspaceRoleSerializer(data=request.data)
        if not serializer.is_valid():
            return invalid(serializer)
        workspace = Workspace.objects.get(slug=slug)
        try:
            with transaction.atomic():
                role = serializer.save(workspace=workspace)
                record_role_change(
                    workspace.id,
                    request.user,
                    "role_created",
                    {"name": role.name, "key": role.key, "rights": role.rights},
                    role.id,
                    f"{user_name(request.user)} created the role {role_name(role)}",
                )
        except IntegrityError:
            return name_taken()
        return self.answer(slug, role.id, status.HTTP_201_CREATED)


class WorkspaceRoleEndpoint(WorkspaceRoleBaseEndpoint):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, pk):
        try:
            with transaction.atomic():
                # Not the workspace, which others lock before a role: waiting for it here could be a deadlock
                role = WorkspaceRole.objects.select_for_update(of=("self",)).get(pk=pk, workspace__slug=slug)
                old = {"name": role.name, "description": role.description, "rights": role.rights}
                serializer = WorkspaceRoleSerializer(role, data=request.data, partial=True)
                if not serializer.is_valid():
                    return invalid(serializer)
                if any(old[field] != value for field, value in serializer.validated_data.items()):
                    # Who can watch no longer after this is told as well
                    watchers = role_watchers(role.workspace_id)
                    role = serializer.save()
                    record_role_change(
                        role.workspace_id,
                        request.user,
                        "role_updated",
                        {
                            "name": role.name,
                            "key": role.key,
                            "old_name": old["name"],
                            "added": [right for right in role.rights if right not in old["rights"]],
                            "removed": [right for right in old["rights"] if right not in role.rights],
                        },
                        role.id,
                        f"{user_name(request.user)} changed the role {role_name(role)}",
                        also_tell=watchers,
                    )
        except IntegrityError:
            return name_taken()
        return self.answer(slug, pk)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, pk):
        with transaction.atomic():
            # Whoever gives the role to a person or a group does this too. Always before a role, or it is a deadlock.
            lock_memberships(slug=slug)
            role = WorkspaceRole.objects.select_for_update(of=("self",)).get(pk=pk, workspace__slug=slug)
            member_count = self.roles(slug).get(pk=pk).member_count
            if member_count or DirectoryGroupRole.objects.filter(custom_role=role).exists():
                return Response(
                    {
                        "code": "ROLE_IN_USE",
                        "error": "People or groups have this role. Give them another one first.",
                        "member_count": member_count,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            role.delete()
            record_role_change(
                role.workspace_id,
                request.user,
                "role_deleted",
                {"name": role.name, "key": role.key, "rights": role.rights},
                role.id,
                f"{user_name(request.user)} deleted the role {role_name(role)}",
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceChangesEndpoint(BaseAPIView):
    """The log of changed roles, or of the changed GitLab settings of a project"""

    @staticmethod
    def _changes(user, slug, kind, project_id):
        changes = WorkspaceChange.objects.filter(workspace__slug=slug)
        if kind == "roles":
            if not has_right(user, slug, Right.ROLES_WATCH):
                raise denied()
            return changes.filter(kind__in=ROLE_KINDS)
        # Those who set it up and the leads
        if not can_run_gitlab(user, slug, project_id):
            raise denied()
        return changes.filter(kind__in=GITLAB_KINDS, data__project__id=str(project_id))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        kind = request.query_params.get("kind")
        if kind not in ("roles", "gitlab"):
            return Response(
                {"code": "INVALID", "error": "kind must be roles or gitlab"}, status=status.HTTP_400_BAD_REQUEST
            )
        project_id = None
        if kind == "gitlab":
            try:
                project_id = UUID(request.query_params.get("project", ""))
            except ValueError:
                return Response(
                    {"code": "INVALID", "error": "project must be the id of a project"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return self.paginate(
            request=request,
            queryset=self._changes(request.user, slug, kind, project_id).select_related("actor__avatar_asset"),
            order_by="-created_at",
            on_results=lambda changes: WorkspaceChangeSerializer(changes, many=True).data,
            default_per_page=CHANGES_PER_PAGE,
            max_per_page=CHANGES_PER_PAGE,
        )
