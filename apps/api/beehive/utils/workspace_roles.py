# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Changes of who may do what: the memberships of a workspace, its custom roles, and the log of them."""

# Python imports
from contextlib import contextmanager
from contextvars import ContextVar

# Django imports
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

# Module imports
from beehive.app.permissions.rights import Right, can_name_engineers, can_name_leads, custom_roles_of, is_platform_admin
from beehive.db.models import (
    Notification,
    Project,
    ProjectMember,
    ProjectNetwork,
    Workspace,
    WorkspaceChange,
    WorkspaceMember,
    WorkspaceRole,
)
from beehive.db.models.project import ROLE

PREPARED_ROLES = {
    "director": [
        Right.PROJECTS_OVERVIEW,
        Right.PROJECTS_JOIN,
        Right.PROJECTS_CREATE,
        Right.TEAM_OVERVIEW,
        Right.BOOKINGS_MANAGE,
        Right.ROLES_WATCH,
    ],
}
# For sentences on the server. The web app translates the keys.
PREPARED_NAMES = {"director": "Director"}


def add_prepared_roles(workspace_id):
    """Call it wherever a workspace is created"""
    WorkspaceRole.objects.bulk_create(
        WorkspaceRole(workspace_id=workspace_id, key=key, rights=[right.value for right in rights])
        for key, rights in PREPARED_ROLES.items()
    )


def lock_memberships(**workspace):
    """Take turns with every other change of who is a platform admin or leads a project, in a transaction.

    Read what the change depends on after this. workspace is a lookup, as slug or id.
    """
    # NO KEY: adding rows that refer to the workspace need not wait
    return Workspace.objects.select_for_update(no_key=True).get(**workspace)


# ---- The log

_by_directory = ContextVar("by_directory", default=False)


@contextmanager
def changes_by_directory():
    """What changes in here is said to come from Active Directory. The actor is None."""
    token = _by_directory.set(True)
    try:
        yield
    finally:
        _by_directory.reset(token)


def _sourced(data):
    return {**data, "source": "directory"} if _by_directory.get() else data


def user_name(user):
    if user:
        return user.display_name
    return "Active Directory" if _by_directory.get() else "Somebody"


def role_name(role):
    return role.name or PREPARED_NAMES.get(role.key, "")


def notify(workspace_id, actor, receiver_ids, **values):
    """Tell those of the users who are in the workspace, except the actor"""
    receivers = WorkspaceMember.objects.filter(
        workspace_id=workspace_id, member_id__in=receiver_ids, is_active=True, member__is_bot=False
    ).values_list("member_id", flat=True)
    Notification.objects.bulk_create(
        Notification(
            workspace_id=workspace_id,
            receiver_id=receiver_id,
            triggered_by=actor,
            created_by=actor,
            sender=f"in_app:{values['entity_name']}",
            **{**values, "data": _sourced(values["data"])},
        )
        for receiver_id in receivers
        if actor is None or receiver_id != actor.id
    )


def record_change(workspace_id, actor, kind, data):
    return WorkspaceChange.objects.create(workspace_id=workspace_id, actor=actor, kind=kind, data=_sourced(data))


def role_watchers(workspace_id):
    """The ids of who is told of changed roles"""
    watching = WorkspaceRole.objects.filter(
        workspace_id=workspace_id, rights__contains=[Right.ROLES_WATCH.value]
    ).values("id")
    return set(
        WorkspaceMember.objects.filter(
            Q(role=ROLE.ADMIN.value)
            | Q(role=ROLE.MEMBER.value, custom_role__in=watching)
            | Q(role=ROLE.MEMBER.value, directory_roles__in=watching),
            workspace_id=workspace_id,
            is_active=True,
        ).values_list("member_id", flat=True)
    )


def record_role_change(workspace_id, actor, kind, data, role_id, title, also_tell=()):
    """also_tell are ids of users who are told as well, as the person concerned"""
    record_change(workspace_id, actor, kind, data)
    notify(
        workspace_id,
        actor,
        role_watchers(workspace_id).union(also_tell),
        entity_name="workspace_role",
        entity_identifier=role_id,
        data={"kind": kind, **data},
        title=title,
    )


# ---- Members of the workspace


