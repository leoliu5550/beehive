# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Groups of Active Directory give the roles. The directory is faked, see plane/tests/directory.py."""

import uuid
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
from ldap3.core.exceptions import LDAPBindError, LDAPSocketOpenError

from beehive.authentication.provider.credentials.directory import Directory, DirectoryError
from beehive.db.models import (
    DirectoryGroup,
    DirectoryGroupRole,
    DirectorySync,
    Notification,
    Project,
    ProjectMember,
    Session,
    User,
    WorkspaceChange,
    WorkspaceMember,
    WorkspaceRole,
)
from beehive.tests.company import allowed, company  # noqa: F401
from beehive.tests.directory import SERVICE, FakeDirectory
from beehive.tests.factories import UserFactory
from beehive.utils import directory_sync
from beehive.utils.directory_sync import apply_at_sign_in, sync_workspace

pytestmark = pytest.mark.contract


@pytest.fixture
def ad(monkeypatch):
    monkeypatch.setenv("IS_LDAP_ENABLED", "1")
    monkeypatch.setenv("LDAP_SERVER_URL", "ldaps://dc01.example.test:636")
    monkeypatch.setenv("LDAP_BIND_DN", SERVICE[0])
    monkeypatch.setenv("LDAP_BIND_PASSWORD", SERVICE[1])
    monkeypatch.setenv("LDAP_BASE_DN", "DC=example,DC=test")
    monkeypatch.setenv("LDAP_CA_CERT_FILE", "")
    fake = FakeDirectory()
    with patch("beehive.authentication.provider.credentials.ldap.Connection", fake):
        yield fake


@pytest.fixture
def queued():
    with patch("beehive.bgtasks.directory_sync_task.sync_directory.delay") as delay:
        yield delay


@pytest.fixture
def firm(company, ad, queued):  # noqa: F811
    """The company with everybody but otto and stranger in a group, and the sync on. Not run yet."""
    for name in ("ada", "dora", "finn", "sam", "sue", "lea", "max", "gus"):
        ad.person(name, mail=getattr(company, name).email)
    User.objects.update(is_email_verified=True)
    company.max.refresh_from_db()
    ids = {
        "admins": ad.group("Admins", "ada"),
        "directors": ad.group("Directors", "dora", "finn"),
        "staff": ad.group("Staff", "sam", "sue", "lea", "max"),
        "guests": ad.group("Guests", "gus"),
        "leads": ad.group("A Leads", "lea"),
        "engineers": ad.group("A Engineers", "sam"),
        "team": ad.group("A Team", "max", "sue"),
    }
    company.ad, company.ids, company.queued = ad, SimpleNamespace(**ids), queued
    company.directory = f"{company.root}/directory/"
    company.of_project = f"{company.url}/directory/"
    company.mappings = [
        mapping("admin", ids["admins"]),
        mapping("custom", ids["directors"], custom_role=company.director),
        mapping("member", ids["staff"]),
        mapping("guest", ids["guests"]),
    ]
    return company


def mapping(kind, *guids, custom_role=None):
    role = {"kind": kind, **({"custom_role": str(custom_role.id)} if custom_role else {})}
    return {"role": role, "group_ids": [str(guid) for guid in guids]}


def turn_on(firm, project=True):
    response = put(firm)
    assert response.status_code == 200, response.data
    if project:
        response = put_project(firm)
        assert response.status_code == 200, response.data


def put(firm, mappings=None, enabled=True, name="ada"):
    data = {"enabled": enabled, "mappings": firm.mappings if mappings is None else mappings}
    return firm.app(name).put(firm.directory, data, format="json")


def put_project(firm, name="ada", project=None, **groups):
    groups = groups or {"lead": [firm.ids.leads], "engineer": [firm.ids.engineers], "member": [firm.ids.team]}
    mappings = [{"role": role, "group_ids": [str(guid) for guid in guids]} for role, guids in groups.items()]
    url = f"{firm.root}/projects/{project.id}/directory/" if project else firm.of_project
    return firm.app(name).put(url, {"mappings": mappings}, format="json")


def run(firm):
    sync_workspace(firm.workspace.id)
    return DirectorySync.objects.get(workspace=firm.workspace)


def rows(firm):
    return set(DirectoryGroupRole.objects.values_list("group__object_guid", "kind", "project_id"))


def company_people(firm):
    members = WorkspaceMember.objects.filter(workspace=firm.workspace, is_active=True)
    return {member.member.display_name: member.role for member in members}


def project_people(firm):
    members = ProjectMember.objects.filter(project=firm.project, is_active=True)
    return {member.member.display_name: (member.role, member.is_system_engineer) for member in members}


def everything(firm):
    return (
        list(WorkspaceMember.objects.order_by("id").values()),
        list(ProjectMember.objects.order_by("id").values()),
        list(User.objects.order_by("id").values()),
        WorkspaceChange.objects.count(),
        Notification.objects.count(),
    )


def session_of(user):
    store = import_module(settings.SESSION_ENGINE).SessionStore()
    store["_auth_user_id"] = str(user.id)
    store.save()
    return store.session_key


