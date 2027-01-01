# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which groups of Active Directory give which roles"""

# Python imports
import uuid
from collections import defaultdict
from datetime import timedelta

# Django imports
from django.db import transaction
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

# Module imports
from beehive.app.permissions import (
    ROLE,
    Right,
    allow_in_project,
    allow_permission,
    can_map_directory_groups,
    can_read_directory_groups,
    is_platform_admin,
)
from beehive.app.views.base import BaseAPIView
from beehive.authentication.provider.credentials.directory import Directory, DirectoryError
from beehive.authentication.provider.credentials.ldap import is_ldap_enabled
from beehive.bgtasks.directory_sync_task import queue_directory_sync
from beehive.db.models import (
    DirectoryGroup,
    DirectoryGroupRole,
    DirectoryRun,
    DirectorySync,
    Project,
    ProjectMember,
    Workspace,
    WorkspaceMember,
    WorkspaceRole,
)
from beehive.utils.directory_sync import (
    Row,
    find_groups,
    has_admin,
    is_enabled,
    is_failure,
    make_plan,
    people_of,
    preview,
    read,
    role_of,
    rows_of,
)
from beehive.utils.workspace_roles import denied, lock_memberships, record_change

Kind = DirectoryGroupRole.Kind
COMPANY_KINDS = (Kind.ADMIN, Kind.CUSTOM, Kind.MEMBER, Kind.GUEST)
PROJECT_KINDS = (Kind.LEAD, Kind.ENGINEER, Kind.MEMBER, Kind.GUEST)
# A sync whose worker was stopped is not running for ever
RUNNING_AT_MOST = timedelta(minutes=30)
RUNS_PER_PAGE = 20


# ---- What is sent


def refused(code, message, **more):
    """For a 400"""
    return ValidationError({"code": code, "error": message, **more})


def refused_by(error):
    """For a 400 because of a DirectoryError"""
    return refused(error.code, str(error), **({"groups": error.groups} if error.groups else {}))


def _parse_guids(value):
    if not isinstance(value, list):
        raise refused("INVALID", "group_ids must be a list")
    try:
        return [uuid.UUID(str(guid)) for guid in value]
    except ValueError:
        raise refused("INVALID", "group_ids must be ids of groups")


def _parse_role(value, workspace):
    """(kind, id of a custom role) of a role of the company"""
    kind = value.get("kind") if isinstance(value, dict) else None
    if kind not in COMPANY_KINDS:
        raise refused("INVALID", "role must have a known kind")
    if kind != Kind.CUSTOM:
        return kind, None
    try:
        role_id = uuid.UUID(str(value.get("custom_role")))
    except ValueError:
        role_id = None
    if not WorkspaceRole.objects.filter(id=role_id, workspace=workspace).exists():
        raise refused("INVALID", "The custom role does not exist")
    return kind, role_id


def _parse_mappings(value, parse_role):
    if not isinstance(value, list) or not all(isinstance(mapping, dict) for mapping in value):
        raise refused("INVALID", "mappings must be a list of roles and their groups")
    return [(parse_role(mapping.get("role")), _parse_guids(mapping.get("group_ids"))) for mapping in value]


def parse_company(value, workspace):
    mappings = _parse_mappings(value, lambda role: _parse_role(role, workspace))
    return {Row(guid, kind, role_id) for (kind, role_id), guids in mappings for guid in guids}


def parse_project(value, project_id=None):
    """project_id is None for a project that is yet to be created"""

    def parse_role(role):
        if role not in PROJECT_KINDS:
            raise refused("INVALID", "role must be lead, engineer, member or guest")
        return role

    rows = {Row(guid, kind, None, project_id) for kind, guids in _parse_mappings(value, parse_role) for guid in guids}
    if rows and not any(row.kind == Kind.LEAD for row in rows):
        raise refused("NO_LEAD_GROUP", "The project needs a group of leads")
    return rows