def _standing(member):
    """What the log says about a member, None for who is not in the workspace"""
    if member is None or not member.is_active:
        return None
    return role_data(member.role, custom_roles_of(member))


def role_data(role, custom_roles):
    names = [{"key": custom_role.key, "name": custom_role.name} for custom_role in custom_roles]
    data = {"role": role, "custom_role": names[0] if names else None}
    return {**data, "custom_roles": names} if len(names) > 1 else data


def _record_standing(member, actor, before, role_id):
    after = _standing(member)
    if before == after:
        return
    known = before or after
    if (before is None or after is None) and known["role"] != ROLE.ADMIN.value and not known["custom_role"]:
        # An ordinary member came or went
        return
    record_role_change(
        member.workspace_id,
        actor,
        "member_role_changed",
        {
            "member": {"id": str(member.member_id), "display_name": member.member.display_name},
            "from": before,
            "to": after,
        },
        role_id,
        f"{user_name(actor)} changed the role of {member.member.display_name}",
        also_tell=[member.member_id],
    )


def change_member(member, actor, directory=None, **values):
    """Set role, custom_role or is_active of a WorkspaceMember. Call it after lock_memberships.

    directory is (names of groups, custom roles) for somebody from there, whose custom_role follows from it.
    """
    before, old_role_id = _standing(member), member.custom_role_id
    for field, value in values.items():
        setattr(member, field, value)
    groups, roles = directory or ([], [])
    if directory:
        member.custom_role = roles[0] if roles else None
    if member.role != ROLE.MEMBER.value or not member.is_active:
        # Or it would be back with the person
        member.custom_role, roles = None, []
    member.is_from_directory, member.directory_groups = directory is not None, groups
    # Only these columns, so that nothing saved meanwhile is reverted
    member.save(
        update_fields=[
            "role",
            "custom_role",
            "is_active",
            "is_from_directory",
            "directory_groups",
            "updated_at",
            "updated_by",
        ]
    )
    if old_role_id or roles:
        member.directory_roles.set(roles)
    _record_standing(member, actor, before, member.custom_role_id or old_role_id)


def record_first_admin(member):
    """Log the platform admin a new workspace starts with"""
    _record_standing(member, member.member, None, None)


def admit_to_workspace(workspace_id, user, role, invited_by_id=None, reactivate=True):
    """Add an invited person, or let them come back: with the role of the invitation and nothing they had before.

    An old invitation changes nothing for who is in the workspace.
    """
    with transaction.atomic():
        lock_memberships(id=workspace_id)
        invited_by = None
        if role == ROLE.ADMIN.value and invited_by_id:
            invited_by = type(user).objects.filter(pk=invited_by_id).first()
        member = WorkspaceMember.objects.filter(workspace_id=workspace_id, member=user).first()
        if member is None:
            member = WorkspaceMember(workspace_id=workspace_id, member=user, role=role)
            member.save(created_by_id=invited_by_id)
            _record_standing(member, invited_by, None, None)
        elif not member.is_active and reactivate:
            change_member(member, invited_by, is_active=True, role=role, custom_role=None)
    return member


def remove_from_workspace(member, actor):
    """By hand. Call it after lock_memberships."""
    refuse_from_directory(member)
    refuse_last_admin(member)
    refuse_last_lead(member.workspace, member.member_id, actor)
    end_membership(member, actor)


def end_membership(member, actor):
    """Of the workspace and all its projects, whoever is needed there. Call it after lock_memberships."""
    clear_project_lead(member.member_id, workspace_id=member.workspace_id)
    end_engineering(actor, member_id=member.member_id, workspace_id=member.workspace_id)
    ProjectMember.objects.filter(workspace_id=member.workspace_id, member_id=member.member_id, is_active=True).update(
        is_active=False, is_from_directory=False, directory_groups=[], updated_at=timezone.now()
    )
    change_member(member, actor, is_active=False)


def lower_in_projects(member, actor):
    """A guest of the workspace can't hold any other project role. Call it after lock_memberships."""
    clear_project_lead(member.member_id, workspace_id=member.workspace_id)
    end_engineering(actor, member_id=member.member_id, workspace_id=member.workspace_id)
    ProjectMember.objects.filter(workspace_id=member.workspace_id, member_id=member.member_id).update(
        role=ROLE.GUEST.value, updated_at=timezone.now()
    )