class TestRoles:
    def test_the_groups_decide_who_is_what(self, firm):
        turn_on(firm)
        sync = run(firm)
        assert (sync.error, sync.skipped, sync.running_since) == (None, [], None)
        assert company_people(firm) == {
            "ada": 20,
            "dora": 15,
            "finn": 15,
            "sam": 15,
            "sue": 15,
            "lea": 15,
            "max": 15,
            "gus": 5,
        }
        assert firm.member("dora").custom_role == firm.director
        # ada, dora and gus are in no group of the project
        assert project_people(firm) == {
            "lea": (20, False),
            "sam": (15, True),
            "max": (15, False),
            "sue": (15, False),
        }
        assert firm.in_project("max").directory_groups == ["A Team"]
        assert firm.member("max").is_from_directory

    def test_the_second_run_writes_nothing(self, firm):
        turn_on(firm)
        run(firm)
        before = everything(firm)
        run(firm)
        assert everything(firm) == before

    def test_the_highest_role_wins_and_the_others_add_up(self, firm):
        other = WorkspaceRole.objects.create(workspace=firm.workspace, name="Reader", rights=["roles.watch"])
        readers = firm.ad.group("Readers", "dora", "ada")
        firm.ad.put("Guests", "dora")
        firm.ad.put("A Leads", "sam")
        firm.mappings.append(mapping("custom", readers, custom_role=other))
        turn_on(firm)
        run(firm)
        dora = firm.member("dora")
        assert dora.role == 15 and set(dora.directory_roles.all()) == {firm.director, other}
        assert (firm.member("ada").role, firm.member("ada").custom_role) == (20, None)
        assert project_people(firm)["sam"] == (20, True)
        me = firm.app("dora").get(f"{firm.root}/workspace-members/me/").data
        assert set(me["custom_roles"]) == {firm.director.id, other.id}
        assert {"roles.watch", "projects.create"} <= set(me["rights"])
        assert me["directory_enabled"] is True and me["directory_available"] is True
        roles = {role["name"]: role["member_count"] for role in firm.app("ada").get(f"{firm.root}/roles/").data}
        assert roles["Reader"] == 1

        firm.ad.take("Directors", "dora")
        run(firm)
        assert firm.app("dora").get(f"{firm.root}/workspace-members/me/").data["rights"] == ["roles.watch"]

    def test_only_in_a_group_of_a_project(self, firm):
        firm.ad.person("new", mail="new@example.com")
        firm.ad.person("visitor", mail="visitor@example.com")
        firm.ad.put("A Team", "new")
        visitors = firm.ad.group("A Visitors", "visitor")
        turn_on(firm, project=False)
        assert put_project(firm, lead=[firm.ids.leads], member=[firm.ids.team], guest=[visitors]).status_code == 200
        run(firm)
        assert company_people(firm)["new"] == 15 and company_people(firm)["visitor"] == 5
        assert project_people(firm)["new"] == (15, False) and project_people(firm)["visitor"] == (5, False)

    def test_a_guest_of_the_company_is_one_in_projects(self, firm):
        firm.ad.put("A Leads", "gus")
        firm.ad.put("A Engineers", "gus")
        turn_on(firm)
        run(firm)
        assert project_people(firm)["gus"] == (5, False)

    def test_nested_and_primary_groups_count(self, firm):
        for name in ("deep", "primary"):
            firm.ad.person(name, mail=f"{name}@example.com")
        firm.ad.group("Deep", "deep")
        firm.ad.group("Middle", "Deep", rid=7001)
        firm.ad.put("Staff", "Middle")
        firm.ad.set("primary", primaryGroupID="7001")
        turn_on(firm, project=False)
        run(firm)
        assert company_people(firm)["deep"] == company_people(firm)["primary"] == 15
        staff = DirectoryGroup.objects.get(object_guid=firm.ids.staff)
        assert staff.member_count == 6

    def test_a_group_with_the_name_of_another_gives_nothing(self, firm):
        turn_on(firm, project=False)
        firm.ad.rename("Admins", "Old Admins")
        firm.ad.group("Admins", "max")
        assert run(firm).error is None
        assert company_people(firm)["ada"] == 20 and company_people(firm)["max"] == 15
        assert DirectoryGroup.objects.get(object_guid=firm.ids.admins).name == "Old Admins"

    def test_a_group_above_a_mapped_one_gives_nothing(self, firm):
        # Admins is in Everything: whoever is only in Everything is no admin
        firm.ad.group("Everything", "Admins", "max")
        turn_on(firm, project=False)
        run(firm)
        assert company_people(firm)["max"] == 15

    def test_new_accounts(self, firm):
        firm.ad.person("Wang (Ming)*", mail="Ming@Example.com", sn="Wang", givenName="Ming")
        firm.ad.put("Staff", "Wang (Ming)*")
        turn_on(firm)
        with patch("beehive.bgtasks.user_activation_email_task.user_activation_email.delay") as mail:
            run(firm)
        user = User.objects.get(email="ming@example.com")
        assert (user.first_name, user.last_name, user.display_name) == ("Ming", "Wang", "Wang (Ming)*")
        assert user.is_password_autoset and user.profile
        mail.assert_not_called()

    def test_other_projects_keep_their_members(self, firm):
        other = Project.objects.create(name="Case B", identifier="BBB", workspace=firm.workspace)
        for name, role in {"lea": 20, "otto": 15, "max": 15}.items():
            ProjectMember.objects.create(project=other, member=getattr(firm, name), role=role)
        turn_on(firm)
        run(firm)
        left = ProjectMember.objects.filter(project=other, is_active=True)
        assert {member.member.display_name for member in left} == {"lea", "max"}

    def test_the_queries_do_not_grow_with_unchanged_people(self, firm):
        def count():
            firm.ad.searches.clear()
            with CaptureQueriesContext(
                connection,
            ) as queries:
                assert run(firm).error is None
            return len(queries), len(firm.ad.searches)

        firm.ad.page_size = 1000
        turn_on(firm)
        run(firm)
        before = count()
        for number in range(30):
            firm.ad.person(f"p{number}", mail=f"p{number}@example.com")
            firm.ad.put("Staff", f"p{number}")
            firm.ad.put("A Team", f"p{number}")
        run(firm)
        assert count() == before


class TestGoing:
    def test_whoever_is_in_no_group_goes(self, firm):
        turn_on(firm)
        key, kept = session_of(firm.otto), session_of(firm.max)
        assert firm.v1("otto").get(f"{firm.v1_root}/projects/").status_code == 200
        run(firm)
        assert "otto" not in company_people(firm)
        assert not Session.objects.filter(session_key=key).exists()
        assert Session.objects.filter(session_key=kept).exists()
        assert firm.v1("otto").get(f"{firm.v1_root}/projects/").status_code == 403

    @pytest.mark.parametrize("how", ["taken out", "disabled", "deleted"])
    def test_going_and_coming_back(self, firm, how):
        turn_on(firm)
        run(firm)
        if how == "taken out":
            firm.ad.take("Staff", "sam")
            firm.ad.take("A Engineers", "sam")
        elif how == "disabled":
            firm.ad.set("sam", userAccountControl="514")
        else:
            firm.ad.remove("sam")
        run(firm)
        assert "sam" not in company_people(firm) and "sam" not in project_people(firm)
        member = firm.member("sam")
        assert (member.is_from_directory, member.directory_groups) == (False, [])
        assert not firm.in_project("sam").is_system_engineer
        if how == "deleted":
            return
        firm.ad.set("sam", userAccountControl="512")
        firm.ad.put("Staff", "sam")
        firm.ad.put("A Engineers", "sam")
        run(firm)
        assert company_people(firm)["sam"] == 15 and project_people(firm)["sam"] == (15, True)

    def test_who_is_in_another_workspace_stays_signed_in(self, firm):
        from beehive.db.models import Workspace

        other = Workspace.objects.create(name="Other", slug="other", owner=firm.otto)
        WorkspaceMember.objects.create(workspace=other, member=firm.otto, role=20)
        key = session_of(firm.otto)
        turn_on(firm)
        run(firm)
        assert Session.objects.filter(session_key=key).exists()
        assert WorkspaceMember.objects.get(workspace=other, member=firm.otto).is_active

    def test_a_project_without_lead_is_told_once(self, firm):
        turn_on(firm)
        run(firm)
        firm.ad.take("A Leads", "lea")
        for _ in range(3):
            run(firm)
        assert "lea" not in project_people(firm)
        told = Notification.objects.filter(data__kind="project_without_lead")
        assert {one.receiver.display_name for one in told} == {"ada", "dora", "finn"}
        assert told.count() == 3
        assert told[0].data["project"] == {"id": str(firm.project.id), "name": "Case A"}
        assert told[0].data["source"] == "directory" and told[0].triggered_by is None

    def test_the_last_platform_admin_stays(self, firm):
        firm.ad.put("Admins", "max")
        turn_on(firm)
        run(firm)
        User.objects.filter(id=firm.ada.id).update(last_login_time="2026-12-24T00:00:00Z")
        # Of two who would go, not the one who cannot sign in
        firm.ad.set("max", userAccountControl="514")
        firm.ad.take("Admins", "ada", "max")
        for _ in range(3):
            assert run(firm).error is None
        people = company_people(firm)
        assert people["ada"] == 20 and "max" not in people
        told = Notification.objects.filter(data__kind="last_admin_kept", receiver=firm.ada)
        assert told.count() == 1 and told[0].data["member"]["display_name"] == "ada"
        # They can repair it, and are managed by the groups again
        firm.ad.put("Admins", "dora")
        run(firm)
        assert company_people(firm)["dora"] == 20 and "ada" not in company_people(firm)

    def test_changes_are_logged_as_of_the_directory(self, firm):
        turn_on(firm)
        run(firm)
        WorkspaceChange.objects.all().delete()
        firm.ad.take("Directors", "finn")
        firm.ad.put("Admins", "finn")
        run(firm)
        [change] = WorkspaceChange.objects.filter(kind="member_role_changed")
        assert change.actor is None and change.data["source"] == "directory"
        assert (change.data["from"]["role"], change.data["to"]["role"]) == (15, 20)