def look_up(workspace, rows, saved=frozenset()):
    """The Group of each row that is not saved yet, from Active Directory. A saved one may be gone.

    Refuses to change who leads a project to groups with nobody in them.
    """
    added = rows - saved
    leads, saved_leads = ({row for row in some if row.kind == Kind.LEAD} for some in (rows, saved))
    # Groups that became empty later must not keep the others from being changed
    new_leads = leads if leads != saved_leads else set()
    if not added and not new_leads:
        return {}
    try:
        with Directory() as directory:
            groups = find_groups(directory, workspace.id, {row.guid for row in added})
            if new_leads:
                snapshot = read(directory, workspace.id, new_leads, may_miss={row.guid for row in saved_leads})
                # While one of the groups is missing, the project keeps its leads
                if not snapshot.users and not snapshot.missing:
                    raise refused("NO_LEAD_PERSON", "Nobody in the groups of leads can be a member")
            return groups
    except DirectoryError as e:
        raise refused_by(e)


# ---- What is saved


def _save_rows(workspace, rows, groups, **place):
    """Returns the names of what was added and removed. place is a lookup of the rows these replace."""
    known = {group.object_guid: group for group in DirectoryGroup.objects.filter(workspace=workspace)}
    for guid, found in groups.items():
        if guid not in known:
            known[guid] = DirectoryGroup.objects.create(
                workspace=workspace, object_guid=guid, name=found.name[:255], dn=found.dn
            )
    before = rows_of(workspace=workspace, **place)
    roles = WorkspaceRole.objects.in_bulk({row.custom_role_id for row in rows | before if row.custom_role_id})

    def described(some):
        described = []
        for row in some:
            role = str(row.kind)
            if row.project_id is None:
                role = role_of(row.kind, row.custom_role_id)
                if custom_role := roles.get(row.custom_role_id):
                    role |= {"key": custom_role.key, "name": custom_role.name}
            described.append({"role": role, "group": known[row.guid].name})
        return sorted(described, key=lambda item: (str(item["role"]), item["group"]))

    changes = {"added": described(rows - before), "removed": described(before - rows)}
    for row in before - rows:
        DirectoryGroupRole.objects.filter(
            workspace=workspace,
            group=known[row.guid],
            kind=row.kind,
            custom_role_id=row.custom_role_id,
            project_id=row.project_id,
        ).delete(soft=False)
    DirectoryGroupRole.objects.bulk_create(
        DirectoryGroupRole(
            workspace=workspace,
            group=known[row.guid],
            kind=row.kind,
            custom_role_id=row.custom_role_id,
            project_id=row.project_id,
        )
        for row in rows - before
    )
    return changes


def save_project_groups(workspace, project, rows, groups, actor):
    """Call it after lock_memberships"""
    changes = _save_rows(workspace, rows, groups, project=project)
    if not changes["added"] and not changes["removed"]:
        return
    if not rows:
        # Those who are in it stay, and are managed by hand again
        ProjectMember.objects.filter(project=project, is_from_directory=True).update(
            is_from_directory=False, directory_groups=[]
        )
    record_change(
        workspace.id,
        actor,
        "directory_project_changed",
        {"project": {"id": str(project.id), "name": project.name}, **changes},
    )
    queue_directory_sync(workspace.id, DirectoryRun.Trigger.SETTINGS)


def refuse_if_off(workspace):
    if not is_enabled(workspace.id):
        raise refused("DIRECTORY_OFF", "The members of the workspace do not come from Active Directory")


# ---- What is answered


def _mappings(role, **lookup):
    """[{role, groups}], in the order of the roles. role makes the answer of a kind and a custom role."""
    groups = defaultdict(list)
    for row in DirectoryGroupRole.objects.filter(**lookup).select_related("group").order_by("group__name", "id"):
        group = row.group
        groups[(row.kind, row.custom_role_id)].append(
            {
                "id": str(group.object_guid),
                "name": group.name,
                "dn": group.dn,
                "member_count": group.member_count,
                "error": group.last_error or None,
            }
        )
    places = [*COMPANY_KINDS, *PROJECT_KINDS]
    return [
        {"role": role(*key), "groups": groups[key]}
        for key in sorted(groups, key=lambda key: (places.index(key[0]), str(key[1])))
    ]


