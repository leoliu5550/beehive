# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What people may do beyond the fixed roles.

A platform admin (workspace role 20) has every right. Somebody with a custom role has the rights checked in it, and
everybody else has none. What a project role allows is decided by allow_permission and the functions below.
"""

# Python imports
from enum import StrEnum
from functools import wraps

# Django imports
from django.db.models import Exists, Q

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from beehive.db.models import Project, ProjectMember, WorkspaceMember
from beehive.db.models.project import ROLE


class Right(StrEnum):
    PROJECTS_OVERVIEW = "projects.overview"
    PROJECTS_JOIN = "projects.join"
    PROJECTS_CREATE = "projects.create"
    TEAM_OVERVIEW = "team.overview"
    BOOKINGS_MANAGE = "bookings.manage"
    ROLES_WATCH = "roles.watch"


# A right that is of no use without another
NEEDS = {
    Right.PROJECTS_JOIN: Right.PROJECTS_OVERVIEW,
    Right.BOOKINGS_MANAGE: Right.TEAM_OVERVIEW,
}


def custom_roles_of(member):
    """All of them, custom_role first. Only somebody from the directory can have several."""
    if member.custom_role is None:
        return []
    return list(member.directory_roles.all()) or [member.custom_role]


def rights_of_member(member):
    """The rights of a WorkspaceMember, in the order of Right. Select custom_role with it."""
    if member is None or not member.is_active:
        return []
    if member.role == ROLE.ADMIN.value:
        return [right.value for right in Right]
    if member.role != ROLE.MEMBER.value:
        return []
    given = {right for role in custom_roles_of(member) if not role.deleted_at for right in role.rights}
    return [right.value for right in Right if right in given]


def rights_of(user, slug):
    return rights_of_member(
        WorkspaceMember.objects.filter(workspace__slug=slug, member=user, is_active=True)
        .select_related("custom_role")
        .first()
    )


def has_right(user, slug, right):
    return right in rights_of(user, slug)


def is_platform_admin(user, slug):
    return WorkspaceMember.objects.filter(
        workspace__slug=slug, member=user, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def _memberships(user, slug):
    """In projects. A row can outlive the membership of the workspace, and then counts for nothing."""
    in_workspace = WorkspaceMember.objects.filter(workspace__slug=slug, member=user, is_active=True)
    return ProjectMember.objects.filter(workspace__slug=slug, member=user, is_active=True).filter(Exists(in_workspace))


def project_role(user, slug, project_id):
    """The user's role in the project, or None"""
    return _memberships(user, slug).filter(project_id=project_id).values_list("role", flat=True).first()


def engineer_memberships(user, slug):
    """Of the projects whose system engineer the user is"""
    return _memberships(user, slug).filter(is_system_engineer=True, role__gte=ROLE.MEMBER.value)


def can_run_project(user, slug, project_id):
    """Its leads, and from within it who creates projects: they manage its members, archive and restore it"""
    role = project_role(user, slug, project_id)
    return role is not None and (role == ROLE.ADMIN.value or has_right(user, slug, Right.PROJECTS_CREATE))


def can_name_leads(user, slug, project_id):
    """Whether the user decides who leads the project: whoever runs it does"""
    return can_run_project(user, slug, project_id)


def can_name_engineers(user, slug, project_id):
    """Whether the user decides who its system engineers are: only from within it. Leading it is not enough, as they
    get to its GitLab token."""
    return project_role(user, slug, project_id) is not None and has_right(user, slug, Right.PROJECTS_CREATE)


def can_change_lead_only(user, slug, project_id, data):
    """Whether these fields of a project are only its lead, and the user may change that without leading it"""
    return isinstance(data, dict) and set(data) == {"project_lead"} and can_name_leads(user, slug, project_id)


def people_whose_absences(user, slug):
    """The WorkspaceMembers whose absences the user may see and change: everybody's for who manages bookings, otherwise
    their own and those of the people in the projects they lead. Nothing for guests, and nobody else's by any answer."""
    people = WorkspaceMember.objects.filter(
        workspace__slug=slug, is_active=True, role__gte=ROLE.MEMBER.value, member__is_bot=False
    )
    if has_right(user, slug, Right.BOOKINGS_MANAGE):
        return people
    led = _memberships(user, slug).filter(
        role=ROLE.ADMIN.value, project__archived_at__isnull=True, project__deleted_at__isnull=True
    )
    in_led_projects = ProjectMember.objects.filter(
        project_id__in=led.values("project_id"), is_active=True, role__gte=ROLE.MEMBER.value
    )
    return people.filter(Q(member=user) | Q(member_id__in=in_led_projects.values("member_id")))


def _administers_workspace_of(user, slug, project_id):
    return Project.objects.filter(pk=project_id, workspace__slug=slug).exists() and is_platform_admin(user, slug)


def can_set_up_gitlab(user, slug, project_id):
    """Its system engineers, and platform admins without being in it"""
    return engineer_memberships(user, slug).filter(project_id=project_id).exists() or _administers_workspace_of(
        user, slug, project_id
    )


def can_read_gitlab(user, slug, project_id):
    role = project_role(user, slug, project_id)
    return (role is not None and role >= ROLE.MEMBER.value) or _administers_workspace_of(user, slug, project_id)


def can_run_gitlab(user, slug, project_id):
    return project_role(user, slug, project_id) == ROLE.ADMIN.value or can_set_up_gitlab(user, slug, project_id)


def can_map_directory_groups(user, slug, project_id):
    """Who creates projects, also without being in this one: only the groups let them join"""
    return Project.objects.filter(pk=project_id, workspace__slug=slug).exists() and has_right(
        user, slug, Right.PROJECTS_CREATE
    )


def can_read_directory_groups(user, slug, project_id):
    role = project_role(user, slug, project_id)
    return (role is not None and role >= ROLE.MEMBER.value) or can_map_directory_groups(user, slug, project_id)


def allow_in_project(check):
    """Refuse who does not pass one of the functions above, for the project of the URL"""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(instance, request, *args, **kwargs):
            if check(request.user, kwargs["slug"], kwargs["project_id"]):
                return view_func(instance, request, *args, **kwargs)
            return Response(
                {"error": "You don't have the required permissions."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return _wrapped_view

    return decorator