class TestLogOfMembers:
    def entries(self, firm):
        """{name of the project or None: (added, removed)}, and forget them"""
        found = {}
        for change in WorkspaceChange.objects.filter(kind="directory_members_changed"):
            data = change.data
            assert change.actor is None and data["source"] == "directory"
            assert (data["added_count"], data["removed_count"]) == (len(data["added"]), len(data["removed"]))
            name = data["project"] and data["project"]["name"]
            assert name not in found
            found[name] = tuple([one["name"] for one in data[key]] for key in ("added", "removed"))
        WorkspaceChange.objects.all().delete()
        return found

    def test_who_came_and_who_left(self, firm):
        turn_on(firm)
        run(firm)
        assert self.entries(firm) == {None: ([], ["otto"]), "Case A": (["sue"], ["ada", "dora", "gus"])}
        run(firm)
        assert self.entries(firm) == {}
        # Another role is no coming or going
        firm.ad.put("Admins", "finn")
        firm.ad.put("A Leads", "max")
        run(firm)
        assert self.entries(firm) == {}

        firm.ad.person("new", mail="new@example.com")
        firm.ad.put("A Team", "new")
        firm.ad.take("A Team", "sue")
        firm.ad.set("gus", userAccountControl="514")
        run(firm)
        assert self.entries(firm) == {None: (["new"], ["gus"]), "Case A": (["new"], ["sue"])}
        firm.ad.set("gus", userAccountControl="512")
        firm.ad.put("A Team", "sue")
        run(firm)
        assert self.entries(firm) == {None: (["gus"], []), "Case A": (["sue"], [])}

    def test_at_sign_in(self, firm):
        turn_on(firm)
        run(firm)
        self.entries(firm)
        firm.ad.take("A Team", "max")
        firm.ad.take("Staff", "sue")
        guid = uuid.UUID(bytes_le=firm.ad.entries[firm.ad.dn("max")]["objectGUID"])
        apply_at_sign_in(User.objects.get(id=firm.max.id), guid)
        assert self.entries(firm) == {"Case A": ([], ["max"])}

    def test_at_most_a_hundred_names(self, firm):
        for number in range(103):
            firm.ad.person(f"p{number:03}", mail=f"p{number}@example.com")
            firm.ad.put("Staff", f"p{number:03}")
        turn_on(firm, project=False)
        run(firm)
        [change] = WorkspaceChange.objects.filter(kind="directory_members_changed")
        assert (len(change.data["added"]), change.data["added_count"]) == (100, 103)
        assert change.data["added"][0]["name"] == "p000"

    def test_who_sees_it(self, firm):
        turn_on(firm)
        run(firm)
        url = f"{firm.root}/changes/?kind=roles"
        allowed({"ada", "dora", "finn"}, lambda name: firm.app(name).get(url))
        kinds = [change["kind"] for change in firm.app("ada").get(url).data["results"]]
        assert kinds.count("directory_members_changed") == 2


class TestTrouble:
    @pytest.mark.parametrize(
        "error, code",
        [
            (LDAPSocketOpenError("down"), "DIRECTORY_UNREACHABLE"),
            (LDAPBindError("refused"), "DIRECTORY_REFUSED"),
        ],
    )
    def test_no_connection(self, firm, error, code):
        turn_on(firm)
        before = everything(firm)
        firm.ad.error = error
        sync = run(firm)
        assert sync.error == {"code": code} and sync.last_success_at is None
        assert everything(firm) == before

    @pytest.mark.parametrize("trouble", ["size", "cut", "no_control"])
    def test_an_answer_in_part_changes_nothing(self, firm, trouble):
        turn_on(firm)
        run(firm)
        firm.ad.take("Staff", "sue")
        firm.ad.person("new", mail="new@example.com")
        firm.ad.put("Staff", "new")
        firm.ad.searches.clear()
        with patch.object(directory_sync, "apply"):
            run(firm)
        before, searches = everything(firm), len(firm.ad.searches)
        assert searches > 10
        for number in range(searches):
            firm.ad.searches.clear()
            firm.ad.trouble = {number: trouble}
            assert run(firm).error == {"code": "DIRECTORY_UNREACHABLE"}, number
            assert everything(firm) == before, number
        firm.ad.trouble = {}
        assert run(firm).error is None
        assert "new" in company_people(firm) and "sue" in company_people(firm)

    def test_a_group_renamed_while_reading(self, firm):
        turn_on(firm)
        run(firm)
        before = everything(firm)
        firm.ad.searches.clear()
        firm.ad.before_search = lambda number: number == 1 and firm.ad.rename("Staff", "Everybody")
        firm.ad.page_size = 1000
        assert run(firm).error == {"code": "DIRECTORY_UNREACHABLE"}
        assert everything(firm) == before
        firm.ad.before_search = lambda number: None
        assert run(firm).error is None

    def test_a_flag_that_may_not_be_read(self, firm):
        turn_on(firm)
        before = everything(firm)
        del firm.ad.entries[firm.ad.dn("max")]["userAccountControl"]
        assert run(firm).error == {"code": "DIRECTORY_UNREACHABLE"}
        assert everything(firm) == before

    def test_another_kind_of_server(self, firm):
        turn_on(firm)
        firm.ad.capabilities = []
        assert run(firm).error == {"code": "DIRECTORY_UNREACHABLE"}

    def test_an_unexpected_error_undoes_the_step(self, firm):
        turn_on(firm)
        before = everything(firm)
        with patch.object(directory_sync, "end_sessions", side_effect=RuntimeError):
            assert run(firm).error == {"code": "FAILED"}
        assert everything(firm) == before

    def test_the_mapping_changes_while_reading(self, firm):
        turn_on(firm, project=False)
        done = []

        def change(number):
            if not done:
                done.append(DirectoryGroupRole.objects.filter(kind="guest").delete(soft=False))

        firm.ad.before_search = change
        assert run(firm).error is None
        assert "gus" not in company_people(firm)

    def test_turned_off_while_reading(self, firm):
        turn_on(firm)
        before = everything(firm)
        firm.ad.before_search = lambda number: DirectorySync.objects.update(enabled=False)
        assert run(firm).error is None
        assert everything(firm) == before

    def test_nothing_happens_while_it_is_off(self, firm):
        put(firm, enabled=False)
        before = everything(firm)
        run(firm)
        apply_at_sign_in(firm.max, uuid.uuid4())
        assert everything(firm) == before


