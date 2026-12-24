# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import uuid
from functools import partial

# Third Party imports
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework import status
from django.db import transaction
from django.db.models import Min

# Module imports
from .base import BaseViewSet, BaseAPIView
from plane.app.serializers import (
    PROJECT_DIRECTORY_FIELDS,
    PROJECT_MEMBER_FIELDS,
    ProjectMemberSerializer,
    ProjectMemberAdminSerializer,
    ProjectMemberRoleSerializer,
    ProjectMemberPreferenceSerializer,
)

from plane.app.permissions import WorkspaceUserPermission, allow_in_project, can_name_leads, can_run_project

from plane.db.models import Project, ProjectMember, ProjectUserProperty, WorkspaceMember
from plane.bgtasks.project_add_user_email_task import project_add_user_email
from plane.utils.host import base_host
from plane.app.permissions.base import allow_permission, ROLE
from plane.utils.workspace_roles import (
    check_engineer_change,
    check_lead_change,
    leave_project,
    lock_memberships,
    record_engineer,
)

# Personal fields of a membership row, only returned to the member who owns it
PERSONAL_MEMBER_FIELDS = ("preferences", "view_props", "default_props")


def _without_personal_fields(data, project_member, user):
    if project_member.member_id != user.id:
        for field in PERSONAL_MEMBER_FIELDS:
            data.pop(field, None)
    return data


