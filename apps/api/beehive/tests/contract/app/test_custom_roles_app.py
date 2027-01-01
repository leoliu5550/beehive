# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Custom roles: making and assigning them, the log and the notifications, and the last platform admin and lead."""

import threading
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.db import IntegrityError, connection, connections, transaction
from django.test.utils import CaptureQueriesContext

from beehive.app.permissions import Right, has_right, rights_of
from beehive.db.models import (
    DirectoryGroup,
    DirectoryGroupRole,
    Notification,
    Profile,
    Project,
    ProjectMember,
    ProjectMemberInvite,
    Workspace,
    WorkspaceChange,
    WorkspaceMember,
    WorkspaceMemberInvite,
    WorkspaceRole,
)
from beehive.tests.company import EVERYBODY, allowed
from beehive.utils.workspace_roles import lock_memberships

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

ALL = [right.value for right in Right]


def changes(kind=None):
    found = WorkspaceChange.objects.order_by("created_at")
    return list(found.filter(kind=kind) if kind else found)


def told(entity_name="workspace_role"):
    return {n.receiver.display_name for n in Notification.objects.filter(entity_name=entity_name)}


@pytest.fixture
def roles_url(company):
    return f"{company.root}/roles/"


def assign(company, name, by="ada", **data):
    return company.app(by).patch(f"{company.root}/members/{company.member(name).id}/", data, format="json")