class TestMissingGroups:
    @pytest.fixture
    def running(self, firm):
        turn_on(firm)
        run(firm)
        DirectorySync.objects.update(last_success_at=None)
        return firm

    def error(self, firm, *names):
        sync = run(firm)
        assert sync.error == {"code": "GROUP_NOT_FOUND", "groups": list(names)}
        answer = firm.app("ada").get(firm.directory).data
        assert (answer["status"], answer["error"]) == ("idle", sync.error) and answer["last_success_at"]

    def test_of_a_project_freezes_only_that(self, running):
        other = Project.objects.create(name="Case B", identifier="BBB", workspace=running.workspace)
        assert put_project(running, project=other, lead=[running.ids.leads]).status_code == 200
        running.ad.person("ext", mail="ext@example.com")
        running.ad.put("A Team", "ext")
        run(running)
        members = list(ProjectMember.objects.filter(project=running.project).order_by("id").values())
        running.ad.remove("A Team")
        running.ad.take("A Leads", "lea")
        running.ad.put("A Leads", "dora")
        # In no group of the company any more, but still in the project
        running.ad.take("Staff", "max")
        running.ad.take("Directors", "finn")
        running.ad.person("new", mail="new@example.com")
        running.ad.put("A Engineers", "new")
        self.error(running, "A Team")
        assert list(ProjectMember.objects.filter(project=running.project).order_by("id").values()) == members
        people = company_people(running)
        assert people["ext"] == people["max"] == 15 and not {"finn", "new"} & set(people)
        leads = ProjectMember.objects.filter(project=other, is_active=True)
        assert [member.member.display_name for member in leads] == ["dora"]
        [team] = [
            one["groups"][0]
            for one in running.app("ada")
            .get(f"{running.root}/projects/{running.project.id}/directory/")
            .data["mappings"]
            if one["role"] == "member"
        ]
        assert team["error"] == "GROUP_NOT_FOUND"
        before = everything(running)
        self.error(running, "A Team")
        assert everything(running) == before

    def test_of_a_project_keeps_no_higher_role(self, running):
        running.ad.put("Admins", "max")
        run(running)
        assert company_people(running)["max"] == 20
        running.ad.remove("A Team")
        running.ad.take("Admins", "max")
        running.ad.take("Staff", "max")
        self.error(running, "A Team")
        assert company_people(running)["max"] == 15 and project_people(running)["max"] == (15, False)

    @pytest.mark.parametrize("group", ["A Team", "Guests"])
    @pytest.mark.parametrize("how", ["disabled", "deleted"])
    def test_ended_accounts_go_all_the_same(self, running, group, how):
        running.ad.remove(group)
        if how == "disabled":
            running.ad.set("max", userAccountControl="514")
        else:
            running.ad.remove("max")
        self.error(running, group)
        assert "max" not in company_people(running) and "max" not in project_people(running)

    def test_of_the_company_leaves_its_roles(self, running):
        # By hand, and without an account in the directory
        WorkspaceMember.objects.filter(member=running.otto).update(is_active=True)
        running.ad.remove("Directors")
        running.ad.put("Admins", "sue")
        running.ad.take("Staff", "lea", "sam")
        running.ad.take("A Leads", "lea")
        running.ad.put("A Leads", "sam")
        before = company_people(running)
        self.error(running, "Directors")
        assert company_people(running) == before and "otto" in before
        assert running.member("dora").custom_role == running.director
        assert "lea" not in project_people(running) and project_people(running)["sam"] == (20, True)

    def test_an_answer_in_part_still_changes_nothing(self, running):
        running.ad.remove("Directors")
        running.ad.remove("max")
        before = everything(running)
        running.ad.searches.clear()
        with patch.object(directory_sync, "apply"):
            run(running)
        searches = len(running.ad.searches)
        for number in range(searches):
            running.ad.searches.clear()
            running.ad.trouble = {number: "size"}
            assert run(running).error == {"code": "DIRECTORY_UNREACHABLE"}, number
            assert everything(running) == before, number

    def test_nothing_of_all_is_there(self, running):
        before = everything(running)
        running.ad.entries.clear()
        assert run(running).error == {"code": "DIRECTORY_UNREACHABLE"}
        assert everything(running) == before

    def test_archived_projects_are_left_alone(self, running):
        running.project.archived_at = "2026-12-24"
        running.project.save()
        running.ad.remove("A Team")
        running.ad.take("A Leads", "lea")
        before = project_people(running)
        assert run(running).error is None
        assert project_people(running) == before

    def test_at_sign_in(self, running):
        running.ad.remove("A Team")
        running.ad.take("Staff", "max")
        guid = uuid.UUID(bytes_le=running.ad.entries[running.ad.dn("max")]["objectGUID"])
        apply_at_sign_in(User.objects.get(id=running.max.id), guid)
        assert company_people(running)["max"] == 15 and "max" in project_people(running)
        running.ad.remove("Guests")
        running.ad.put("Admins", "max")
        apply_at_sign_in(User.objects.get(id=running.max.id), guid)
        assert company_people(running)["max"] == 15

    def test_the_mapping_can_be_repaired(self, running):
        for name in ("Guests", "A Team"):
            running.ad.remove(name)
        extra = running.ad.group("Extra", "max")
        # The others can be changed, the missing one removed, but not chosen anew
        more = [*running.mappings, mapping("member", extra)]
        assert put(running, more).status_code == 200
        preview = running.app("ada").post(f"{running.directory}preview/", {"mappings": more}, format="json")
        assert preview.status_code == 200 and preview.data["removed"] == [] and preview.data["has_admin"]
        again = [*more, mapping("member", running.ids.guests)]
        assert put(running, again).data["groups"] == ["Guests"]
        fewer = [one for one in more if one["role"]["kind"] != "guest"]
        assert put(running, fewer).status_code == 200
        groups = {"lead": [running.ids.leads], "member": [running.ids.team]}
        assert put_project(running, **groups).status_code == 200
        assert put_project(running, **groups, guest=[running.ids.team]).data["code"] == "GROUP_NOT_FOUND"
        assert put_project(running, lead=[running.ids.leads]).status_code == 200
        assert run(running).error is None
        assert "gus" not in company_people(running)
        # Turning it on again needs all of them
        assert put(running, fewer, enabled=False).status_code == 200
        running.ad.remove("Staff")
        assert put(running, fewer).data["groups"] == ["Staff"]

    def test_a_missing_group_of_admins(self, running):
        running.ad.remove("Admins")
        self.error(running, "Admins")
        assert company_people(running)["ada"] == 20
        assert put(running, running.mappings[1:]).data["code"] == "NO_ADMIN"
        assert put(running, running.mappings[:3]).status_code == 200


class TestAccounts:
    def test_the_guid_outlives_the_mail(self, firm):
        turn_on(firm)
        run(firm)
        firm.ad.set("max", mail="max.new@example.com")
        # Somebody else gets the old address
        firm.ad.person("max two", mail=firm.max.email)
        firm.ad.put("Admins", "max two")
        sync = run(firm)
        assert sync.skipped == [{"name": "max two", "reason": "ACCOUNT_TAKEN"}]
        assert company_people(firm)["max"] == 15
        assert not User.objects.filter(email="max.new@example.com").exists()

    def test_two_people_with_one_mail_are_both_skipped(self, firm):
        firm.ad.person("a twin", mail="twin@example.com")
        firm.ad.put("Staff", "a twin")
        # Not in any group, and by the other attribute
        firm.ad.person("b twin", userPrincipalName="twin@example.com")
        turn_on(firm)
        assert run(firm).skipped == [{"name": "a twin", "reason": "ACCOUNT_TAKEN"}]
        assert not User.objects.filter(email="twin@example.com").exists()

    def test_who_is_never_matched(self, firm):
        UserFactory(email="bot@example.com", username="bot", is_bot=True)
        UserFactory(email="gone@example.com", username="gone", is_active=False)
        for name, mail in {"a bot": "bot@example.com", "gone": "gone@example.com", "none": None, "odd": "no"}.items():
            firm.ad.person(name, mail=mail)
            firm.ad.put("Staff", name)
        turn_on(firm)
        assert run(firm).skipped == [
            {"name": "none", "reason": "NO_MAIL"},
            {"name": "odd", "reason": "NO_MAIL"},
            {"name": "a bot", "reason": "ACCOUNT_TAKEN"},
            {"name": "gone", "reason": "ACCOUNT_TAKEN"},
        ]

    def test_an_unproven_account_loses_its_password(self, firm):
        firm.max.set_password("chosen-by-a-stranger")
        firm.max.is_email_verified = False
        firm.max.save()
        key = session_of(firm.max)
        turn_on(firm)
        run(firm)
        firm.max.refresh_from_db()
        assert not firm.max.check_password("chosen-by-a-stranger") and firm.max.is_email_verified
        assert not Session.objects.filter(session_key=key).exists()

    def test_the_guid_can_be_neither_read_nor_set_by_people(self, firm):
        response = firm.app("max").patch("/api/users/me/", {"directory_guid": str(uuid.uuid4())}, format="json")
        assert "directory_guid" not in response.data
        firm.max.refresh_from_db()
        assert firm.max.directory_guid is None


