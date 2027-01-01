# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Gives the people in groups of Active Directory their roles, and takes them from everybody else.

First everything is read, then it is applied. Whoever cannot be told apart for sure is skipped, and an answer that is
missing stops the sync before anything changes. A group that is gone freezes what it decided on: one of a project the
members of that project, one of the company the roles there and who is in it. Accounts that are disabled or deleted in
Active Directory end all the same.
"""

# Python imports
import logging
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field

# Django imports
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Exists, Min, OuterRef, Q
from django.utils import timezone

# Module imports
from beehive.authentication.provider.credentials.directory import Directory, DirectoryError
from beehive.authentication.provider.credentials.ldap import NAME_FIELDS, take_names
from beehive.authentication.utils.account_claim import claim_account
from beehive.db.models import (
    DirectoryGroup,
    DirectoryGroupRole,
    DirectoryRun,
    DirectorySync,
    Profile,
    Project,
    ProjectMember,
    ProjectUserProperty,
    Session,
    User,
    WorkspaceMember,
    WorkspaceRole,
)
from beehive.db.models.project import ROLE
from beehive.utils.workspace_roles import (
    active_leads,
    change_member,
    changes_by_directory,
    clear_project_lead,
    custom_roles_of,
    end_engineering,
    end_membership,
    is_last_admin,
    lock_memberships,
    lower_in_projects,
    notify,
    record_change,
    record_engineer,
    role_watchers,
)

logger = logging.getLogger("beehive.worker")

Kind = DirectoryGroupRole.Kind
Trigger = DirectoryRun.Trigger
ADMIN, MEMBER, GUEST = ROLE.ADMIN.value, ROLE.MEMBER.value, ROLE.GUEST.value
PROJECT_ROLES = {Kind.LEAD: ADMIN, Kind.ENGINEER: MEMBER, Kind.MEMBER: MEMBER, Kind.GUEST: GUEST}


# To read the groups again when somebody changes the mapping meanwhile
ATTEMPTS = 3


class Outdated(Exception):
    """The mapping was changed, or the sync turned off, while Active Directory was read"""


@dataclass(frozen=True)
class Row:
    """That a group gives a role: a DirectoryGroupRole that may not be saved yet"""

    guid: uuid.UUID
    kind: str
    custom_role_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None


def is_enabled(workspace_id):
    return DirectorySync.objects.filter(workspace_id=workspace_id, enabled=True).exists()


def rows_of(**mapping):
    """The saved rows. mapping is a lookup."""
    found = DirectoryGroupRole.objects.filter(**mapping, project__deleted_at__isnull=True)
    return {Row(*values) for values in found.values_list("group__object_guid", "kind", "custom_role_id", "project_id")}


def rows_to_sync(workspace_id):
    """Without those of archived projects, whose groups may be gone"""
    return rows_of(workspace_id=workspace_id, project__archived_at__isnull=True)


# ---- Reading


@dataclass
class Snapshot:
    # {guid: Group}
    groups: dict
    # {guid of the group: {guid: Person}}, without who is disabled
    people: dict
    # {guid: User, or None for who has no account yet}
    users: dict = field(default_factory=dict)
    # {guid: {name, reason}} of who cannot be matched to an account
    skipped: dict = field(default_factory=dict)
    # guids of the mapped groups that do not exist any more
    missing: set = field(default_factory=set)
    # guids of members in no group who can sign in, and of those who cannot. Read only if it matters.
    enabled: set = field(default_factory=set)
    ended: set = field(default_factory=set)


def names_of_missing(workspace_id, guids):
    known = dict(
        DirectoryGroup.objects.filter(workspace_id=workspace_id, object_guid__in=guids).values_list(
            "object_guid", "name"
        )
    )
    return sorted(known.get(guid, str(guid)) for guid in guids)


def find_groups(directory, workspace_id, guids, may_miss=()):
    """{guid: Group}, or an error if one is missing that is not in may_miss"""
    groups = directory.groups(guids)
    if missing := set(guids) - set(groups) - set(may_miss):
        names = names_of_missing(workspace_id, missing)
        raise DirectoryError("GROUP_NOT_FOUND", f"Group not found in Active Directory: {', '.join(names)}", names)
    return groups


def frozen_projects(rows, missing):
    return {row.project_id for row in rows if row.project_id and row.guid in missing}


def read(directory, workspace_id, rows, may_miss=None):
    """may_miss are the groups whose absence is no error, by default all"""
    guids = {row.guid for row in rows}
    groups = find_groups(directory, workspace_id, guids, guids if may_miss is None else may_miss)
    missing = guids - set(groups)
    frozen = frozen_projects(rows, missing)
    people = {}
    for guid in {row.guid for row in rows if row.project_id not in frozen} - missing:
        found = directory.people_in(groups[guid])
        people[guid] = {person.guid: person for person in found.values() if person.is_enabled}
    # A group that was moved or renamed in the meantime was asked for by its old place, and looked empty
    if directory.groups(guids) != groups:
        raise DirectoryError("DIRECTORY_UNREACHABLE", "The groups changed while they were read. Try again.")
    snapshot = Snapshot(groups, people, missing=missing)
    match_accounts(directory, snapshot)
    return snapshot


def read_accounts(directory, workspace_id, plan):
    """Look for the accounts of members in no group, where it matters: they may stay for a missing group, or as the
    last platform admin"""
    snapshot = plan.snapshot
    if not snapshot.missing and has_admin(plan):
        return
    members = WorkspaceMember.objects.filter(
        workspace_id=workspace_id, is_active=True, member__directory_guid__isnull=False
    )
    if not snapshot.missing:
        members = members.filter(role=ADMIN)
    guids = set(members.values_list("member__directory_guid", flat=True)) - set(snapshot.users)
    found = directory.people(guids)
    if snapshot.missing and not snapshot.groups and not found:
        # Rather the wrong LDAP_BASE_DN than that everybody and every group was deleted
        raise DirectoryError("DIRECTORY_UNREACHABLE", "Active Directory shows neither the groups nor the people")
    snapshot.enabled = {guid for guid, person in found.items() if person.is_enabled}
    if snapshot.missing:
        snapshot.ended = guids - snapshot.enabled


def match_accounts(directory, snapshot):
    """Find the account of each person: by their objectGUID or, the first time, by their mail"""
    everybody = {guid: person for found in snapshot.people.values() for guid, person in found.items()}
    snapshot.users = {
        user.directory_guid: user for user in User.objects.filter(directory_guid__in=everybody) if user.is_active
    }
    new = {}
    for person in sorted(everybody.values(), key=lambda person: (person.name, person.guid)):
        if person.guid in snapshot.users:
            continue
        try:
            validate_email(person.email)
            new[person.guid] = person
        except ValidationError:
            snapshot.skipped[person.guid] = {"name": person.name, "reason": "NO_MAIL"}
    holders = directory.holders({person.email for person in new.values()}) if new else {}
    accounts = {user.email: user for user in User.objects.filter(email__in=holders)}
    deactivated = set(User.objects.filter(directory_guid__in=new).values_list("directory_guid", flat=True))
    for person in new.values():
        user = accounts.get(person.email)
        is_free = user is None or (user.is_active and not user.is_bot and user.directory_guid is None)
        if is_free and holders[person.email] <= {person.guid} and person.guid not in deactivated:
            snapshot.users[person.guid] = user
        else:
            snapshot.skipped[person.guid] = {"name": person.name, "reason": "ACCOUNT_TAKEN"}


# ---- Who is what


@dataclass
class Standing:
    """In the workspace"""

    role: int
    custom_roles: list
    groups: list
    # No group of the company has them, only groups of projects
    is_by_project: bool = False


@dataclass
class ProjectStanding:
    role: int
    is_system_engineer: bool
    groups: list


@dataclass
class Plan:
    snapshot: Snapshot
    rows: set
    # {guid of a person: Standing}
    company: dict
    # {project id: {guid of a person: ProjectStanding}}, of every project with groups that is not frozen
    projects: dict
    # Ids of the projects with a missing group
    frozen: set

    @property
    def is_company_frozen(self):
        return any(row.project_id is None and row.guid in self.snapshot.missing for row in self.rows)

    def person(self, guid):
        return next(people[guid] for people in self.snapshot.people.values() if guid in people)


def _rows_by_person(snapshot, rows):
    found = defaultdict(list)
    for row in rows:
        for guid in snapshot.people.get(row.guid, ()):
            if guid in snapshot.users:
                found[guid].append(row)
    return found


def make_plan(snapshot, all_rows):
    frozen = frozen_projects(all_rows, snapshot.missing)
    rows = {row for row in all_rows if row.project_id not in frozen}

    def names(some):
        return sorted({snapshot.groups[row.guid].name for row in some})

    custom_roles = WorkspaceRole.objects.in_bulk({row.custom_role_id for row in rows if row.custom_role_id})
    company, projects = {}, {row.project_id: {} for row in rows if row.project_id}
    for guid, own in _rows_by_person(snapshot, rows).items():
        of_company = [row for row in own if not row.project_id]
        kinds = {row.kind for row in of_company}
        roles = []
        if Kind.ADMIN in kinds:
            role = ADMIN
        elif kinds & {Kind.CUSTOM, Kind.MEMBER}:
            role = MEMBER
            roles = [custom_roles[pk] for pk in {row.custom_role_id for row in of_company} if pk in custom_roles]
        elif kinds:
            role = GUEST
        else:
            role = GUEST if {row.kind for row in own} == {Kind.GUEST} else MEMBER
        roles.sort(key=lambda custom_role: (custom_role.created_at, custom_role.id))
        company[guid] = Standing(role, roles, names(of_company or own), not of_company)

        of_projects = defaultdict(list)
        for row in own:
            if row.project_id:
                of_projects[row.project_id].append(row)
        for project_id, some in of_projects.items():
            projects[project_id][guid] = ProjectStanding(
                max(PROJECT_ROLES[row.kind] for row in some),
                any(row.kind == Kind.ENGINEER for row in some),
                names(some),
            )
    return Plan(snapshot, set(all_rows), company, projects, frozen)


def has_admin(plan):
    return any(standing.role == ADMIN for standing in plan.company.values())


def with_who_stays(plan, targets, members):
    """Add those whom missing groups keep to {user id: Standing}. None is for whoever stays what they are.

    members are the active ones of the workspace.
    """
    staying = {member.member_id: None for member in members if member.member.directory_guid not in plan.snapshot.ended}
    if plan.is_company_frozen:
        return {**targets, **staying}
    targets = dict(targets)
    found = ProjectMember.objects.filter(project_id__in=plan.frozen, member_id__in=staying, is_active=True)
    for user_id, role, groups in found.values_list("member_id", "role", "directory_groups"):
        standing = targets.get(user_id) or Standing(GUEST, [], [], is_by_project=True)
        if standing.is_by_project:
            # As if the groups of the project still had them
            targets[user_id] = Standing(
                max(standing.role, min(role, MEMBER)), [], sorted({*standing.groups, *groups}), is_by_project=True
            )
    return targets


# ---- Applying

# Of the people who came and of those who left, in one entry of the log
NAMES_IN_LOG = 100


def _is_at(member, standing):
    return (
        member.is_active
        and member.is_from_directory
        and member.role == standing.role
        and member.directory_groups == standing.groups
        and set(custom_roles_of(member)) == set(standing.custom_roles)
    )


def _record_members(workspace_id, project, added, removed):
    """Log who came and who left, of whom these are the users"""
    if not added and not removed:
        return

    def named(users):
        users = sorted(users, key=lambda user: (user.display_name.lower(), user.id))
        return [{"id": str(user.id), "name": user.display_name} for user in users[:NAMES_IN_LOG]]

    record_change(
        workspace_id,
        None,
        "directory_members_changed",
        {
            "project": {"id": str(project.id), "name": project.name} if project else None,
            "added": named(added),
            "removed": named(removed),
            "added_count": len(added),
            "removed_count": len(removed),
        },
    )


def _company_role(role, custom_roles):
    """In a change: as role_of, and all custom roles by name, as they may be gone when it is read"""
    if not custom_roles:
        return role_of({ADMIN: Kind.ADMIN, MEMBER: Kind.MEMBER, GUEST: Kind.GUEST}[role], None)
    custom_roles = sorted(custom_roles, key=lambda custom_role: (custom_role.created_at, custom_role.id))
    return {
        **role_of(Kind.CUSTOM, custom_roles[0].id),
        "custom_roles": [{"id": str(r.id), "key": r.key, "name": r.name} for r in custom_roles],
    }


def _project_role(role, is_system_engineer):
    if role == MEMBER and is_system_engineer:
        return Kind.ENGINEER.value
    return {ADMIN: Kind.LEAD, MEMBER: Kind.MEMBER, GUEST: Kind.GUEST}[role].value


def _change(kind, user, project=None, before=None, after=None, groups=()):
    """For a DirectoryRun. groups are those that give the role, or gave it to who left."""
    return {
        "kind": kind,
        "person": {"id": str(user.id), "name": user.display_name},
        "project": {"id": str(project.id), "name": project.name} if project else None,
        "from": before,
        "to": after,
        "groups": list(groups),
    }


def _changes_in_projects(members, is_leaving):
    """What it means for these ProjectMembers that somebody leaves the workspace, or becomes a guest there"""
    changes = []
    for member in members:
        before = _project_role(member.role, member.is_system_engineer)
        if is_leaving:
            changes.append(_change("left", member.member, member.project, before, None, member.directory_groups))
        elif before != Kind.GUEST:
            changes.append(
                _change(
                    "role_changed", member.member, member.project, before, Kind.GUEST.value, member.directory_groups
                )
            )
    return changes


def _lock(workspace_id, plan):
    """Take turns, and make sure that this is still wanted"""
    workspace = lock_memberships(id=workspace_id)
    if not is_enabled(workspace_id) or rows_to_sync(workspace_id) != plan.rows:
        raise Outdated()
    return workspace


def _give_account(person, user):
    if user is None:
        user = User(
            email=person.email,
            username=uuid.uuid4().hex,
            display_name=person.name[:255],
            is_password_autoset=True,
            is_email_verified=True,
            directory_guid=person.guid,
        )
        take_names(user, person.names)
        user.set_password(uuid.uuid4().hex)
        user.save()
        Profile.objects.create(user=user)
    elif user.directory_guid is None:
        tie_account(user, person.guid)
    return user


@transaction.atomic
def tie_account(user, guid):
    """From now on it is the account of this person in the directory, whatever its mail is"""
    current = User.objects.select_for_update().get(pk=user.pk)
    if current.directory_guid or current.email != user.email or not current.is_active:
        # Changed since it was found
        raise Outdated()
    claim_account(user)
    user.directory_guid = guid
    user.save(update_fields=["directory_guid", "is_email_verified", "is_password_autoset", "updated_at"])


def _apply_to_workspace(workspace_id, plan, only=None):
    """Returns the changes. only is a user, or everybody."""
    with transaction.atomic(), changes_by_directory():
        workspace = _lock(workspace_id, plan)
        targets, renamed, changes = {}, [], []
        for guid, standing in plan.company.items():
            person = plan.person(guid)
            user = plan.snapshot.users[guid] = _give_account(person, plan.snapshot.users[guid])
            old_name = user.display_name
            if take_names(user, person.names):
                user.updated_at = timezone.now()
                renamed.append(user)
                if user.display_name != old_name:
                    changes.append(_change("renamed", user, None, old_name, user.display_name, standing.groups))
            targets[user.id] = (user, standing)
        User.objects.bulk_update(renamed, [*NAME_FIELDS, "updated_at"], batch_size=100)

        members = (
            WorkspaceMember.objects.filter(Q(is_active=True) | Q(member_id__in=targets), workspace=workspace)
            .filter(member__is_bot=False)
            .select_related("member", "workspace", "custom_role")
            .prefetch_related("directory_roles")
        )
        if only:
            members = members.filter(member=only)
        members = {member.member_id: member for member in members}
        standings = with_who_stays(
            plan,
            {user_id: standing for user_id, (_, standing) in targets.items()},
            [member for member in members.values() if member.is_active],
        )
        # As they are before, of those who leave or become guests, which ends or lowers what they are there
        in_projects = defaultdict(list)
        ending = [
            user_id
            for user_id, member in members.items()
            if member.is_active
            and (user_id not in standings or (standings[user_id] and standings[user_id].role == GUEST != member.role))
        ]
        if ending:
            for project_member in ProjectMember.objects.filter(
                workspace=workspace, member_id__in=ending, is_active=True, project__deleted_at__isnull=True
            ).select_related("project", "member"):
                in_projects[project_member.member_id].append(project_member)

        def change_role(member, standing):
            before = _company_role(member.role, custom_roles_of(member))
            after = _company_role(standing.role, standing.custom_roles)
            if before != after:
                changes.append(_change("role_changed", member.member, None, before, after, standing.groups))
            if standing.role == GUEST != member.role:
                lower_in_projects(member, None)
                changes.extend(_changes_in_projects(in_projects[member.member_id], is_leaving=False))
            change_member(member, None, (standing.groups, standing.custom_roles), role=standing.role)

        added = []
        # Those who come or rise first, so that there may be another platform admin when one goes
        for user_id, standing in standings.items():
            if standing is None:
                continue
            member = members.get(user_id)
            if member is None:
                member = WorkspaceMember(workspace=workspace, member=targets[user_id][0], role=GUEST, is_active=False)
                member.save()
            elif _is_at(member, standing) or (member.is_active and member.role == ADMIN != standing.role):
                continue
            if member.is_active:
                change_role(member, standing)
                continue
            added.append(member.member)
            after = _company_role(standing.role, standing.custom_roles)
            changes.append(_change("joined", member.member, None, None, after, standing.groups))
            directory = (standing.groups, standing.custom_roles)
            change_member(member, None, directory, role=standing.role, is_active=True)

        leaving = [
            member
            for member in members.values()
            if member.is_active
            and (
                member.member_id not in standings
                or (standings[member.member_id] and member.role == ADMIN != standings[member.member_id].role)
            )
        ]
        # If all of them go, the last one is somebody who can sign in
        leaving.sort(
            key=lambda member: (
                member.member.directory_guid in plan.snapshot.enabled,
                member.member.last_login_time is not None,
                member.member.last_login_time or timezone.now(),
            )
        )
        gone = []
        for member in leaving:
            if is_last_admin(member):
                _keep_last_admin(member)
            elif standing := standings.get(member.member_id):
                change_role(member, standing)
            else:
                before = _company_role(member.role, custom_roles_of(member))
                changes.append(_change("left", member.member, None, before, None, member.directory_groups))
                changes += _changes_in_projects(in_projects[member.member_id], is_leaving=True)
                end_membership(member, None)
                gone.append(member.member)
        _record_members(workspace_id, None, added, gone)
        end_sessions([user.id for user in gone])
    return changes


def _keep_last_admin(member):
    """Or nobody could repair the groups"""
    if not member.is_from_directory:
        # Told before
        return
    change_member(member, None)
    notify(
        member.workspace_id,
        None,
        role_watchers(member.workspace_id),
        entity_name="workspace_role",
        data={
            "kind": "last_admin_kept",
            "member": {"id": str(member.member_id), "display_name": member.member.display_name},
        },
        title=f"No group in Active Directory names a platform admin, so {member.member.display_name} stays one",
    )


def end_sessions(user_ids):
    """Sign those out who are in no workspace any more"""
    elsewhere = WorkspaceMember.objects.filter(
        member_id__in=user_ids, is_active=True, workspace__deleted_at__isnull=True
    ).values_list("member_id", flat=True)
    Session.objects.filter(user_id__in=[str(user_id) for user_id in set(user_ids) - set(elsewhere)]).delete()


def _apply_to_project(workspace_id, project_id, plan, only=None):
    """Returns the changes"""
    with transaction.atomic(), changes_by_directory():
        workspace = _lock(workspace_id, plan)
        targets = {plan.snapshot.users[guid].id: standing for guid, standing in plan.projects[project_id].items()}
        # Whoever was kept or lowered in the workspace meanwhile
        roles = dict(
            WorkspaceMember.objects.filter(workspace=workspace, member_id__in=targets, is_active=True).values_list(
                "member_id", "role"
            )
        )
        members = (
            ProjectMember.objects.filter(Q(is_active=True) | Q(member_id__in=targets), project_id=project_id)
            .filter(member__is_bot=False)
            .select_related("project", "member")
        )
        if only:
            members = members.filter(member=only)
        members = {member.member_id: member for member in members}

        users = {user.id: user for user in plan.snapshot.users.values() if user}
        # changes are the arguments of _change without the project
        new, added, removed, changes = [], [], [], []
        for user_id, standing in targets.items():
            if user_id not in roles:
                continue
            is_guest = roles[user_id] == GUEST
            values = {
                "role": GUEST if is_guest else standing.role,
                "is_system_engineer": standing.is_system_engineer and not is_guest,
                "is_active": True,
                "is_from_directory": True,
                "directory_groups": standing.groups,
            }
            before, after = None, _project_role(values["role"], values["is_system_engineer"])
            if user_id not in members or not members[user_id].is_active:
                added.append(users[user_id])
            else:
                before = _project_role(members[user_id].role, members[user_id].is_system_engineer)
            if before != after:
                kind = "role_changed" if before else "joined"
                changes.append((kind, users[user_id], before, after, standing.groups))
            if user_id in members:
                _change_project_member(members[user_id], values)
            else:
                new.append(ProjectMember(workspace=workspace, project_id=project_id, member_id=user_id, **values))
        _add_project_members(workspace, project_id, new)
        for user_id, member in members.items():
            if member.is_active and user_id not in targets:
                # Before it is saved, which clears the groups
                before = _project_role(member.role, member.is_system_engineer)
                changes.append(("left", member.member, before, None, member.directory_groups))
                _change_project_member(member, {"is_active": False})
                removed.append(member.member)
        if not changes:
            return []
        project = Project.objects.get(id=project_id)
        _record_members(workspace_id, project, added, removed)
    return [_change(kind, user, project, *rest) for kind, user, *rest in changes]


def _change_project_member(member, values):
    if all(getattr(member, name) == value for name, value in values.items()):
        return
    was_engineer = member.is_system_engineer
    # An inactive row still has the role of then
    is_member = values["is_active"]
    if not is_member or values["role"] < ADMIN:
        clear_project_lead(member.member_id, id=member.project_id)
    if was_engineer and not values.get("is_system_engineer"):
        end_engineering(None, member_id=member.member_id, project_id=member.project_id)
        member.is_system_engineer = was_engineer = False
    for name, value in values.items():
        setattr(member, name, value)
    member.save(update_fields=[*values, "updated_at", "updated_by"])
    if member.is_system_engineer and not was_engineer:
        record_engineer(member, None)


def _add_project_members(workspace, project_id, new):
    """Not one by one: somebody can have settings of the project without having been in it"""
    if not new:
        return
    ProjectMember.objects.bulk_create(new)
    user_ids = [member.member_id for member in new]
    first = dict(
        ProjectUserProperty.objects.filter(workspace=workspace, user_id__in=user_ids)
        .values_list("user_id")
        .annotate(Min("sort_order"))
    )
    ProjectUserProperty.objects.bulk_create(
        [
            ProjectUserProperty(
                workspace=workspace,
                project_id=project_id,
                user_id=user_id,
                sort_order=first[user_id] - 10000 if user_id in first else 65535,
            )
            for user_id in user_ids
        ],
        ignore_conflicts=True,
    )
    engineers = [member.id for member in new if member.is_system_engineer]
    for member in ProjectMember.objects.filter(id__in=engineers).select_related("project", "member"):
        record_engineer(member, None)


def without_lead(workspace_id):
    leads = active_leads().filter(project_id=OuterRef("id"))
    return {
        project.id: project
        for project in Project.objects.filter(~Exists(leads), workspace_id=workspace_id, archived_at__isnull=True)
    }


def apply(workspace_id, plan, changes, only=None):
    """Adds what it changed to the list changes: also if it fails later, but never what was rolled back"""
    before = without_lead(workspace_id)
    changes += _apply_to_workspace(workspace_id, plan, only)
    for project_id in plan.projects:
        changes += _apply_to_project(workspace_id, project_id, plan, only)
    with changes_by_directory():
        for project_id, project in without_lead(workspace_id).items():
            if project_id not in before:
                notify(
                    workspace_id,
                    None,
                    role_watchers(workspace_id),
                    project=project,
                    entity_name="project_member",
                    entity_identifier=project.id,
                    data={
                        "kind": "project_without_lead",
                        "project": {"id": str(project.id), "name": project.name},
                    },
                    title=f"The project {project.name} has no lead any more",
                )


# ---- The sync of a workspace, and of a person who signs in


def _read_plan(workspace_id):
    rows = rows_to_sync(workspace_id)
    with Directory() as directory:
        plan = make_plan(read(directory, workspace_id, rows), rows)
        read_accounts(directory, workspace_id, plan)
    return plan


def _save_groups(workspace_id, plan):
    """Returns the error to show if some are missing"""
    groups = list(DirectoryGroup.objects.filter(workspace_id=workspace_id, object_guid__in=plan.snapshot.groups))
    for group in groups:
        found = plan.snapshot.groups[group.object_guid]
        group.name, group.dn = found.name[:255], found.dn
        if group.object_guid in plan.snapshot.people:
            group.member_count = len(plan.snapshot.people[group.object_guid])
        group.last_seen_at, group.last_error = timezone.now(), ""
    DirectoryGroup.objects.bulk_update(
        groups, ["name", "dn", "member_count", "last_seen_at", "last_error"], batch_size=100
    )
    missing = plan.snapshot.missing
    DirectoryGroup.objects.filter(workspace_id=workspace_id, object_guid__in=missing).update(
        last_error="GROUP_NOT_FOUND"
    )
    return {"code": "GROUP_NOT_FOUND", "groups": names_of_missing(workspace_id, missing)} if missing else None


def _save_result(workspace_id, **values):
    DirectorySync.objects.filter(workspace_id=workspace_id).update(
        running_since=None, last_run_at=timezone.now(), updated_at=timezone.now(), **values
    )


def is_failure(error):
    """With a missing group the rest was done"""
    return bool(error) and error["code"] != "GROUP_NOT_FOUND"


# Per workspace
RUNS_KEPT = 200
CHANGES_KEPT = 200


def _save_run(workspace_id, trigger, started_at, changes, error=None):
    """Never raises: the roles matter more than what is told about them"""
    try:
        # Somebody who leaves the workspace and two projects is one who left
        counts = Counter(kind for kind, _ in {(change["kind"], change["person"]["id"]) for change in changes})
        projects = {change["project"]["id"] for change in changes if change["project"]}
        # The workspace first
        changes = sorted(
            changes,
            key=lambda change: (
                *((change["project"]["name"].lower(), change["project"]["id"]) if change["project"] else ("", "")),
                change["person"]["name"].lower(),
            ),
        )
        with transaction.atomic():
            DirectoryRun.objects.create(
                workspace_id=workspace_id,
                trigger=trigger,
                started_at=started_at,
                error=error,
                counts={
                    **{kind: counts[kind] for kind in ("joined", "left", "role_changed", "renamed")},
                    "projects": len(projects),
                    "changes": len(changes),
                },
                changes=changes[:CHANGES_KEPT],
            )
            old = DirectoryRun.objects.filter(workspace_id=workspace_id).order_by("-created_at")[RUNS_KEPT:]
            DirectoryRun.objects.filter(id__in=old.values("id")).delete(soft=False)
    except Exception:
        logger.exception(f"Directory sync: what changed in workspace {workspace_id} was not saved")


def sync_workspace(workspace_id, trigger=Trigger.SCHEDULE):
    """One after the other per workspace, which the task sees to"""
    sync = DirectorySync.objects.filter(workspace_id=workspace_id, enabled=True).first()
    if sync is None:
        return
    started_at, changes, result = timezone.now(), [], {}
    DirectorySync.objects.filter(workspace_id=workspace_id).update(running_since=started_at)
    try:
        for attempt in range(ATTEMPTS):
            try:
                plan = _read_plan(workspace_id)
                # What an attempt changed before it was outdated stays, and the next one finds it done
                apply(workspace_id, plan, changes)
                break
            except Outdated:
                if attempt == ATTEMPTS - 1:
                    raise
        error = _save_groups(workspace_id, plan)
        result = {"last_success_at": timezone.now(), "skipped": list(plan.snapshot.skipped.values())}
    except DirectoryError as e:
        logger.warning(f"Directory sync: workspace {workspace_id} was not read: {e}")
        error = {"code": e.code}
    except Exception:
        if not is_enabled(workspace_id):
            # Turned off meanwhile
            if changes:
                _save_run(workspace_id, trigger, started_at, changes, {"code": "DIRECTORY_OFF"})
            return
        logger.exception(f"Directory sync: workspace {workspace_id} failed")
        error = {"code": "FAILED"}
    if changes or trigger != Trigger.SCHEDULE or (error and error != sync.error):
        # First, so that it is there for who waits until nothing is running
        _save_run(workspace_id, trigger, started_at, changes, error)
    _save_result(workspace_id, error=error, **result)


def is_mail_of_another(email, guid, deadline=None):
    """Whether somebody else in the directory has the same mail, so that it does not say whose account it is"""
    if not DirectorySync.objects.filter(enabled=True).exists():
        return False
    try:
        with Directory(deadline) as directory:
            return directory.holders([email])[email] != {guid}
    except DirectoryError:
        # Their password was accepted
        return False


def apply_at_sign_in(user, guid, deadline=None):
    """Bring the roles of somebody up to date whose password was just accepted. Never raises: they keep their roles."""
    try:
        rows = {
            sync.workspace_id: rows_to_sync(sync.workspace_id)
            for sync in DirectorySync.objects.filter(enabled=True, workspace__deleted_at__isnull=True)
        }
        if rows:
            _apply_to_person(user, guid, rows, deadline)
    except Exception:
        logger.exception(f"Directory sync: the groups of user {user.id} were not applied at their sign-in")


def _apply_to_person(user, guid, rows, deadline):
    with Directory(deadline) as directory:
        person, own = directory.person(guid)
        if user.directory_guid is None:
            if directory.holders([user.email])[user.email] != {guid}:
                logger.warning(f"Directory sync: user {user.id} is not the only one with this mail")
                return
            tie_account(user, guid)
        groups = directory.groups({row.guid for some in rows.values() for row in some})
    for workspace_id, some in rows.items():
        guids = {row.guid for row in some}
        present = guids & set(groups)
        snapshot = Snapshot(
            {group: groups[group] for group in present},
            {group: {guid: person} if group in own else {} for group in present},
            {guid: user},
            missing=guids - present,
            enabled={guid},
        )
        started_at, changes, error = timezone.now(), [], {"code": "FAILED"}
        try:
            apply(workspace_id, make_plan(snapshot, some), changes, only=user)
            error = None
        except Outdated:
            logger.info(f"Directory sync: the groups of workspace {workspace_id} were changed meanwhile")
        finally:
            if changes:
                _save_run(workspace_id, Trigger.SIGN_IN, started_at, changes, error)


# ---- Who is in a group

PEOPLE_SHOWN = 500


def people_of(workspace_id, guid):
    """The answer of who is in a group, as a sync finds them, and those who are disabled"""
    with Directory() as directory:
        group = find_groups(directory, workspace_id, {guid})[guid]
        everybody = sorted(directory.people_in(group).values(), key=lambda person: (person.name.lower(), person.email))
        shown = everybody[:PEOPLE_SHOWN]
        snapshot = Snapshot({guid: group}, {guid: {person.guid: person for person in shown if person.is_enabled}})
        match_accounts(directory, snapshot)
    ids = {guid: user.id for guid, user in snapshot.users.items() if user}
    disabled = [person.guid for person in shown if not person.is_enabled]
    users = User.objects.filter(Q(id__in=ids.values()) | Q(directory_guid__in=disabled)).select_related("avatar_asset")
    by_key = {key: user for user in users for key in (user.id, user.directory_guid) if key}

    def described(person):
        user = by_key.get(ids.get(person.guid, person.guid))
        return {
            **_brief(person),
            "user_id": str(user.id) if user else None,
            "avatar_url": user.avatar_url if user else None,
            "is_disabled": not person.is_enabled,
            "reason": snapshot.skipped.get(person.guid, {}).get("reason"),
        }

    return {
        "id": str(group.guid),
        "name": group.name,
        "people": [described(person) for person in shown],
        "count": len(everybody),
    }


# ---- What would happen


def _brief(person):
    return {"name": person.name, "email": person.email}


def _user_brief(user):
    return {"name": user.display_name, "email": user.email}


def _role_brief(role, custom_roles):
    return {"role": role, "custom_roles": [{"key": r.key, "name": r.name} for r in custom_roles]}


def _staying(plan, targets, members):
    """Who is a member afterwards without being found in a group of the company, and the projects that keep them.

    targets are those of with_who_stays, members the active ones of the workspace by user id.
    """
    names = dict(Project.objects.filter(id__in={*plan.projects, *plan.frozen}).values_list("id", "name"))
    # By guid for whoever has no account yet, else by user id
    keepers = defaultdict(set)
    for project_id, people in plan.projects.items():
        for guid in people:
            user = plan.snapshot.users[guid]
            keepers[user.id if user else guid].add(project_id)
    in_frozen = ProjectMember.objects.filter(project_id__in=plan.frozen, member_id__in=members, is_active=True)
    for user_id, project_id in in_frozen.values_list("member_id", "project_id"):
        keepers[user_id].add(project_id)

    def described(key, brief, role, custom_roles):
        projects = [{"id": str(project_id), "name": names[project_id]} for project_id in keepers[key]]
        projects.sort(key=lambda project: (project["name"].lower(), project["id"]))
        return {**brief, "role": _role_brief(role, custom_roles), "projects": projects}

    found, in_company = [], set()
    for guid, standing in plan.company.items():
        user = plan.snapshot.users[guid]
        if not standing.is_by_project:
            in_company.add(user.id if user else guid)
        elif user is None or user.id not in members:
            person = _brief(plan.person(guid))
            found.append(described(user.id if user else guid, person, standing.role, standing.custom_roles))
    for user_id, member in members.items():
        if user_id not in targets or user_id in in_company:
            continue
        # None stays what they are
        standing = targets[user_id]
        role = (standing.role, standing.custom_roles) if standing else (member.role, custom_roles_of(member))
        found.append(described(user_id, _user_brief(member.member), *role))
    return sorted(found, key=_by_name)


def preview(workspace_id, company_rows):
    """The answer of the preview: what a sync with these groups of the company would change"""
    saved = rows_to_sync(workspace_id)
    rows = company_rows | {row for row in saved if row.project_id}
    # As when it is saved: a group that is chosen now must exist
    may_miss = {row.guid for row in rows} - {row.guid for row in company_rows - saved}
    with Directory() as directory:
        plan = make_plan(read(directory, workspace_id, rows, may_miss), rows)
        read_accounts(directory, workspace_id, plan)

    targets = {
        plan.snapshot.users[guid].id: standing for guid, standing in plan.company.items() if plan.snapshot.users[guid]
    }
    members = {
        member.member_id: member
        for member in WorkspaceMember.objects.filter(workspace_id=workspace_id, is_active=True, member__is_bot=False)
        .select_related("member", "custom_role")
        .prefetch_related("directory_roles")
        .order_by("member__display_name", "id")
    }
    targets = with_who_stays(plan, targets, members.values())
    added = [
        _brief(plan.person(guid))
        for guid in plan.company
        if plan.snapshot.users[guid] is None or plan.snapshot.users[guid].id not in members
    ]
    changed, gone = [], []
    for user_id, member in members.items():
        if user_id not in targets:
            gone.append(member.member)
            continue
        if targets[user_id] is None:
            continue
        before = _role_brief(member.role, custom_roles_of(member))
        after = _role_brief(targets[user_id].role, targets[user_id].custom_roles)
        if before != after:
            changed.append({**_user_brief(member.member), "from": before, "to": after})
    led = defaultdict(list)
    for lead in active_leads().filter(workspace_id=workspace_id, member__in=gone).select_related("project"):
        led[lead.member_id].append(lead.project.name)

    leaving = []
    projects = Project.objects.filter(id__in=plan.projects).order_by("name")
    for project in projects:
        stay = {plan.snapshot.users[guid].id for guid in plan.projects[project.id] if plan.snapshot.users[guid]}
        some = (
            ProjectMember.objects.filter(project=project, is_active=True, member_id__in=targets)
            .exclude(member_id__in=stay)
            .select_related("member")
            .order_by("member__display_name", "id")
        )
        if some:
            leaving.append(
                {
                    "project": {"id": str(project.id), "name": project.name},
                    "removed": [_user_brief(member.member) for member in some],
                }
            )

    by_role = defaultdict(dict)
    for row in company_rows:
        for guid, person in plan.snapshot.people.get(row.guid, {}).items():
            if guid in plan.snapshot.users:
                by_role[(row.kind, row.custom_role_id)][guid] = person
    return {
        "roles": [
            {"role": role_of(kind, custom_role_id), "people": sorted(map(_brief, people.values()), key=_by_name)}
            for (kind, custom_role_id), people in sorted(by_role.items(), key=lambda item: _place(*item[0]))
        ],
        "added": sorted(added, key=_by_name),
        "changed": changed,
        "staying": _staying(plan, targets, members),
        "removed": [{**_user_brief(user), "projects_led": sorted(led[user.id])} for user in gone],
        "projects": leaving,
        "skipped": list(plan.snapshot.skipped.values()),
        "has_admin": has_admin(plan)
        or any(member.role == ADMIN and targets.get(user_id, 0) is None for user_id, member in members.items()),
    }


def _by_name(person):
    return person["name"].lower(), person["email"]


def _place(kind, custom_role_id):
    return Kind.values.index(kind), str(custom_role_id or "")


def role_of(kind, custom_role_id):
    """A role of the company in the API"""
    return {"kind": str(kind), **({"custom_role": str(custom_role_id)} if custom_role_id else {})}