class TestRoles:
    def test_who_reads_them(self, company, roles_url):
        allowed(set(EVERYBODY) - {"gus", "stranger"}, lambda name: company.app(name).get(roles_url))
        [director] = company.app("max").get(roles_url).data
        assert (director["key"], director["name"], director["member_count"]) == ("director", "", 2)

    def test_who_writes_them(self, company, roles_url):
        role = WorkspaceRole.objects.create(workspace=company.workspace, name="Spare")
        allowed({"ada"}, lambda name: company.app(name).post(roles_url, {"name": f"Role of {name}"}, format="json"))
        allowed(
            {"ada"},
            lambda name: company.app(name).patch(f"{roles_url}{role.id}/", {"rights": ["roles.watch"]}, format="json"),
        )
        allowed({"ada"}, lambda name: company.app(name).delete(f"{roles_url}{role.id}/"))

    def test_create(self, company, roles_url):
        data = {"name": " Finance ", "description": "Books", "rights": ["roles.watch", "projects.overview"], "key": "x"}
        response = company.app("ada").post(roles_url, data, format="json")
        assert response.status_code == 201
        assert response.data == {
            "id": response.data["id"],
            "key": None,
            "name": "Finance",
            "description": "Books",
            "rights": ["projects.overview", "roles.watch"],
            "member_count": 0,
        }
        [change] = changes()
        assert (change.kind, change.actor, change.data) == (
            "role_created",
            company.ada,
            {"name": "Finance", "key": None, "rights": ["projects.overview", "roles.watch"]},
        )
        assert told() == {"dora", "finn"}

    @pytest.mark.parametrize(
        "data",
        [
            {},
            {"name": ""},
            {"name": "x" * 81},
            {"name": "A", "description": "x" * 501},
            {"name": "A", "rights": ["everything"]},
            {"name": "A", "rights": [["roles.watch"]]},
            {"name": "A", "rights": "roles.watch"},
            {"name": "A", "rights": ["projects.join"]},
            {"name": "A", "rights": ["gitlab.manage"]},
            {"name": "A", "rights": ["bookings.manage"]},
        ],
    )
    def test_invalid(self, company, roles_url, data):
        response = company.app("ada").post(roles_url, data, format="json")
        assert response.status_code == 400 and response.data["code"] == "INVALID"
        assert isinstance(response.data["error"], str)
        assert not changes()

    def test_names_are_unique_ignoring_case(self, company, roles_url):
        admin = company.app("ada")
        first = admin.post(roles_url, {"name": "Finance"}, format="json").data["id"]
        second = admin.post(roles_url, {"name": "Legal"}, format="json").data["id"]
        for response in (
            admin.post(roles_url, {"name": "FINANCE"}, format="json"),
            admin.patch(f"{roles_url}{second}/", {"name": "finance"}, format="json"),
        ):
            assert (response.status_code, response.data["code"]) == (409, "ROLE_NAME_TAKEN")
        assert admin.delete(f"{roles_url}{first}/").status_code == 204
        assert admin.post(roles_url, {"name": "finance"}, format="json").status_code == 201

    def test_a_prepared_role_can_be_named_and_unnamed(self, company, roles_url):
        url = f"{roles_url}{company.director.id}/"
        assert company.app("ada").patch(url, {"name": "Boss", "key": "x"}, format="json").data["key"] == "director"
        assert company.app("ada").patch(url, {"name": ""}, format="json").data["name"] == ""

    def test_change(self, company, roles_url):
        url = f"{roles_url}{company.director.id}/"
        WorkspaceRole.objects.filter(pk=company.director.pk).update(
            rights=[right for right in company.director.rights if right != "bookings.manage"]
        )
        rights = [right for right in company.director.rights if right != "roles.watch"]
        assert company.app("ada").patch(url, {"rights": rights}, format="json").status_code == 200
        [change] = changes()
        assert change.data == {
            "name": "",
            "key": "director",
            "old_name": "",
            "added": ["bookings.manage"],
            "removed": ["roles.watch"],
        }
        # Those who may no longer watch hear of just that
        assert told() == {"dora", "finn"}
        assert not has_right(company.dora, company.slug, Right.ROLES_WATCH)
        assert company.app("ada").patch(url, {"rights": rights}, format="json").status_code == 200
        assert len(changes()) == 1

    def test_a_role_in_use_stays(self, company, roles_url):
        response = company.app("ada").delete(f"{roles_url}{company.director.id}/")
        assert response.status_code == 409
        assert (response.data["code"], response.data["member_count"]) == ("ROLE_IN_USE", 2)
        assert not changes()

    def test_of_another_workspace(self, company, roles_url):
        other = Workspace.objects.create(name="Other", slug="other", owner=company.stranger)
        role = WorkspaceRole.objects.create(workspace=other, name="Theirs", rights=ALL)
        assert company.app("ada").patch(f"{roles_url}{role.id}/", {"name": "Ours"}, format="json").status_code == 404
        assert company.app("ada").delete(f"{roles_url}{role.id}/").status_code == 404
        assert assign(company, "max", custom_role=str(role.id)).status_code == 400

    def test_every_way_to_a_workspace_prepares_them(self, company, mocker):
        mocker.patch("beehive.app.views.workspace.base.workspace_seed.delay")
        response = company.app("stranger").post("/api/workspaces/", {"name": "New", "slug": "new"}, format="json")
        assert response.status_code == 201
        created = WorkspaceRole.objects.filter(workspace__slug="new")
        assert {role.key: role.rights for role in created} == {"director": company.director.rights}
        [change] = changes("member_role_changed")
        assert change.data["from"] is None and change.data["to"] == {"role": 20, "custom_role": None}