class TestSignIn:
    def guid(self, firm, name):
        return uuid.UUID(bytes_le=firm.ad.entries[firm.ad.dn(name)]["objectGUID"])

    def test_only_this_person(self, firm):
        turn_on(firm)
        run(firm)
        firm.ad.group("Nested", "max", rid=7002)
        firm.ad.put("Admins", "Nested")
        firm.ad.take("Staff", "sue")
        firm.ad.take("A Team", "sue", "max")
        apply_at_sign_in(User.objects.get(id=firm.max.id), self.guid(firm, "max"))
        assert company_people(firm)["max"] == 20 and "max" not in project_people(firm)
        assert company_people(firm)["sue"] == 15 and "sue" in project_people(firm)

    def test_the_primary_group(self, firm):
        firm.ad.group("Primary", rid=7003)
        firm.ad.put("Admins", "Primary")
        firm.ad.set("max", primaryGroupID="7003")
        turn_on(firm)
        apply_at_sign_in(firm.max, self.guid(firm, "max"))
        assert company_people(firm)["max"] == 20

    def test_in_no_group(self, firm):
        firm.ad.person("otto", mail=firm.otto.email)
        turn_on(firm)
        apply_at_sign_in(firm.otto, self.guid(firm, "otto"))
        assert "otto" not in company_people(firm) and "gus" in company_people(firm)

    def test_trouble_changes_nothing(self, firm):
        turn_on(firm)
        run(firm)
        firm.ad.take("Staff", "max")
        user, before = User.objects.get(id=firm.max.id), everything(firm)
        for number in range(4):
            firm.ad.searches.clear()
            firm.ad.trouble = {number: "cut"}
            apply_at_sign_in(user, self.guid(firm, "max"))
            assert everything(firm) == before, number

    def test_a_slow_directory_holds_nobody_up(self, firm, monkeypatch):
        from beehive.authentication.provider.credentials import directory as reading
        from beehive.authentication.provider.credentials.ldap import SIGN_IN_SECONDS

        turn_on(firm)
        run(firm)
        firm.ad.take("Staff", "max")
        user, before = User.objects.get(id=firm.max.id), everything(firm)
        now = [100.0]
        monkeypatch.setattr(reading, "time", SimpleNamespace(monotonic=lambda: now[0]))

        def slow(number):
            now[0] += 4.9

        firm.ad.before_search = slow
        apply_at_sign_in(user, self.guid(firm, "max"), deadline=now[0] + SIGN_IN_SECONDS)
        assert now[0] <= 100 + SIGN_IN_SECONDS
        assert everything(firm) == before
        assert firm.ad.timeouts[-1] == 5
        # The sync in the background has the time
        assert run(firm).error is None and firm.ad.timeouts[-1] == 60

    def test_through_the_form(self, firm, client):
        from django.core.cache import cache
        from django.utils import timezone

        from beehive.license.models import Instance
        from beehive.tests.directory import PASSWORD

        cache.delete_pattern("throttle_authentication_*")
        Instance.objects.create(
            instance_name="Test",
            instance_id="test",
            current_version="1.0.0",
            domain="http://localhost:8000",
            last_checked_at=timezone.now(),
            is_setup_done=True,
        )
        turn_on(firm)
        run(firm)

        def sign_in(email):
            client.logout()
            response = client.post(
                "/auth/sign-in/", {"email": email, "password": PASSWORD}, HTTP_USER_AGENT="Mozilla/5.0"
            )
            assert response.status_code == 302
            return client.session.get("_auth_user_id")

        # By the new address into the same account, and not by the old one into that of somebody else
        firm.ad.set("max", mail="max.new@example.com")
        assert sign_in("max.new@example.com") == str(firm.max.id)
        firm.ad.person("max two", mail=firm.max.email)
        assert sign_in(firm.max.email) is None
        # New, and into the workspace at once
        firm.ad.person("new", mail="new@example.com")
        firm.ad.put("Staff", "new")
        assert sign_in("new@example.com") == str(User.objects.get(email="new@example.com").id)
        assert company_people(firm)["new"] == 15

        # The names are those of the directory at once, for new accounts and for those there are
        def names(user):
            user = User.objects.get(id=user.id)
            return user.display_name, user.first_name, user.last_name

        firm.ad.person("wang", mail="wang@example.com", displayName="王小明", givenName="小明", sn="王")
        firm.ad.put("Staff", "wang")
        sign_in("wang@example.com")
        wang = User.objects.get(email="wang@example.com")
        assert names(wang) == ("王小明", "小明", "王") and wang.directory_guid
        firm.ad.set("wang", displayName="王大明", givenName="大明")
        # Also while the groups cannot be read
        firm.ad.searches.clear()
        firm.ad.trouble = {1: "cut"}
        sign_in("wang@example.com")
        assert names(wang) == ("王大明", "大明", "王")
        firm.ad.trouble = {}
        # And while the sync is off
        assert put(firm, enabled=False).status_code == 200
        firm.ad.set("wang", displayName="David Wang", givenName="", sn="")
        sign_in("wang@example.com")
        assert names(wang) == ("David Wang", "大明", "王")
        cache.delete_pattern("throttle_authentication_*")


class TestByHand:
    @pytest.fixture
    def running(self, firm):
        turn_on(firm)
        run(firm)
        return firm

    def refused(self, response):
        assert response.status_code == 409, getattr(response, "data", None)
        assert response.data["code"] == "FROM_DIRECTORY"

    def test_refused_in_the_app_and_v1(self, running):
        app = running.app("ada")
        member, project_member = running.member("max"), running.in_project("max")
        before = everything(running)
        self.refused(app.patch(f"{running.root}/members/{member.id}/", {"role": 5}, format="json"))
        self.refused(app.delete(f"{running.root}/members/{member.id}/"))
        self.refused(running.app("max").post(f"{running.root}/members/leave/"))
        self.refused(running.app("max").post(f"{running.url}/members/leave/"))
        # Whoever leads the project
        app, v1 = running.app("lea"), running.v1("lea")
        for client, root in ((app, f"{running.url}/members"), (v1, f"{running.v1_url}/members")):
            self.refused(client.patch(f"{root}/{project_member.id}/", {"role": 5}, format="json"))
            self.refused(client.delete(f"{root}/{project_member.id}/"))
        engineer = {"is_system_engineer": True}
        self.refused(app.patch(f"{running.url}/members/{project_member.id}/", engineer, format="json"))
        assert everything(running)[:2] == before[:2]

    def test_who_was_added_by_hand_lasts_until_the_next_run(self, running):
        dora = running.app("lea").post(
            f"{running.url}/members/", {"members": [{"member_id": str(running.dora.id), "role": 15}]}, format="json"
        )
        assert dora.status_code == 201, dora.data
        assert "dora" in project_people(running)
        run(running)
        assert "dora" not in project_people(running)

    def test_nobody_joins_by_themselves(self, running):
        running.project.network = 2
        running.project.save()
        url = f"/api/users/me/workspaces/{running.slug}/projects/invitations/"
        response = running.app("ada").post(url, {"project_ids": [str(running.project.id)]}, format="json")
        assert response.status_code == 403 and response.data["code"] == "FROM_DIRECTORY"
        assert "ada" not in project_people(running)

    @pytest.mark.parametrize(
        "network, status, error",
        [
            (0, 403, "You do not have permission"),
            (2, 409, "You are not a member of this project"),
        ],
    )
    def test_who_is_not_in_a_project_is_told_whether_groups_decide(self, running, network, status, error):
        other = Project.objects.create(name="Case B", identifier="BBB", workspace=running.workspace)
        Project.objects.update(network=network)

        def answer(project):
            response = running.app("dora").get(f"{running.root}/projects/{project.id}/")
            assert response.status_code == status
            return response.data

        # And nothing else of the project
        assert answer(running.project) == {"error": error, "has_directory_groups": True}
        assert answer(other) == {"error": error, "has_directory_groups": False}
        # The groups stay chosen while it is off, but decide nothing
        assert put(running, enabled=False).status_code == 200
        assert answer(running.project) == {"error": error, "has_directory_groups": False}

    def test_projects_without_groups_are_joined_as_before(self, running):
        """The sync leaves them alone, so only their people decide who is in them"""
        project = Project.objects.create(name="Case B", identifier="BBB", workspace=running.workspace, network=0)
        url = f"/api/users/me/workspaces/{running.slug}/projects/invitations/"
        body = {"project_ids": [str(project.id)]}
        found = {
            one["name"]: one["can_join"]
            for one in running.app("ada").get(f"{running.root}/projects-overview/").data["projects"]
        }
        assert found == {"Case A": False, "Case B": True}
        # Private, so it takes the right
        assert running.app("max").post(url, body, format="json").status_code == 403
        assert running.app("ada").post(url, body, format="json").status_code == 201
        run(running)
        assert ProjectMember.objects.get(project=project, member=running.ada).is_active
        # Not together with one that has groups
        both = {"project_ids": [str(project.id), str(running.project.id)]}
        response = running.app("dora").post(url, both, format="json")
        assert response.status_code == 403 and response.data["code"] == "FROM_DIRECTORY"
        assert not ProjectMember.objects.filter(project=project, member=running.dora).exists()

    def test_off_again(self, running):
        before = company_people(running), project_people(running)
        running.ad.error = LDAPSocketOpenError("down")
        response = running.app("ada").put(running.directory, {"enabled": False}, format="json")
        assert response.status_code == 200 and response.data["enabled"] is False
        assert len(response.data["mappings"]) == 4
        assert (company_people(running), project_people(running)) == before
        assert not WorkspaceMember.objects.filter(is_from_directory=True).exists()
        member = running.member("max")
        response = running.app("ada").patch(f"{running.root}/members/{member.id}/", {"role": 5}, format="json")
        assert response.status_code == 200, response.data

    def test_a_project_without_groups_again(self, running):
        before = project_people(running)
        response = running.app("ada").put(running.of_project, {"mappings": []}, format="json")
        assert response.status_code == 200 and response.data["mappings"] == []
        run(running)
        assert project_people(running) == before
        assert not running.in_project("max").is_from_directory

    def test_a_role_of_a_group_cannot_be_deleted(self, running):
        running.ad.take("Directors", "dora", "finn")
        run(running)
        response = running.app("ada").delete(f"{running.root}/roles/{running.director.id}/")
        assert response.status_code == 409 and response.data["code"] == "ROLE_IN_USE"


