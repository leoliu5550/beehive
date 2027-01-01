# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Subquery, IntegerField
from django.db.models.functions import Coalesce, Lower

# Third party modules
from rest_framework import status
from rest_framework.response import Response

from beehive.app.permissions import (
    WorkspaceEntityPermission,
    allow_permission,
    custom_roles_of,
    is_platform_admin,
    ROLE,
)

# Module imports
from beehive.app.serializers import (
    PROJECT_MEMBER_FIELDS,
    ProjectMemberRoleSerializer,
    WorkspaceMemberAdminSerializer,
    WorkspaceMemberMeSerializer,
    WorkSpaceMemberSerializer,
)
from beehive.app.views.base import BaseAPIView
from beehive.db.models import DirectorySync, ProjectMember, WorkspaceMember, WorkspaceRole, DraftIssue
from beehive.utils.cache import invalidate_cache
from beehive.utils.workspace_roles import (
    change_member,
    denied,
    lock_memberships,
    lower_in_projects,
    refuse_from_directory,
    refuse_last_admin,
    refuse_last_lead,
    remove_from_workspace,
)

from .. import BaseViewSet


# Guests only get id/member/role; the web app also reads is_active (suspended state) and created_at (join date).
NON_GUEST_FIELDS = (
    "id",
    "member",
    "role",
    "custom_role",
    "custom_roles",
    "is_from_directory",
    "directory_groups",
    "daily_hours",
    "is_active",
    "created_at",
)