class TestAssigning:
    def test_who_assigns(self, company):
        allowed({"ada"}, lambda name: assign(company, "otto", by=name, custom_role=str(company.director.id)))

    def test_rights_follow_the_role(self, company):
        assert rights_of(company.otto, company.slug) == []
        response = assign(company, "otto", custom_role=str(company.director.id))
        assert response.status_code == 200 and response.data["custom_role"] == company.director.id
        me = company.app("otto").get(f"{company.root}/workspace-members/me/").data
        assert (me["custom_role"], me["rights"]) == (company.director.id, company.director.rights)
        [change] = changes()
        assert change.data == {
            "member": {"id": str(company.otto.id), "display_name": "otto"},
            "from": {"role": 15, "custom_role": None},
            "to": {"role": 15, "custom_role": {"key": "director", "name": ""}},
        }
        assert told() == {"dora", "finn", "otto"}
        assert assign(company, "otto", role=15).data["custom_role"] == company.director.id
        assert len(changes()) == 1
        assert assign(company, "otto", custom_role=None).status_code == 200
        assert rights_of(company.otto, company.slug) == []

    def test_rights_of_me(self, company):
        def me(name):
            return company.app(name).get(f"{company.root}/workspace-members/me/").data["rights"]

        assert me("ada") == ALL
        assert me("lea") == me("gus") == []

    @pytest.mark.parametrize("role", [20, 5])
    def test_a_custom_role_needs_a_member(self, company, role):
        response = assign(company, "otto", role=role, custom_role=str(company.director.id))
        assert (response.status_code, response.data["code"]) == (400, "ROLE_MISMATCH")
        assert assign(company, "gus", custom_role=str(company.director.id)).data["code"] == "ROLE_MISMATCH"
        assert (
            assign(company, "gus", role=15, custom_role=str(company.director.id)).data["custom_role"]
            == company.director.id
        )

    @pytest.mark.parametrize("role", [20, 5])
    def test_another_role_clears_it_for_good(self, company, role):
        assert assign(company, "finn", role=role).data["custom_role"] is None
        assert assign(company, "finn", role=15).data["custom_role"] is None
        assert rights_of(company.finn, company.slug) == []

    def test_the_database_refuses_leftovers(self, company):
        for values in ({"is_active": False}, {"role": 5}):
            with pytest.raises(IntegrityError), transaction.atomic():
                WorkspaceMember.objects.filter(member=company.finn).update(**values)

    def test_other_fields_are_refused(self, company):
        assert assign(company, "otto", role=15, is_active=False).status_code == 400
        assert assign(company, "otto").status_code == 400

    def test_the_lists_show_it(self, company):
        def list_as(name):
            return {str(row["id"]): row for row in company.app(name).get(f"{company.root}/members/").data}

        finn = str(company.member("finn").id)
        assert list_as("max")[finn]["custom_role"] == company.director.id
        assert "custom_role" not in list_as("gus")[finn]
        detail = company.app("max").get(f"{company.root}/members/{finn}/").data
        assert detail["custom_role"] == company.director.id

    def test_the_list_costs_the_same_for_more_people(self, company):
        client = company.app("ada")

        def queries():
            with CaptureQueriesContext(
                connection,
            ) as captured:
                assert client.get(f"{company.root}/members/").status_code == 200
            return len(captured)

        before = queries()
        for name in ("otto", "max"):
            assign(company, name, custom_role=str(company.director.id))
        assert queries() == before


class TestComingBack:
    def leave(self, company, name):
        return company.app(name).post(f"{company.root}/members/leave/")

    def test_leaving_is_logged_and_clears(self, company):
        assert self.leave(company, "finn").status_code == 204
        assert company.member("finn").custom_role is None
        [change] = changes()
        assert change.data["to"] is None and change.data["from"]["custom_role"]["key"] == "director"
        assert told() == {"ada", "dora"}
        assert self.leave(company, "otto").status_code == 204
        assert len(changes()) == 1

    def test_by_invitation(self, company):
        self.leave(company, "finn")
        invite = WorkspaceMemberInvite.objects.create(
            workspace=company.workspace, email=company.finn.email, role=15, token="t", created_by=company.ada
        )
        response = company.app("finn").post(
            f"{company.root}/invitations/{invite.id}/join/", {"accepted": True, "token": "t"}, format="json"
        )
        assert response.status_code == 200
        assert company.member("finn").is_active and rights_of(company.finn, company.slug) == []

    def test_an_invitation_to_the_role_of_admin_is_logged(self, company):
        invite = WorkspaceMemberInvite.objects.create(
            workspace=company.workspace, email=company.stranger.email, role=20, token="t"
        )
        WorkspaceMemberInvite.objects.filter(pk=invite.pk).update(created_by=company.ada)
        company.stranger.is_email_verified = True
        company.stranger.save()
        response = company.app("stranger").post(
            "/api/users/me/workspaces/invitations/", {"invitations": [str(invite.id)]}, format="json"
        )
        assert response.status_code == 204 and company.member("stranger").role == 20
        [change] = changes()
        assert change.actor == company.ada and change.data["from"] is None and change.data["to"]["role"] == 20
        assert told() == {"dora", "finn", "stranger"}

    def test_an_old_invitation_changes_nobody_who_is_there(self, company):
        for name, role in (("ada", 5), ("otto", 20)):
            user = getattr(company, name)
            user.is_email_verified = True
            user.save()
            invite = WorkspaceMemberInvite.objects.create(
                workspace=company.workspace, email=user.email, role=role, token="t"
            )
            company.app(name).post(
                "/api/users/me/workspaces/invitations/", {"invitations": [str(invite.id)]}, format="json"
            )
        assert (company.member("ada").role, company.member("otto").role) == (20, 15)

    def test_an_old_project_invitation_does_not_lower_the_last_lead(self, company):
        invite = ProjectMemberInvite.objects.create(
            project=company.project, workspace=company.workspace, email=company.lea.email, role=5, token="t"
        )
        url = f"{company.url}/join/{invite.id}/"
        assert company.app("lea").post(url, {"accepted": True, "token": "t"}, format="json").status_code == 200
        assert company.in_project("lea").role == 20