class TestApi:
    def test_who_may(self, firm):
        turn_on(firm)
        admins, creators = {"ada"}, {"ada", "dora", "finn"}
        allowed(admins, lambda name: firm.app(name).get(firm.directory))
        allowed(admins, lambda name: put(firm, name=name))
        allowed(admins, lambda name: firm.app(name).post(f"{firm.directory}sync/"))
        body = {"mappings": firm.mappings}
        allowed(admins, lambda name: firm.app(name).post(f"{firm.directory}preview/", body, format="json"))
        allowed(creators, lambda name: firm.app(name).get(f"{firm.directory}groups/"))
        allowed(creators, lambda name: put_project(firm, name))
        allowed(creators | {"sam", "lea", "max"}, lambda name: firm.app(name).get(firm.of_project))

    def test_groups_are_found_by_name(self, firm):
        firm.ad.group("A (odd)*\\ name")
        url = f"{firm.directory}groups/"
        found = firm.app("ada").get(url, {"search": "(ODD)*\\"}).data
        assert [group["name"] for group in found] == ["A (odd)*\\ name"]
        assert set(found[0]) == {"id", "name", "dn"}
        assert firm.app("ada").get(url, {"search": ")(cn=*"}).data == []
        for number in range(60):
            firm.ad.group(f"many {number}")
        assert len(firm.app("ada").get(url, {"search": "many"}).data) == 50
        firm.ad.error = LDAPBindError("svc-password refused")
        response = firm.app("ada").get(url)
        assert response.status_code == 400 and response.data["code"] == "DIRECTORY_REFUSED"
        assert "svc" not in str(response.data)

    def test_what_is_answered(self, firm, django_capture_on_commit_callbacks):
        assert firm.app("ada").get(firm.directory).data == {
            "available": True,
            "enabled": False,
            "status": "idle",
            "last_run_at": None,
            "last_success_at": None,
            "error": None,
            "skipped": [],
            "last_run": None,
            "mappings": [],
        }
        with django_capture_on_commit_callbacks(execute=True):
            answer = put(firm).data
        assert (answer["enabled"], answer["status"]) == (True, "running")
        firm.queued.assert_called_once_with(str(firm.workspace.id), "settings")
        assert [one["role"]["kind"] for one in answer["mappings"]] == ["admin", "custom", "member", "guest"]
        assert answer["mappings"][0]["groups"] == [
            {
                "id": str(firm.ids.admins),
                "name": "Admins",
                "dn": "CN=Admins,DC=example,DC=test",
                "member_count": None,
                "error": None,
            }
        ]
        run(firm)
        answer = firm.app("ada").get(firm.directory).data
        assert answer["status"] == "idle" and answer["last_success_at"]
        assert answer["mappings"][0]["groups"][0]["member_count"] == 1
        changes = firm.app("ada").get(f"{firm.root}/changes/", {"kind": "roles"})
        assert changes.status_code == 200
        [change] = WorkspaceChange.objects.filter(kind="directory_changed")
        assert change.actor == firm.ada and change.data["enabled"] == {"from": False, "to": True}
        assert {
            "role": {
                "kind": "custom",
                "custom_role": str(firm.director.id),
                "key": firm.director.key,
                "name": firm.director.name,
            },
            "group": "Directors",
        } in change.data["added"]

    def test_a_platform_admin_must_be_left(self, firm):
        for mappings in ([], firm.mappings[1:]):
            response = put(firm, mappings)
            assert response.status_code == 400 and response.data["code"] == "NO_ADMIN"
        firm.ad.set("ada", userAccountControl="514")
        assert put(firm).data["code"] == "NO_ADMIN"
        # Skipped people are none
        firm.ad.person("nobody")
        firm.ad.put("Admins", "nobody")
        assert put(firm).data["code"] == "NO_ADMIN"
        assert not DirectoryGroupRole.objects.exists()
        assert put(firm, enabled=False).status_code == 200

    def test_what_is_refused(self, firm):
        unknown = uuid.uuid4()
        response = put(firm, [mapping("admin", unknown)])
        assert response.status_code == 400
        assert (response.data["code"], response.data["groups"]) == ("GROUP_NOT_FOUND", [str(unknown)])
        for wrong in (
            "x",
            [1],
            [{"role": {"kind": "lead"}, "group_ids": []}],
            [{"role": {"kind": "admin"}}],
            [{"role": {"kind": "custom", "custom_role": "x"}, "group_ids": []}],
            [{"role": {"kind": []}, "group_ids": []}],
            [{"role": {"kind": "admin"}, "group_ids": ["x"]}],
        ):
            assert put(firm, wrong).data["code"] == "INVALID", wrong
        assert put_project(firm).data["code"] == "DIRECTORY_OFF"
        assert firm.app("ada").post(f"{firm.directory}sync/").data["code"] == "DIRECTORY_OFF"
        turn_on(firm, project=False)
        assert put_project(firm, member=[firm.ids.team]).data["code"] == "NO_LEAD_GROUP"
        firm.ad.error = LDAPSocketOpenError("down")
        assert put_project(firm).data["code"] == "DIRECTORY_UNREACHABLE"

    def test_the_preview_tells_what_the_run_does(self, firm):
        firm.ad.person("new", mail="new@example.com")
        firm.ad.person("none")
        firm.ad.put("Staff", "new", "none")
        firm.ad.take("Staff", "lea")
        firm.ad.take("Directors", "finn")
        firm.ad.put("Admins", "finn")
        before = everything(firm)
        response = firm.app("ada").post(f"{firm.directory}preview/", {"mappings": firm.mappings}, format="json")
        assert response.status_code == 200, response.data
        answer = response.data
        assert everything(firm) == before
        assert answer["has_admin"] is True
        assert answer["added"] == [{"name": "new", "email": "new@example.com"}]
        director = {"key": firm.director.key, "name": firm.director.name}
        assert answer["changed"] == [
            {
                "name": "finn",
                "email": "finn@example.com",
                "from": {"role": 15, "custom_roles": [director]},
                "to": {"role": 20, "custom_roles": []},
            }
        ]
        assert {one["name"]: one["projects_led"] for one in answer["removed"]} == {"lea": ["Case A"], "otto": []}
        assert answer["skipped"] == [{"name": "none", "reason": "NO_MAIL"}]
        assert [one["role"]["kind"] for one in answer["roles"]] == ["admin", "custom", "member", "guest"]

        turn_on(firm, project=False)
        run(firm)
        people = company_people(firm)
        assert "new" in people and people["finn"] == 20 and not {"lea", "otto"} & set(people)

    def preview(self, firm):
        response = firm.app("ada").post(f"{firm.directory}preview/", {"mappings": firm.mappings}, format="json")
        assert response.status_code == 200, response.data
        return response.data

    def test_the_preview_names_who_stays_for_a_project(self, firm):
        assert self.preview(firm)["staying"] == []
        turn_on(firm)
        run(firm)
        other = Project.objects.create(name="Case B", identifier="BBB", workspace=firm.workspace)
        assert put_project(firm, project=other, lead=[firm.ids.leads], member=[firm.ids.team]).status_code == 200
        run(firm)
        # Only in groups of projects: sue and max in both, a guest, and somebody who has no account yet
        firm.ad.take("Staff", "sue", "max")
        firm.ad.person("visitor", mail="visitor@example.com")
        firm.ad.person("new", mail="new@example.com")
        firm.ad.put("A Team", "new")
        visitors = firm.ad.group("Visitors", "visitor")
        assert put_project(firm, project=other, lead=[firm.ids.leads], guest=[visitors]).status_code == 200
        before = everything(firm)
        answer = self.preview(firm)
        assert everything(firm) == before
        case_a = {"id": str(firm.project.id), "name": "Case A"}
        case_b = {"id": str(other.id), "name": "Case B"}
        member, guest = {"role": 15, "custom_roles": []}, {"role": 5, "custom_roles": []}
        assert answer["staying"] == [
            {"name": "max", "email": "max@example.com", "role": member, "projects": [case_a]},
            {"name": "new", "email": "new@example.com", "role": member, "projects": [case_a]},
            {"name": "sue", "email": "sue@example.com", "role": member, "projects": [case_a]},
            {"name": "visitor", "email": "visitor@example.com", "role": guest, "projects": [case_b]},
        ]
        assert answer["removed"] == []

        # With those in the groups of the company, it is everybody the run leaves
        listed = {person["name"] for role in answer["roles"] for person in role["people"]}
        run(firm)
        assert set(company_people(firm)) == listed | {"max", "new", "sue", "visitor"}

    def test_the_preview_names_several_projects_in_order(self, firm):
        turn_on(firm)
        other = Project.objects.create(name="Another", identifier="BBB", workspace=firm.workspace)
        assert put_project(firm, project=other, lead=[firm.ids.leads], member=[firm.ids.team]).status_code == 200
        firm.ad.take("Staff", "max")
        [staying] = self.preview(firm)["staying"]
        assert [project["name"] for project in staying["projects"]] == ["Another", "Case A"]

    def test_the_preview_names_who_a_missing_group_keeps(self, firm):
        turn_on(firm)
        run(firm)
        firm.ad.remove("A Team")
        firm.ad.take("Staff", "max")
        [staying] = self.preview(firm)["staying"]
        assert (staying["name"], staying["role"]["role"]) == ("max", 15)
        assert [project["name"] for project in staying["projects"]] == ["Case A"]

        # One of the company keeps everybody, with the role they have, and also who is in no group at all
        WorkspaceMember.objects.filter(member=firm.otto).update(is_active=True)
        firm.ad.remove("Directors")
        answer = self.preview(firm)
        found = {
            one["name"]: (one["role"], [project["name"] for project in one["projects"]]) for one in answer["staying"]
        }
        director = {"role": 15, "custom_roles": [{"key": firm.director.key, "name": firm.director.name}]}
        member = {"role": 15, "custom_roles": []}
        assert found == {
            "dora": (director, []),
            "finn": (director, []),
            "max": (member, ["Case A"]),
            "otto": (member, []),
        }
        assert answer["removed"] == []

    def test_a_new_project_with_groups(self, firm):
        turn_on(firm, project=False)
        run(firm)
        url = f"{firm.root}/projects/"
        body = {"name": "Case C", "identifier": "CCC"}
        body["directory_mappings"] = [{"role": "member", "group_ids": [str(firm.ids.team)]}]
        assert firm.app("dora").post(url, body, format="json").data["code"] == "NO_LEAD_GROUP"
        assert not Project.objects.filter(name="Case C").exists()
        body["directory_mappings"].append({"role": "lead", "group_ids": [str(firm.ids.leads)]})
        response = firm.app("dora").post(url, body, format="json")
        assert response.status_code == 201, response.data
        assert response.data["has_directory_groups"] is True
        run(firm)
        members = ProjectMember.objects.filter(project_id=response.data["id"], is_active=True)
        assert {member.member.display_name: member.role for member in members} == {"lea": 20, "max": 15, "sue": 15}
        change = WorkspaceChange.objects.get(kind="directory_project_changed")
        assert {"role": "lead", "group": "A Leads"} in change.data["added"]
        # Who has made it still manages its groups
        project = Project.objects.get(name="Case C")
        assert put_project(firm, "dora", project, lead=[firm.ids.engineers]).status_code == 200

    def test_the_project_has_a_name_for_who_is_not_in_it(self, firm):
        firm.project.logo_props = {"in_use": "emoji"}
        firm.project.save()
        expected = {"id": str(firm.project.id), "name": "Case A", "logo_props": {"in_use": "emoji"}}
        assert firm.app("finn").get(firm.of_project).data["project"] == expected
        turn_on(firm, project=False)
        assert put_project(firm, "finn").data["project"] == expected

    def test_the_members_say_where_they_are_from(self, firm):
        turn_on(firm)
        run(firm)
        for name, visible in {"max": True, "gus": False}.items():
            for member in firm.app(name).get(f"{firm.root}/members/").data:
                assert ("directory_groups" in member) is visible
        member = next(one for one in firm.app("max").get(f"{firm.url}/members/").data if one["member"] == firm.lea.id)
        assert (member["is_from_directory"], member["directory_groups"]) == (True, ["A Leads"])