class ProjectMemberViewSet(BaseViewSet):
    serializer_class = ProjectMemberAdminSerializer
    model = ProjectMember

    search_fields = ["member__display_name", "member__first_name"]

    def get_queryset(self):
        return self.filter_queryset(
            super()
            .get_queryset()
            .filter(workspace__slug=self.kwargs.get("slug"))
            .filter(project_id=self.kwargs.get("project_id"))
            .filter(member__is_bot=False)
            .filter()
            .select_related("project")
            .select_related("member")
            .select_related("workspace", "workspace__owner")
        )

    @allow_in_project(can_run_project)
    @transaction.atomic
    def create(self, request, slug, project_id):
        # Get the list of members to be added to the project and their roles i.e. the user_id and the role
        members = request.data.get("members", [])

        # get the project
        project = Project.objects.get(pk=project_id, workspace__slug=slug)
        workspace = lock_memberships(slug=slug)

        # Check if the members array is empty
        if not len(members):
            return Response(
                {"error": "At least one member is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Initialize the bulk arrays
        bulk_project_members = []
        bulk_issue_props = []

        # One entry per member, each with a real integer role: the checks below compare integers, and
        # bulk_create / bulk_update skip model validation, so a string "20" or a repeated member_id
        # would otherwise reach the database unchecked
        valid_roles = {ROLE.ADMIN.value, ROLE.MEMBER.value, ROLE.GUEST.value}
        member_roles = {}
        # Of those for whom it is given
        engineers = {}
        for member in members:
            if not isinstance(member, dict):
                return Response({"error": "Invalid member"}, status=status.HTTP_400_BAD_REQUEST)
            try:
                member_id = str(uuid.UUID(str(member.get("member_id"))))
            except ValueError:
                return Response({"error": "Invalid member_id"}, status=status.HTTP_400_BAD_REQUEST)
            role = member.get("role", ROLE.GUEST.value)
            if type(role) is not int or role not in valid_roles:
                return Response({"error": "Invalid role"}, status=status.HTTP_400_BAD_REQUEST)
            if member_id in member_roles:
                return Response({"error": "Each member can only be added once"}, status=status.HTTP_400_BAD_REQUEST)
            member_roles[member_id] = role
            if "is_system_engineer" in member:
                if type(member["is_system_engineer"]) is not bool:
                    return Response({"error": "Invalid is_system_engineer"}, status=status.HTTP_400_BAD_REQUEST)
                engineers[member_id] = member["is_system_engineer"]

        # check the workspace role of the new user
        for member in member_roles:
            workspace_member_role = WorkspaceMember.objects.get(
                workspace__slug=slug, member=member, is_active=True
            ).role
            if workspace_member_role in [20] and member_roles.get(member) in [5, 15]:
                return Response(
                    {"error": "You cannot add a user with role lower than the workspace role"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if workspace_member_role in [5] and member_roles.get(member) in [15, 20]:
                return Response(
                    {"error": "You cannot add a user with role higher than the workspace role"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        known_members = {
            str(project_member.member_id): project_member
            for project_member in ProjectMember.objects.filter(project_id=project_id, member_id__in=member_roles)
        }
        were_engineers = {member_id for member_id, known in known_members.items() if known.is_system_engineer}
        for member_id, role in member_roles.items():
            known = known_members.get(member_id)
            # Who becomes a guest stops being one without a decision about it
            was_engineer = member_id in were_engineers and role >= ROLE.MEMBER.value
            engineers.setdefault(member_id, was_engineer)
            check_engineer_change(request.user, slug, project_id, known, was_engineer, engineers[member_id], role)
            check_lead_change(
                request.user, workspace, project_id, member_id, known.role if known and known.is_active else None, role
            )

        # Like partial_update: an active member whose role is equal to or higher than the requester's
        # can't have it changed here, unless the requester decides who leads the project
        names_leads = can_name_leads(request.user, slug, project_id)
        requester_role = (
            ProjectMember.objects.filter(project_id=project_id, member=request.user, is_active=True)
            .values_list("role", flat=True)
            .first()
        )

        # Update roles in the members array based on the member_roles dictionary and set is_active to True
        for project_member in known_members.values():
            new_role = member_roles[str(project_member.member_id)]
            if (
                not names_leads
                and project_member.is_active
                and project_member.role != new_role
                and (requester_role is None or project_member.role >= requester_role)
            ):
                # Raised, as check_lead_change may have changed something by now
                raise ValidationError(
                    {"error": "You cannot update the role of a member with a role equal to or higher than your own"}
                )
            project_member.role = new_role
            project_member.is_active = True
            project_member.is_system_engineer = engineers[str(project_member.member_id)]
            bulk_project_members.append(project_member)

        # Update the roles of the existing members
        ProjectMember.objects.bulk_update(
            bulk_project_members, ["is_active", "role", "is_system_engineer"], batch_size=100
        )

        # Get the minimum sort_order for each member in the workspace
        member_sort_orders = (
            ProjectUserProperty.objects.filter(
                workspace__slug=slug,
                user_id__in=member_roles,
            )
            .values("user_id")
            .annotate(min_sort_order=Min("sort_order"))
        )
        # Convert to dictionary for easy lookup: {user_id: min_sort_order}
        sort_order_map = {str(item["user_id"]): item["min_sort_order"] for item in member_sort_orders}

        # Loop through requested members
        for member_id, role in member_roles.items():
            # Get the minimum sort_order for this member, or use default
            min_sort_order = sort_order_map.get(member_id)
            # Create a new project member
            bulk_project_members.append(
                ProjectMember(
                    member_id=member_id,
                    role=role,
                    is_system_engineer=engineers[member_id],
                    project_id=project_id,
                    workspace_id=project.workspace_id,
                )
            )
            # Create a new issue property
            bulk_issue_props.append(
                ProjectUserProperty(
                    user_id=member_id,
                    project_id=project_id,
                    workspace_id=project.workspace_id,
                    sort_order=(min_sort_order - 10000 if min_sort_order is not None else 65535),
                )
            )

        # Bulk create the project members and issue properties
        project_members = ProjectMember.objects.bulk_create(bulk_project_members, batch_size=10, ignore_conflicts=True)

        _ = ProjectUserProperty.objects.bulk_create(bulk_issue_props, batch_size=10, ignore_conflicts=True)

        project_members = ProjectMember.objects.filter(
            project_id=project_id,
            member_id__in=member_roles,
        ).select_related("project", "member")
        for project_member in project_members:
            was_engineer = str(project_member.member_id) in were_engineers
            # check_lead_change has logged those who are guests now
            if project_member.role >= ROLE.MEMBER.value and project_member.is_system_engineer != was_engineer:
                record_engineer(project_member, request.user)
        # Send emails to notify the users
        [
            transaction.on_commit(
                partial(
                    project_add_user_email.delay,
                    base_host(request=request, is_app=True),
                    project_member.id,
                    request.user.id,
                )
            )
            for project_member in project_members
        ]
        # Serialize the project members
        serializer = ProjectMemberRoleSerializer(project_members, many=True)
        # Return the serialized data
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def list(self, request, slug, project_id):
        # Get the list of project members for the project
        project_members = ProjectMember.objects.filter(
            project_id=project_id,
            workspace__slug=slug,
            member__is_bot=False,
            is_active=True,
            member__member_workspace__workspace__slug=slug,
            member__member_workspace__is_active=True,
        ).select_related("project", "member", "workspace")

        is_guest = not any(
            project_member.member_id == request.user.id and project_member.role > ROLE.GUEST.value
            for project_member in project_members
        )
        serializer = ProjectMemberRoleSerializer(
            project_members,
            fields=PROJECT_MEMBER_FIELDS if is_guest else (*PROJECT_MEMBER_FIELDS, *PROJECT_DIRECTORY_FIELDS),
            many=True,
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def retrieve(self, request, slug, project_id, pk):
        requesting_project_member = ProjectMember.objects.get(
            project_id=project_id,
            workspace__slug=slug,
            member=request.user,
            is_active=True,
        )

        project_member = (
            ProjectMember.objects.filter(
                pk=pk,
                project_id=project_id,
                workspace__slug=slug,
                member__is_bot=False,
                is_active=True,
            )
            .select_related("project", "member", "workspace")
            .first()
        )

        if not project_member:
            return Response(
                {"error": "Project member not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        if requesting_project_member.role > ROLE.GUEST.value:
            serializer = ProjectMemberAdminSerializer(project_member)
        else:
            serializer = ProjectMemberRoleSerializer(project_member, fields=PROJECT_MEMBER_FIELDS)

        return Response(
            _without_personal_fields(serializer.data, project_member, request.user), status=status.HTTP_200_OK
        )

    @allow_in_project(can_run_project)
    @transaction.atomic
    def partial_update(self, request, slug, project_id, pk):
        workspace = lock_memberships(slug=slug)
        project_member = ProjectMember.objects.get(pk=pk, workspace__slug=slug, project_id=project_id, is_active=True)

        # Personal fields can only be changed by the member who owns them
        if project_member.member_id != request.user.id and any(f in request.data for f in PERSONAL_MEMBER_FIELDS):
            return Response(
                {"error": "You cannot update another member's personal settings"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Fetch the target's workspace role (used to cap the new project role)
        target_workspace_role = WorkspaceMember.objects.get(
            workspace__slug=slug, member=project_member.member, is_active=True
        ).role
        # Who decides who leads the project is not bound by their own project role
        names_leads = can_name_leads(request.user, slug, project_id)

        # Check if the user is not editing their own role if they are not an admin
        if request.user.id == project_member.member_id and not names_leads:
            return Response(
                {"error": "You cannot update your own role"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Check while updating user roles
        requested_project_member = ProjectMember.objects.get(
            project_id=project_id,
            workspace__slug=slug,
            member=request.user,
            is_active=True,
        )

        if "role" in request.data:
            # Only Admins can modify roles
            if requested_project_member.role < ROLE.ADMIN.value and not names_leads:
                return Response(
                    {"error": "You do not have permission to update roles"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Cannot modify a member whose role is equal to or higher than your own
            if project_member.role >= requested_project_member.role and not names_leads:
                return Response(
                    {"error": "You cannot update the role of a member with a role equal to or higher than your own"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            new_role = int(request.data.get("role"))

            # Cannot assign a role equal to or higher than your own
            if new_role >= requested_project_member.role and not names_leads:
                return Response(
                    {"error": "You cannot assign a role equal to or higher than your own"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Cannot assign a role higher than the target's workspace role
            if target_workspace_role in [5] and new_role in [15, 20]:
                return Response(
                    {"error": "You cannot add a user with role higher than the workspace role"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # Guard privileged `is_active` mutations (member (de)activation). These are NOT
        # covered by the role block above, so without this check a GUEST could PATCH
        # {"is_active": false} while omitting "role" to deactivate any member — including
        # admins — and take over the project. Mirror the role block and destroy(): only a
        # project admin (or workspace admin) may (de)activate a member, and never one whose
        # role is equal to or higher than the requester's own.
        if "is_active" in request.data:
            if requested_project_member.role < ROLE.ADMIN.value and not names_leads:
                return Response(
                    {"error": "You do not have permission to update member status"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            if project_member.role >= requested_project_member.role and not names_leads:
                return Response(
                    {"error": "You cannot update the status of a member with a role equal to or higher than your own"},
                    status=status.HTTP_403_FORBIDDEN,
                )

        serializer = ProjectMemberSerializer(project_member, data=request.data, partial=True)

        if serializer.is_valid():
            values = serializer.validated_data
            role = values.get("role", project_member.role)
            stays_member = values.get("is_active", True) and role >= ROLE.MEMBER.value
            # Who stops being a member stops being one without a decision about it
            was_engineer = project_member.is_system_engineer and stays_member
            if "is_system_engineer" in values:
                check_engineer_change(
                    request.user, slug, project_id, project_member, was_engineer, values["is_system_engineer"], role
                )
            check_lead_change(
                request.user,
                workspace,
                project_id,
                project_member.member_id,
                project_member.role,
                role if values.get("is_active", True) else None,
            )
            project_member = serializer.save()
            # check_lead_change has logged those who are no members any more
            if stays_member and project_member.is_system_engineer != was_engineer:
                record_engineer(project_member, request.user)
            return Response(
                _without_personal_fields(serializer.data, project_member, request.user), status=status.HTTP_200_OK
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @allow_in_project(can_run_project)
    @transaction.atomic
    def destroy(self, request, slug, project_id, pk):
        workspace = lock_memberships(slug=slug)
        project_member = ProjectMember.objects.get(
            workspace__slug=slug,
            project_id=project_id,
            pk=pk,
            member__is_bot=False,
            is_active=True,
        )
        # check requesting user role
        requesting_project_member = ProjectMember.objects.get(
            workspace__slug=slug,
            member=request.user,
            project_id=project_id,
            is_active=True,
        )
        # User cannot remove himself
        if str(project_member.id) == str(requesting_project_member.id):
            return Response(
                {"error": "You cannot remove yourself from the workspace. Please use leave workspace"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        check_lead_change(request.user, workspace, project_id, project_member.member_id, project_member.role, None)
        # User cannot deactivate higher role
        if requesting_project_member.role < project_member.role and not can_name_leads(request.user, slug, project_id):
            return Response(
                {"error": "You cannot remove a user having role higher than you"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        project_member.is_active = False
        project_member.save()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def leave(self, request, slug, project_id):
        project_member = ProjectMember.objects.get(
            workspace__slug=slug,
            project_id=project_id,
            member=request.user,
            is_active=True,
        )

        leave_project(project_member, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectMemberUserEndpoint(BaseAPIView):
    def get(self, request, slug, project_id):
        project_member = ProjectMember.objects.get(
            project_id=project_id,
            workspace__slug=slug,
            member=request.user,
            is_active=True,
        )
        serializer = ProjectMemberSerializer(project_member)

        return Response(serializer.data, status=status.HTTP_200_OK)


class UserProjectRolesEndpoint(BaseAPIView):
    permission_classes = [WorkspaceUserPermission]
    use_read_replica = True

    def get(self, request, slug):
        project_members = ProjectMember.objects.filter(
            workspace__slug=slug,
            member_id=request.user.id,
            is_active=True,
            member__member_workspace__workspace__slug=slug,
            member__member_workspace__is_active=True,
        ).values("project_id", "role")

        project_members = {str(member["project_id"]): member["role"] for member in project_members}
        return Response(project_members, status=status.HTTP_200_OK)


class ProjectMemberPreferenceEndpoint(BaseAPIView):
    def get_queryset(self, slug, project_id, member_id):
        return ProjectMember.objects.get(
            project_id=project_id,
            member_id=member_id,
            workspace__slug=slug,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def patch(self, request, slug, project_id, member_id):
        # Preferences are personal: a member may only modify their own.
        if str(member_id) != str(request.user.id):
            return Response(
                {"error": "You cannot access another member's preferences."},
                status=status.HTTP_403_FORBIDDEN,
            )
        project_member = self.get_queryset(slug, project_id, member_id)

        serializer = ProjectMemberPreferenceSerializer(project_member, {"preferences": request.data}, partial=True)

        if serializer.is_valid():
            serializer.save()

            return Response({"preferences": serializer.data["preferences"]}, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, member_id):
        # Preferences are personal: a member may only read their own.
        if str(member_id) != str(request.user.id):
            return Response(
                {"error": "You cannot access another member's preferences."},
                status=status.HTTP_403_FORBIDDEN,
            )
        project_member = self.get_queryset(slug, project_id, member_id)

        serializer = ProjectMemberPreferenceSerializer(project_member)

        return Response(serializer.data, status=status.HTTP_200_OK)