class TestLastAdmin:
    def test_can_not_leave_or_be_lowered(self, company):
        # The bot that made the demo project is an admin, but nobody who could help
        bot = company.stranger
        bot.is_bot = True
        bot.save()
        WorkspaceMember.objects.create(workspace=company.workspace, member=bot, role=20)
        response = company.app("ada").post(f"{company.root}/members/leave/")
        assert (response.status_code, response.data["code"]) == (400, "LAST_ADMIN")
        assert company.app("ada").delete("/api/users/me/").status_code == 400
        assert assign(company, "ada", role=15).status_code == 400
        assert company.member("ada").role == 20

    def test_may_go_when_there_is_another(self, company):
        assert assign(company, "otto", role=20).status_code == 200
        assert company.app("ada").post(f"{company.root}/members/leave/").status_code == 204
        assert [c.data["to"] and c.data["to"]["role"] for c in changes()] == [20, None]


def lea_goes(company, how, to=None):
    """The ways to take the lead from Lea"""
    row = f"/members/{company.in_project('lea').id}/"
    member = f"{company.root}/members/{company.member('lea').id}/"
    admin = company.app("ada")
    return {
        "lowered": lambda: admin.patch(f"{company.url}{row}", {"role": 15}, format="json"),
        "lowered by adding": lambda: admin.post(
            f"{company.url}/members/", {"members": [{"member_id": str(company.lea.id), "role": 15}]}, format="json"
        ),
        "deactivated": lambda: admin.patch(f"{company.url}{row}", {"is_active": False}, format="json"),
        "removed": lambda: admin.delete(f"{company.url}{row}"),
        "leaves": lambda: company.app("lea").post(f"{company.url}/members/leave/"),
        "v1 lowered": lambda: company.v1("ada").patch(f"{company.v1_url}{row}", {"role": 15}, format="json"),
        "v1 replaced": lambda: company.v1("ada").patch(
            f"{company.v1_url}{row}", {"member": str((to or company.otto).id), "role": 15}, format="json"
        ),
        "v1 removed": lambda: company.v1("ada").delete(f"{company.v1_url}{row}"),
        "v1 leaves": lambda: company.v1("lea").delete(f"{company.v1_url}{row}"),
        "workspace guest": lambda: admin.patch(member, {"role": 5}, format="json"),
        "workspace removed": lambda: admin.delete(member),
        "workspace leaves": lambda: company.app("lea").post(f"{company.root}/members/leave/"),
        "account": lambda: company.app("lea").delete("/api/users/me/"),
    }[how]()


WAYS = [
    "lowered",
    "lowered by adding",
    "deactivated",
    "removed",
    "leaves",
    "v1 lowered",
    "v1 replaced",
    "v1 removed",
    "v1 leaves",
    "workspace guest",
    "workspace removed",
    "workspace leaves",
    "account",
]