class TestLeadsOfAProject:
    @pytest.fixture
    def running(self, firm):
        turn_on(firm)
        run(firm)
        return firm

    def refused(self, response):
        assert response.status_code == 400 and response.data["code"] == "NO_LEAD_PERSON", response.data
        assert response.data["error"]

    def test_somebody_must_be_able_to_lead(self, running):
        ad = running.ad
        UserFactory(email="taken@example.com", username="taken", is_active=False)
        ad.person("disabled", mail="disabled@example.com", userAccountControl="514")
        ad.person("no mail")
        ad.person("taken", mail="taken@example.com")
        empty = ad.group("Empty")
        nobody = ad.group("Nobody", "disabled", "no mail", "taken")
        before = everything(running), rows(running)
        self.refused(put_project(running, lead=[empty], member=[running.ids.team]))
        self.refused(put_project(running, lead=[empty, nobody]))
        assert (everything(running), rows(running)) == before
        # One person in one of them is enough, also within another group or without an account
        ad.person("new", mail="new@example.com")
        ad.group("Inner", "new")
        ad.put("Nobody", "Inner")
        assert put_project(running, lead=[empty, nobody]).status_code == 200

    def test_a_group_that_became_empty_later(self, running):
        running.ad.take("A Leads", "lea")
        assert run(running).error is None
        assert "lea" not in project_people(running)
        # The other groups can still be changed
        assert put_project(running, lead=[running.ids.leads], member=[running.ids.staff]).status_code == 200
        # But not to other leads who are nobody
        self.refused(put_project(running, lead=[running.ids.leads, running.ad.group("Empty")]))
        assert put_project(running, lead=[running.ids.engineers]).status_code == 200

    def test_a_missing_group_of_leads_is_not_an_empty_one(self, running):
        running.ad.remove("A Leads")
        empty = running.ad.group("Empty")
        assert put_project(running, lead=[running.ids.leads, empty]).status_code == 200
        self.refused(put_project(running, lead=[empty]))

    def test_without_the_directory(self, running):
        before = rows(running)
        running.ad.error = LDAPSocketOpenError("down")
        assert put_project(running, lead=[running.ids.staff]).data["code"] == "DIRECTORY_UNREACHABLE"
        # Groups that are chosen already are nothing to ask for
        both = {"lead": [running.ids.leads], "engineer": [running.ids.engineers]}
        assert rows(running) == before
        assert put_project(running, **both).status_code == 200
        response = running.app("ada").put(running.of_project, {"mappings": []}, format="json")
        assert response.status_code == 200 and response.data["mappings"] == []

    @pytest.mark.parametrize("trouble", ["size", "cut", "no_control"])
    def test_an_answer_in_part(self, running, trouble):
        before = rows(running)
        running.ad.searches.clear()
        assert put_project(running, lead=[running.ids.staff]).status_code == 200
        searches = len(running.ad.searches)
        assert put_project(running).status_code == 200
        for number in range(searches):
            running.ad.searches.clear()
            running.ad.trouble = {number: trouble}
            response = put_project(running, lead=[running.ids.staff])
            assert response.data["code"] == "DIRECTORY_UNREACHABLE", number
            assert rows(running) == before, number

    def test_a_new_project(self, running):
        empty = running.ad.group("Empty")
        body = {
            "name": "Case C",
            "identifier": "CCC",
            "directory_mappings": [{"role": "lead", "group_ids": [str(empty)]}],
        }
        self.refused(running.app("dora").post(f"{running.root}/projects/", body, format="json"))
        assert not Project.objects.filter(name="Case C").exists()