def _run(run):
    """Without its changes"""
    return {
        "id": str(run.id),
        "started_at": run.started_at,
        "finished_at": run.created_at,
        "trigger": run.trigger,
        "status": "failed" if is_failure(run.error) else "done",
        "error": run.error,
        "counts": run.counts,
    }


class WorkspaceDirectoryEndpoint(BaseAPIView):
    @staticmethod
    def _answer(slug):
        sync = DirectorySync.objects.filter(workspace__slug=slug).first() or DirectorySync()
        last_run = DirectoryRun.objects.filter(workspace__slug=slug).defer("changes").order_by("-created_at").first()
        state = "failed" if is_failure(sync.error) else "idle"
        if sync.enabled and sync.running_since and sync.running_since > timezone.now() - RUNNING_AT_MOST:
            state = "running"
        return Response(
            {
                "available": is_ldap_enabled(),
                "enabled": sync.enabled,
                "status": state,
                "last_run_at": sync.last_run_at,
                "last_success_at": sync.last_success_at,
                "error": sync.error,
                "skipped": sync.skipped,
                "last_run": last_run and _run(last_run),
                "mappings": _mappings(role_of, workspace__slug=slug, project__isnull=True),
            },
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        return self._answer(slug)

    @staticmethod
    def _check(workspace, rows, saved):
        """Ask Active Directory for the groups, and whether they leave a platform admin"""
        try:
            with Directory() as directory:
                guids, added = {row.guid for row in rows}, {row.guid for row in rows - saved}
                groups = find_groups(directory, workspace.id, guids, may_miss=guids - added)
                admins = {row for row in rows if row.kind == Kind.ADMIN}
                # While one of their groups is missing, all platform admins stay
                is_frozen = any(row.guid not in groups for row in admins)
                if not admins or not (is_frozen or has_admin(make_plan(read(directory, workspace.id, admins), admins))):
                    raise refused("NO_ADMIN", "Nobody would be a platform admin any more")
                return groups
        except DirectoryError as e:
            raise refused_by(e)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def put(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        data = request.data
        if not isinstance(data, dict) or type(data.get("enabled", False)) is not bool:
            raise refused("INVALID", "enabled must be true or false")
        rows = saved = rows_of(workspace=workspace, project__isnull=True)
        if "mappings" in data:
            rows = parse_company(data["mappings"], workspace)
        was_enabled = is_enabled(workspace.id)
        enabled = data.get("enabled", was_enabled)
        if enabled:
            # To turn it on, all groups must be there
            groups = self._check(workspace, rows, saved if was_enabled else set())
        else:
            # Turning it off must be possible when Active Directory is gone
            groups = look_up(workspace, rows, saved)

        with transaction.atomic():
            lock_memberships(id=workspace.id)
            sync, _ = DirectorySync.objects.get_or_create(workspace=workspace)
            was_enabled = sync.enabled
            changes = _save_rows(workspace, rows, groups, project__isnull=True)
            if enabled != was_enabled:
                sync.enabled = enabled
                sync.running_since = None
                sync.save(update_fields=["enabled", "running_since", "updated_at", "updated_by"])
            if was_enabled and not enabled:
                # Everybody stays what they are, and is managed by hand again
                for members in (WorkspaceMember.objects, ProjectMember.objects):
                    members.filter(workspace=workspace, is_from_directory=True).update(
                        is_from_directory=False, directory_groups=[]
                    )
            if enabled != was_enabled or changes["added"] or changes["removed"]:
                record_change(
                    workspace.id,
                    request.user,
                    "directory_changed",
                    {"enabled": {"from": was_enabled, "to": enabled}, **changes},
                )
            if enabled:
                queue_directory_sync(workspace.id, DirectoryRun.Trigger.SETTINGS)
        return self._answer(slug)


class WorkspaceDirectorySyncEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        refuse_if_off(workspace)
        queue_directory_sync(workspace.id, DirectoryRun.Trigger.MANUAL)
        return Response(status=status.HTTP_202_ACCEPTED)


class WorkspaceDirectoryRunsEndpoint(BaseAPIView):
    """What the last syncs changed"""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        return self.paginate(
            request=request,
            queryset=DirectoryRun.objects.filter(workspace__slug=slug),
            order_by="-created_at",
            on_results=lambda runs: [{**_run(run), "changes": run.changes} for run in runs],
            default_per_page=RUNS_PER_PAGE,
            max_per_page=RUNS_PER_PAGE,
        )


class WorkspaceDirectoryPreviewEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rows = parse_company(request.data.get("mappings") if isinstance(request.data, dict) else None, workspace)
        try:
            return Response(preview(workspace.id, rows), status=status.HTTP_200_OK)
        except DirectoryError as e:
            raise refused_by(e)


class WorkspaceDirectoryGroupsEndpoint(BaseAPIView):
    @allow_permission([], level="WORKSPACE", right=Right.PROJECTS_CREATE)
    def get(self, request, slug):
        try:
            with Directory() as directory:
                groups = directory.search_groups(request.query_params.get("search", "").strip())
        except DirectoryError as e:
            raise refused_by(e)
        return Response(
            [{"id": str(group.guid), "name": group.name, "dn": group.dn} for group in groups],
            status=status.HTTP_200_OK,
        )


class WorkspaceDirectoryGroupPeopleEndpoint(BaseAPIView):
    @staticmethod
    def _is_of_project(user, slug, project_id, group_id):
        """Whether the user may read the groups of the project, and this is one of them"""
        try:
            project_id = uuid.UUID(project_id)
        except ValueError:
            return False
        return (
            can_read_directory_groups(user, slug, project_id)
            and DirectoryGroupRole.objects.filter(
                workspace__slug=slug,
                project_id=project_id,
                project__deleted_at__isnull=True,
                group__object_guid=group_id,
            ).exists()
        )

    def get(self, request, slug, group_id):
        # The same answer whether the group exists or not, before Active Directory is asked
        if not is_platform_admin(request.user, slug) and not self._is_of_project(
            request.user, slug, request.query_params.get("project_id", ""), group_id
        ):
            raise denied()
        try:
            return Response(people_of(Workspace.objects.get(slug=slug).id, group_id), status=status.HTTP_200_OK)
        except DirectoryError as e:
            raise refused_by(e)


class ProjectDirectoryEndpoint(BaseAPIView):
    @staticmethod
    def _answer(project_id):
        # Whoever may choose the groups need not be in the project, and sees it nowhere else
        project = Project.objects.get(pk=project_id)
        return Response(
            {
                "project": {"id": str(project.id), "name": project.name, "logo_props": project.logo_props},
                "mappings": _mappings(lambda kind, _: str(kind), project_id=project_id),
            },
            status=status.HTTP_200_OK,
        )

    @allow_in_project(can_read_directory_groups)
    def get(self, request, slug, project_id):
        return self._answer(project_id)

    @allow_in_project(can_map_directory_groups)
    def put(self, request, slug, project_id):
        project = Project.objects.select_related("workspace").get(pk=project_id, workspace__slug=slug)
        rows = parse_project(request.data.get("mappings") if isinstance(request.data, dict) else None, project.id)
        refuse_if_off(project.workspace)
        groups = look_up(project.workspace, rows, rows_of(project=project))
        with transaction.atomic():
            lock_memberships(id=project.workspace_id)
            refuse_if_off(project.workspace)
            save_project_groups(project.workspace, project, rows, groups, request.user)
        return self._answer(project_id)