class TestLastLead:
    @pytest.mark.parametrize("how", WAYS)
    def test_the_last_one_stays(self, company, how):
        # Neither of them could lead: a bot, and somebody who has left the workspace
        company.stranger.is_bot = True
        company.stranger.save()
        WorkspaceMember.objects.create(workspace=company.workspace, member=company.stranger, role=20)
        ProjectMember.objects.create(project=company.project, member=company.stranger, role=20)
        ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        WorkspaceMember.objects.filter(member=company.otto).update(is_active=False)
        response = lea_goes(company, how)
        if how == "v1 replaced":
            # Otto is not in the workspace any more
            assert response.status_code == 400
        else:
            assert (response.status_code, response.data["code"]) == (400, "LAST_LEAD"), response.data
            by_lea = "leaves" in how or how == "account"
            assert response.data.get("projects") == (None if by_lea else ["Case A"])
        assert company.in_project("lea").role == 20 and company.in_project("lea").is_active
        assert company.member("lea").role == 15 and company.member("lea").is_active

    @pytest.mark.parametrize("how", [way for way in WAYS if way != "v1 replaced"])
    def test_goes_when_there_is_another(self, company, how, mocker):
        mocker.patch("beehive.app.views.user.base.user_deactivation_email.delay")
        Profile.objects.create(user=company.lea)
        ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        assert lea_goes(company, how).status_code < 300
        row = company.in_project("lea")
        assert row.role != 20 or not row.is_active

    def test_the_row_is_given_to_somebody_else(self, company):
        assert lea_goes(company, "v1 replaced").data["code"] == "LAST_LEAD"

    def test_archived_projects_hold_nobody_in_the_workspace(self, company):
        assert company.app("lea").post(f"{company.url}/archive/").status_code == 200
        assert lea_goes(company, "leaves").data["code"] == "LAST_LEAD"
        assert lea_goes(company, "workspace leaves").status_code == 204

    def test_a_project_without_a_lead_gets_one(self, company):
        ProjectMember.objects.filter(member=company.lea).update(is_active=False)
        url = f"{company.url}/members/{company.in_project('max').id}/"
        assert company.app("ada").patch(url, {"role": 20}, format="json").status_code == 200


def at_once(*requests):
    """Run them at the same moment and return their status codes"""
    ready, codes = threading.Barrier(len(requests)), []

    def run(request):
        try:
            ready.wait(timeout=10)
            codes.append(request().status_code)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=run, args=(request,)) for request in requests]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return sorted(codes)


@pytest.fixture
def slow_checks(monkeypatch):
    """Two requests that could both check before either has saved would do so with this"""
    from beehive.utils import workspace_roles

    both = threading.Barrier(2)
    for name in ("refuse_last_lead", "refuse_last_admin"):
        check = getattr(workspace_roles, name)

        def check_then_wait(*args, _check=check, **kwargs):
            _check(*args, **kwargs)
            try:
                both.wait(timeout=1)
            except threading.BrokenBarrierError:
                pass

        monkeypatch.setattr(workspace_roles, name, check_then_wait)


@pytest.mark.django_db(transaction=True)
class TestAtOnce:
    def test_two_leads_leave(self, company, slow_checks):
        ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        url = f"{company.url}/members/leave/"
        lea, otto = company.app("lea"), company.app("otto")
        assert at_once(lambda: lea.post(url), lambda: otto.post(url)) == [204, 400]

    def test_one_leaves_the_project_and_one_the_workspace(self, company, slow_checks):
        ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        lea, otto = company.app("lea"), company.app("otto")
        codes = at_once(
            lambda: lea.post(f"{company.url}/members/leave/"), lambda: otto.post(f"{company.root}/members/leave/")
        )
        assert codes == [204, 400]

    def test_two_admins_leave(self, company, slow_checks):
        WorkspaceMember.objects.filter(member=company.otto).update(role=20)
        url = f"{company.root}/members/leave/"
        ada, otto = company.app("ada"), company.app("otto")
        assert at_once(lambda: ada.post(url), lambda: otto.post(url)) == [204, 400]

    def test_two_admins_lower_each_other(self, company):
        WorkspaceMember.objects.filter(member=company.otto).update(role=20)
        rows = {name: f"{company.root}/members/{company.member(name).id}/" for name in ("ada", "otto")}
        ada, otto = company.app("ada"), company.app("otto")
        codes = at_once(
            lambda: ada.patch(rows["otto"], {"role": 15}, format="json"),
            lambda: otto.patch(rows["ada"], {"role": 15}, format="json"),
        )
        assert codes == [200, 403]

    def test_a_role_is_deleted_while_it_is_assigned(self, company):
        role = WorkspaceRole.objects.create(workspace=company.workspace, name="Spare", rights=ALL)
        first, second = company.app("ada"), company.app("ada")
        codes = at_once(
            lambda: first.delete(f"{company.root}/roles/{role.id}/"),
            lambda: second.patch(
                f"{company.root}/members/{company.member('otto').id}/", {"custom_role": str(role.id)}, format="json"
            ),
        )
        assert codes in ([200, 409], [204, 400])
        gone = not WorkspaceRole.objects.filter(pk=role.pk).exists()
        assert (company.member("otto").custom_role_id is None) == gone

    def test_a_role_is_deleted_while_a_group_gets_it(self, company):
        """Who saves the groups locks the workspace, not the role"""
        role = WorkspaceRole.objects.create(workspace=company.workspace, name="Spare", rights=ALL)
        ada, locked = company.app("ada"), threading.Event()
        # The first request loads the URLs, which would take longer than the groups are locked
        ada.get(f"{company.root}/roles/")

        def save_groups():
            with transaction.atomic():
                lock_memberships(id=company.workspace.id)
                locked.set()
                time.sleep(0.5)
                group = DirectoryGroup.objects.create(
                    workspace=company.workspace, object_guid=uuid4(), name="Group", dn="CN=Group"
                )
                DirectoryGroupRole.objects.create(
                    workspace=company.workspace, group=group, kind="custom", custom_role=role
                )
            return SimpleNamespace(status_code=200)

        def delete():
            locked.wait(timeout=10)
            return ada.delete(f"{company.root}/roles/{role.id}/")

        assert at_once(save_groups, delete) == [200, 409]