class TestNames:
    def names(self, email):
        user = User.objects.get(email=email)
        return user.display_name, user.first_name, user.last_name

    def test_which_name(self, firm):
        people = {
            "given": ({"displayName": "王小明 (IT)", "givenName": "小明", "sn": "王"}, "王小明 (IT)"),
            "cjk": ({"displayName": None, "givenName": "小明", "sn": "王"}, "王小明"),
            "mixed": ({"displayName": None, "givenName": "Ming", "sn": "王"}, "王Ming"),
            "latin": ({"displayName": " ", "givenName": "Ann", "sn": "Lee"}, "Ann Lee"),
            "family": ({"displayName": None, "givenName": None, "sn": "Lee"}, "Lee"),
            "mail.only": ({"displayName": None, "givenName": None}, "mail.only"),
        }
        for name, (names, _) in people.items():
            firm.ad.person(name, mail=f"{name}@example.com", **names)
            firm.ad.put("Staff", name)
        turn_on(firm)
        run(firm)
        for name, (_, expected) in people.items():
            assert self.names(f"{name}@example.com")[0] == expected, name

    def test_the_sync_brings_them_up_to_date(self, firm):
        firm.ad.set("max", displayName="王大明", givenName="大明", sn="王")
        firm.ad.set("gus", displayName="G" * 300)
        turn_on(firm)
        run(firm)
        assert self.names("max@example.com") == ("王大明", "大明", "王")
        assert self.names("gus@example.com")[0] == "G" * 255
        firm.ad.set("max", displayName="Max Wang", givenName="Max", sn="Wang")
        before = User.objects.get(id=firm.max.id)
        run(firm)
        assert self.names("max@example.com") == ("Max Wang", "Max", "Wang")
        after = User.objects.get(id=firm.max.id)
        assert after.updated_at > before.updated_at and after.token == before.token

        # Nothing there wipes nothing, also not with the mail
        for key in ("displayName", "givenName", "sn"):
            del firm.ad.entries[firm.ad.dn("max")][key]
        written = everything(firm)
        run(firm)
        assert everything(firm) == written

    def test_who_is_skipped_or_in_no_group_keeps_theirs(self, firm):
        firm.ad.person("otto", mail=firm.otto.email, displayName="Otto of the directory")
        firm.ad.person("twin", mail=firm.max.email, displayName="Twin")
        firm.ad.set("max", displayName="Not sure who")
        before = self.names(firm.otto.email), self.names(firm.max.email)
        turn_on(firm)
        run(firm)
        assert (self.names(firm.otto.email), self.names(firm.max.email)) == before

    def test_for_many_people_it_is_one_query(self, firm):
        turn_on(firm)
        run(firm)
        for name in ("sam", "sue", "lea", "max"):
            firm.ad.set(name, displayName=f"{name} new")
        with CaptureQueriesContext(connection) as queries:
            run(firm)
        assert len([one for one in queries if one["sql"].startswith('UPDATE "users"')]) == 1
        assert self.names("lea@example.com")[0] == "lea new"

    def test_people_cannot_change_them(self, firm, monkeypatch):
        firm.ad.set("max", displayName="王大明", givenName="大明", sn="王")
        turn_on(firm)
        run(firm)

        def as_(name):
            client = firm.app(name)
            client.force_authenticate(user=User.objects.get(id=getattr(firm, name).id))
            return client

        url, before = "/api/users/me/", self.names("max@example.com")
        assert as_("max").get(url).data["is_from_directory"] is True
        for field in ("first_name", "last_name", "display_name"):
            for value in ("Other", "", None):
                response = as_("max").patch(url, {field: value, "user_timezone": "Asia/Taipei"}, format="json")
                assert response.status_code == 400 and response.data["code"] == "FROM_DIRECTORY", (field, value)
        assert self.names("max@example.com") == before
        assert User.objects.get(id=firm.max.id).user_timezone == "UTC"
        same = dict(zip(("display_name", "first_name", "last_name"), before))
        response = as_("max").patch(url, {**same, "user_timezone": "Asia/Taipei"}, format="json")
        assert response.status_code == 200, response.data
        assert User.objects.get(id=firm.max.id).user_timezone == "Asia/Taipei"

        # Who is not from the directory, and everybody without it
        assert as_("otto").get(url).data["is_from_directory"] is False
        assert as_("otto").patch(url, {"first_name": "Otto"}, format="json").status_code == 200
        monkeypatch.setenv("IS_LDAP_ENABLED", "0")
        assert as_("max").get(url).data["is_from_directory"] is False
        assert as_("max").patch(url, {"first_name": "Max"}, format="json").status_code == 200


class TestReading:
    def test_the_same_groups_from_both_sides(self, firm):
        firm.ad.group("Inner", "max", rid=7004)
        firm.ad.group("Outer", "Inner")
        firm.ad.set("sue", primaryGroupID="7004")
        with Directory() as directory:
            groups = directory.groups([uuid.UUID(bytes_le=e["objectGUID"]) for e in firm.ad.entries.values()])
            people = {guid: set(directory.people_in(group)) for guid, group in groups.items()}
            for name in ("max", "sue", "ada"):
                guid = uuid.UUID(bytes_le=firm.ad.entries[firm.ad.dn(name)]["objectGUID"])
                person, own = directory.person(guid)
                assert person.name == name
                assert own == {group for group, found in people.items() if guid in found}

    def test_ldap_off(self, firm, monkeypatch):
        monkeypatch.setenv("IS_LDAP_ENABLED", "0")
        with pytest.raises(DirectoryError), Directory():
            pass
        assert firm.app("ada").get(firm.directory).data["available"] is False