class WorkSpaceMemberViewSet(BaseViewSet):
    serializer_class = WorkspaceMemberAdminSerializer
    model = WorkspaceMember

    search_fields = ["member__display_name", "member__first_name"]
    use_read_replica = True

    def get_queryset(self):
        return self.filter_queryset(
            super()
            .get_queryset()
            .filter(workspace__slug=self.kwargs.get("slug"))
            .select_related("member", "member__avatar_asset", "custom_role")
            .prefetch_related("directory_roles")
        )

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def list(self, request, slug):
        workspace_member = WorkspaceMember.objects.get(member=request.user, workspace__slug=slug, is_active=True)

        # Get all active workspace members
        workspace_members = self.get_queryset()
        if workspace_member.role > 5:
            serializer = WorkspaceMemberAdminSerializer(workspace_members, fields=NON_GUEST_FIELDS, many=True)
        else:
            serializer = WorkSpaceMemberSerializer(workspace_members, fields=("id", "member", "role"), many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def retrieve(self, request, slug, pk):
        workspace_member = WorkspaceMember.objects.get(member=request.user, workspace__slug=slug, is_active=True)

        try:
            # Get the specific workspace member by pk
            member = self.get_queryset().get(pk=pk)
        except WorkspaceMember.DoesNotExist:
            return Response(
                {"error": "Workspace member not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        if workspace_member.role > ROLE.GUEST.value:
            serializer = WorkspaceMemberAdminSerializer(member, fields=NON_GUEST_FIELDS)
        else:
            serializer = WorkSpaceMemberSerializer(member, fields=("id", "member", "role"))
        return Response(serializer.data, status=status.HTTP_200_OK)

    def _lock(self, slug, user):
        """Take turns, and check that nobody has lowered the user while they waited"""
        workspace = lock_memberships(slug=slug)
        if not is_platform_admin(user, slug):
            raise denied()
        return workspace

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    @transaction.atomic
    def partial_update(self, request, slug, pk):
        workspace = self._lock(slug, request.user)
        workspace_member = WorkspaceMember.objects.select_related("member", "member__avatar_asset", "custom_role").get(
            pk=pk, workspace=workspace, member__is_bot=False, is_active=True
        )

        # SECURITY: only roles and daily_hours are writable here. Passing other keys through let an
        # admin move a member row into another workspace via ``workspace``.
        allowed_fields = {"role", "custom_role", "daily_hours"}
        if not isinstance(request.data, dict) or not request.data or not set(request.data) <= allowed_fields:
            return Response(
                {"error": "Only the role or daily hours of a workspace member can be updated"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        changing_role = bool(set(request.data) & {"role", "custom_role"})
        changing_daily_hours = "daily_hours" in request.data

        if changing_role:
            if request.user.id == workspace_member.member_id:
                return Response(
                    {"error": "You cannot update your own role"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            refuse_from_directory(workspace_member)

        serializer = WorkSpaceMemberSerializer(workspace_member, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        if changing_role:
            role = serializer.validated_data.get("role", workspace_member.role)
            custom_role = serializer.validated_data.get("custom_role", workspace_member.custom_role)
            if "custom_role" in serializer.validated_data and custom_role:
                # Locked, or it could be deleted before this is saved
                custom_role = (
                    WorkspaceRole.objects.select_for_update().filter(pk=custom_role.pk, workspace=workspace).first()
                )
                if custom_role is None:
                    return Response({"custom_role": ["The role does not exist."]}, status=status.HTTP_400_BAD_REQUEST)
                if role != ROLE.MEMBER.value:
                    return Response(
                        {"code": "ROLE_MISMATCH", "error": "Only members can have a custom role"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            if role != ROLE.ADMIN.value:
                refuse_last_admin(workspace_member)
            if role == ROLE.GUEST.value:
                refuse_last_lead(workspace, workspace_member.member_id, request.user)
                lower_in_projects(workspace_member, request.user)
            change_member(workspace_member, request.user, role=role, custom_role=custom_role)

        if changing_daily_hours:
            workspace_member.daily_hours = serializer.validated_data["daily_hours"]
            workspace_member.save(update_fields=["daily_hours", "updated_at", "updated_by"])

        return Response(WorkSpaceMemberSerializer(workspace_member).data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    @transaction.atomic
    def destroy(self, request, slug, pk):
        workspace = self._lock(slug, request.user)
        workspace_member = WorkspaceMember.objects.select_related("member", "workspace", "custom_role").get(
            workspace=workspace, pk=pk, member__is_bot=False, is_active=True
        )

        if workspace_member.member_id == request.user.id:
            return Response(
                {"error": "You cannot remove yourself from the workspace. Please use leave workspace"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        remove_from_workspace(workspace_member, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    @invalidate_cache(
        path="/api/workspaces/:slug/members/",
        url_params=True,
        user=False,
        multiple=True,
    )
    @invalidate_cache(path="/api/users/me/settings/")
    @invalidate_cache(path="api/users/me/workspaces/", user=False, multiple=True)
    @transaction.atomic
    def leave(self, request, slug):
        workspace = lock_memberships(slug=slug)
        workspace_member = WorkspaceMember.objects.select_related("member", "workspace", "custom_role").get(
            workspace=workspace, member=request.user, is_active=True
        )
        remove_from_workspace(workspace_member, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceMemberAccessEndpoint(BaseAPIView):
    """What somebody is in the workspace and in which projects, and which groups of Active Directory gave it"""

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug, user_id):
        member = (
            WorkspaceMember.objects.filter(workspace__slug=slug, member_id=user_id, is_active=True)
            .select_related("custom_role")
            .prefetch_related("directory_roles")
            .first()
        )
        if member is None:
            return Response({"error": "Workspace member not found"}, status=status.HTTP_404_NOT_FOUND)
        in_projects = (
            ProjectMember.objects.filter(
                workspace__slug=slug, member_id=user_id, is_active=True, project__deleted_at__isnull=True
            )
            .select_related("project")
            .order_by(Lower("project__name"), "project_id")
        )
        return Response(
            {
                "user_id": str(user_id),
                "workspace": {
                    "role": member.role,
                    "custom_roles": [
                        {"id": str(role.id), "key": role.key, "name": role.name} for role in custom_roles_of(member)
                    ],
                    "is_from_directory": member.is_from_directory,
                    "directory_groups": member.directory_groups,
                },
                "projects": [
                    {
                        "id": str(one.project_id),
                        "name": one.project.name,
                        "identifier": one.project.identifier,
                        "logo_props": one.project.logo_props,
                        "is_archived": one.project.archived_at is not None,
                        "role": one.role,
                        "is_system_engineer": one.is_system_engineer,
                        "is_from_directory": one.is_from_directory,
                        "directory_groups": one.directory_groups,
                    }
                    for one in in_projects
                ],
            },
            status=status.HTTP_200_OK,
        )


class WorkspaceMemberUserViewsEndpoint(BaseAPIView):
    def post(self, request, slug):
        workspace_member = WorkspaceMember.objects.get(workspace__slug=slug, member=request.user, is_active=True)
        workspace_member.view_props = request.data.get("view_props", {})
        # Not the role, which may have changed meanwhile
        workspace_member.save(update_fields=["view_props", "updated_at", "updated_by"])

        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceMemberUserEndpoint(BaseAPIView):
    use_read_replica = True

    def get(self, request, slug):
        draft_issue_count = (
            DraftIssue.objects.filter(created_by=request.user, workspace_id=OuterRef("workspace_id"))
            .values("workspace_id")
            .annotate(count=Count("id"))
            .values("count")
        )

        workspace_member = (
            WorkspaceMember.objects.filter(member=request.user, workspace__slug=slug, is_active=True)
            .select_related("custom_role")
            .annotate(
                directory_enabled=Exists(
                    DirectorySync.objects.filter(workspace_id=OuterRef("workspace_id"), enabled=True)
                )
            )
            .annotate(draft_issue_count=Coalesce(Subquery(draft_issue_count, output_field=IntegerField()), 0))
            .first()
        )
        serializer = WorkspaceMemberMeSerializer(workspace_member)
        return Response(serializer.data, status=status.HTTP_200_OK)


class WorkspaceProjectMemberEndpoint(BaseAPIView):
    serializer_class = ProjectMemberRoleSerializer
    model = ProjectMember

    permission_classes = [WorkspaceEntityPermission]

    def get(self, request, slug):
        # Fetch all project IDs where the user is involved
        project_ids = (
            ProjectMember.objects.filter(member=request.user, is_active=True)
            .values_list("project_id", flat=True)
            .distinct()
        )

        # Get all the project members in which the user is involved
        project_members = ProjectMember.objects.filter(
            workspace__slug=slug, project_id__in=project_ids, is_active=True
        ).select_related("project", "member", "workspace")
        project_members = ProjectMemberRoleSerializer(
            project_members, fields=(*PROJECT_MEMBER_FIELDS, "project"), many=True
        ).data

        project_members_dict = dict()

        # Construct a dictionary with project_id as key and project_members as value
        for project_member in project_members:
            project_id = project_member.pop("project")
            if str(project_id) not in project_members_dict:
                project_members_dict[str(project_id)] = []
            project_members_dict[str(project_id)].append(project_member)

        return Response(project_members_dict, status=status.HTTP_200_OK)