class TestLog:
    def test_who_reads_it(self, company):
        url = f"{company.root}/changes/"
        allowed({"ada", "dora", "finn"}, lambda name: company.app(name).get(url, {"kind": "roles"}))
        of_project = {"kind": "gitlab", "project": str(company.project.id)}
        allowed({"ada", "sam", "lea"}, lambda name: company.app(name).get(url, of_project))
        for project in ({}, {"project": ""}, {"project": "x"}):
            response = company.app("ada").get(url, {"kind": "gitlab", **project})
            assert (response.status_code, response.data["code"]) == (400, "INVALID")
        assert company.app("ada").get(url).status_code == 400
        assert company.app("ada").post(url, {}, format="json").status_code == 405

    def test_pages_newest_first(self, company):
        for number in range(25):
            WorkspaceChange.objects.create(
                workspace=company.workspace, actor=company.ada, kind="role_created", data={"name": str(number)}
            )
        WorkspaceChange.objects.create(workspace=company.workspace, kind="gitlab_connected", data={"url": "x"})
        client, url = company.app("dora"), f"{company.root}/changes/"
        first = client.get(url, {"kind": "roles"}).data
        assert [item["data"]["name"] for item in first["results"]] == [str(n) for n in range(24, 4, -1)]
        assert set(first["results"][0]) == {"id", "kind", "actor", "data", "created_at"}
        assert first["results"][0]["actor"]["display_name"] == "ada"
        rest = client.get(url, {"kind": "roles", "cursor": first["next_cursor"]}).data
        assert len(rest["results"]) == 5 and not rest["next_page_results"]
        with CaptureQueriesContext(connection) as captured:
            client.get(url, {"kind": "roles"})
        assert len(captured) < 10


class TestNotifications:
    def test_they_work_as_others(self, company):
        assign(company, "otto", custom_role=str(company.director.id))
        client, url = company.app("otto"), f"{company.root}/users/notifications/"
        assert client.get(f"{url}unread/").data["total_unread_notifications_count"] == 1
        [notification] = client.get(url).data
        assert notification["entity_name"] == "workspace_role" and notification["project"] is None
        assert notification["entity_identifier"] == str(company.director.id)
        assert notification["data"]["kind"] == "member_role_changed"
        assert notification["title"] == "ada changed the role of otto"
        assert client.get(url, {"type": "assigned"}).data == []
        assert client.post(f"{url}{notification['id']}/read/").status_code == 200
        assert client.get(f"{url}unread/").data["total_unread_notifications_count"] == 0
        assert client.post(f"{url}{notification['id']}/archive/").status_code == 200
        assert client.get(url).data == []
        assert len(client.get(url, {"archived": "true"}).data) == 1
        assert Project.objects.count() == 1