# ---- Those who may not go


class FromDirectory(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = {
        "code": "FROM_DIRECTORY",
        "error": "The role comes from a group in Active Directory and can only be changed there",
    }


def refuse_from_directory(member):
    """Refuse to change by hand what a group decides. member is of a workspace or a project, or None."""
    if member and member.is_from_directory:
        raise FromDirectory()


def is_last_admin(member):
    return (
        member.role == ROLE.ADMIN.value
        and not WorkspaceMember.objects.filter(
            workspace_id=member.workspace_id,
            role=ROLE.ADMIN.value,
            is_active=True,
            member__is_active=True,
            member__is_bot=False,
        )
        .exclude(pk=member.pk)
        .exists()
    )


def refuse_last_admin(member):
    """Refuse to lower or remove the last platform admin"""
    if is_last_admin(member):
        raise ValidationError(
            {"code": "LAST_ADMIN", "error": "The workspace needs a platform admin. Name another one first."}
        )


def active_leads():
    """The memberships that count as leading a project"""
    in_workspace = WorkspaceMember.objects.filter(
        workspace_id=OuterRef("workspace_id"), member_id=OuterRef("member_id"), is_active=True
    )
    return ProjectMember.objects.filter(
        Exists(in_workspace),
        role=ROLE.ADMIN.value,
        is_active=True,
        member__is_active=True,
        member__is_bot=False,
        project__deleted_at__isnull=True,
    )


def refuse_last_lead(workspace, user_id, actor, project_id=None):
    """Refuse to take the lead from the only person who has it: in the project, or in any that is not archived.

    Call it after lock_memberships.
    """
    others = active_leads().filter(project_id=OuterRef("project_id")).exclude(member_id=user_id)
    led_alone = active_leads().filter(~Exists(others), workspace=workspace, member_id=user_id)
    if project_id:
        led_alone = led_alone.filter(project_id=project_id)
    else:
        led_alone = led_alone.filter(project__archived_at__isnull=True)
    names = list(led_alone.order_by("project__name").values_list("project__name", flat=True))
    if names:
        raise last_lead(workspace, actor, names)


def last_lead(workspace, actor, names):
    """The refusal to leave the projects with these names without a lead"""
    answer = {"code": "LAST_LEAD", "error": "A project needs a lead. Name another one first."}
    if is_platform_admin(actor, workspace.slug):
        answer["projects"] = names
    return ValidationError(answer)


# ---- Projects


def denied(message="You don't have the required permissions."):
    return PermissionDenied({"error": message})


def check_lead_change(actor, workspace, project_id, user_id, old_role, new_role):
    """Refuse a change of a person's role in the project that is not the actor's to make.

    A role is None for who is not in it. Call it after lock_memberships and before the change, which has to follow:
    project_lead no longer names who stops leading, and who is no longer a member is no system engineer.
    """
    lead = ROLE.ADMIN.value
    if old_role != new_role:
        refuse_from_directory(ProjectMember.objects.filter(project_id=project_id, member_id=user_id).first())
    if new_role is None:
        clear_project_lead(user_id, id=project_id)
    if new_role is None or new_role < ROLE.MEMBER.value:
        end_engineering(actor, member_id=user_id, project_id=project_id)
    if (old_role == lead) == (new_role == lead):
        return
    if not can_name_leads(actor, workspace.slug, project_id):
        raise denied("You cannot decide who leads the project")
    if old_role == lead:
        refuse_last_lead(workspace, user_id, actor, project_id)
        clear_project_lead(user_id, id=project_id)


def can_lead(user, workspace_id, project_id=None):
    """Whether somebody can be named in project_lead: of an existing project only who is in it"""
    return (
        not user.is_bot
        and WorkspaceMember.objects.filter(
            workspace_id=workspace_id, member=user, is_active=True, role__gte=ROLE.MEMBER.value
        ).exists()
        and (
            project_id is None
            or ProjectMember.objects.filter(project_id=project_id, member=user, is_active=True).exists()
        )
    )


def make_lead(project, is_new=False):
    """Give who is named in project_lead the role of a lead. Call it after lock_memberships."""
    user = project.project_lead
    if user is None or not can_lead(user, project.workspace_id, None if is_new else project.id):
        # Named before this was checked
        return
    member = ProjectMember.objects.filter(project=project, member=user).first()
    if member is None:
        ProjectMember.objects.create(project=project, member=user, role=ROLE.ADMIN.value)
    elif member.role != ROLE.ADMIN.value:
        refuse_from_directory(member)
        member.role = ROLE.ADMIN.value
        member.save(update_fields=["role", "updated_at", "updated_by"])


def clear_project_lead(user_id, **projects):
    """Nobody is named in project_lead who does not lead. projects is a lookup."""
    Project.objects.filter(project_lead_id=user_id, **projects).update(project_lead=None, updated_at=timezone.now())


def check_engineer_change(actor, slug, project_id, member, old, new, role):
    """Refuse to make somebody with this project role a system engineer, or to end it, for who may not decide it.

    member is the ProjectMember, None for who is new.

    Call it after lock_memberships.
    """
    if member and new != old:
        refuse_from_directory(member)
    if new and role < ROLE.MEMBER.value:
        raise ValidationError({"code": "ROLE_MISMATCH", "error": "A guest cannot be system engineer"})
    if new != old and not can_name_engineers(actor, slug, project_id):
        raise denied("You cannot decide who is system engineer of the project")


def record_engineer(project_member, actor):
    """Log that somebody became system engineer of the project or no longer is, and tell them"""
    project, user = project_member.project, project_member.member
    data = {
        "project": {"id": str(project.id), "name": project.name},
        "member": {"id": str(user.id), "display_name": user.display_name},
        "is_system_engineer": project_member.is_system_engineer,
    }
    kind = "project_engineer_changed"
    record_change(project.workspace_id, actor, kind, data)
    what = "made {} system engineer of" if project_member.is_system_engineer else "ended that {} is system engineer of"
    notify(
        project.workspace_id,
        actor,
        role_watchers(project.workspace_id) | {user.id},
        project=project,
        entity_name="project_member",
        entity_identifier=project.id,
        data={"kind": kind, **data},
        title=f"{user_name(actor)} {what.format(user.display_name)} the project {project.name}",
    )


def end_engineering(actor, **members):
    """These people are no system engineers any more. members is a lookup."""
    for project_member in ProjectMember.objects.filter(is_system_engineer=True, **members).select_related(
        "project", "member"
    ):
        project_member.is_system_engineer = False
        project_member.save(update_fields=["is_system_engineer", "updated_at", "updated_by"])
        record_engineer(project_member, actor)


def leave_project(project_member, actor):
    """Everybody may leave, unless they are the last lead"""
    with transaction.atomic():
        workspace = lock_memberships(id=project_member.workspace_id)
        project_member.refresh_from_db(fields=["is_from_directory", "directory_groups"])
        refuse_from_directory(project_member)
        refuse_last_lead(workspace, project_member.member_id, actor, project_member.project_id)
        clear_project_lead(project_member.member_id, id=project_member.project_id)
        end_engineering(actor, member_id=project_member.member_id, project_id=project_member.project_id)
        # Saved above, in another object
        project_member.is_system_engineer = False
        project_member.is_active = False
        project_member.save(update_fields=["is_active", "updated_at", "updated_by"])


def check_project_values(user, slug, values, project=None):
    """Refuse the fields of a new or changed project that are not the user's to set. values are validated."""
    network = project.network if project else ProjectNetwork.SECRET.value
    if values.get("network", network) != network and not is_platform_admin(user, slug):
        raise denied("Only a platform admin can change who can see a project")
    if (
        project
        and "project_lead" in values
        and values["project_lead"] != project.project_lead
        and not can_name_leads(user, slug, project.id)
    ):
        raise denied("You cannot decide who leads the project")


def tell_leads_of_join(project_ids, user):
    """Tell the leads of these private projects that the user has joined by themselves"""
    for project in Project.objects.filter(id__in=project_ids, network=ProjectNetwork.SECRET.value):
        notify(
            project.workspace_id,
            user,
            list(active_leads().filter(project=project).values_list("member_id", flat=True)),
            project=project,
            entity_name="project_member",
            entity_identifier=project.id,
            data={"kind": "joined_project", "project": {"id": str(project.id), "name": project.name}},
            title=f"{user.display_name} joined the project {project.name}",
        )
