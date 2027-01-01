# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What each person of the company may do, on the app API and on the external one"""

import json
from datetime import date
from types import SimpleNamespace

import pytest
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext

from beehive.app.views.gitlab import base as gitlab_views
from beehive.db.models import (
    DeployBoard,
    FileAsset,
    GitlabConnection,
    GitlabProjectSync,
    Issue,
    IssueComment,
    Notification,
    Profile,
    Project,
    ProjectMember,
    ProjectMemberInvite,
    ProjectUserProperty,
    ResourceBooking,
    State,
    WorkspaceChange,
    WorkspaceMember,
    WorkspaceMemberInvite,
)
from beehive.tests.company import EVERYBODY, allowed
from beehive.tests.factories import UserFactory

from .test_custom_roles_app import WAYS, at_once, lea_goes

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

BOTH = pytest.mark.parametrize("api", ["app", "v1"])
IN_WORKSPACE = set(EVERYBODY) - {"stranger"}


def through(company, api):
    """(client of a name, URL of the workspace, URL of the project) of one API"""
    if api == "app":
        return company.app, company.root, company.url
    return company.v1, company.v1_root, company.v1_url


class TestInvitations:
    """Rule 1"""

    @BOTH
    def test_only_platform_admins(self, company, api, mocker):
        mocker.patch("beehive.app.views.workspace.invite.workspace_invitation.delay")
        client, root, _ = through(company, api)
        url = f"{root}/invitations/"

        def invite(name):
            email = f"new-{name}@example.com"
            data = {"emails": [{"email": email, "role": 15}]} if api == "app" else {"email": email, "role": 15}
            return client(name).post(url, data, format="json")

        allowed({"ada"}, invite)
        pk = WorkspaceMemberInvite.objects.get().id
        allowed({"ada"}, lambda name: client(name).get(url))
        allowed({"ada"}, lambda name: client(name).get(f"{url}{pk}/"))
        allowed({"ada"}, lambda name: client(name).patch(f"{url}{pk}/", {"role": 5}, format="json"))
        allowed({"ada"}, lambda name: client(name).delete(f"{url}{pk}/"))

    def test_by_way_of_a_project(self, company):
        url = f"{company.url}/invitations/"
        for name in set(EVERYBODY) - {"ada"}:
            response = company.app(name).post(url, {"emails": [{"email": "new@example.com"}]}, format="json")
            assert response.status_code == 403
        assert not ProjectMemberInvite.objects.exists()
        # Past the permission
        assert company.app("ada").post(url, {}, format="json").status_code == 400


class TestProjects:
    @BOTH
    def test_create(self, company, api):
        """Rule 3"""
        client, root, _ = through(company, api)

        def create(name):
            return client(name).post(f"{root}/projects/", {"name": name, "identifier": name}, format="json")

        allowed({"ada", "dora", "finn"}, create)
        assert set(Project.objects.values_list("network", flat=True)) == {0}

    def test_only_platform_admins_create_public_ones(self, company):
        def create(name):
            data = {"name": name, "identifier": name, "network": 2}
            return company.app(name).post(f"{company.root}/projects/", data, format="json")

        allowed({"ada"}, create)
        data = {"name": "Quiet", "identifier": "QUIET", "network": 0}
        assert company.app("dora").post(f"{company.root}/projects/", data, format="json").status_code == 201

    def test_v1_makes_nothing_public(self, company):
        data = {"name": "Loud", "identifier": "LOUD", "network": 2}
        assert company.v1("dora").post(f"{company.v1_root}/projects/", data, format="json").status_code == 201
        assert company.v1("lea").patch(f"{company.v1_url}/", {"network": 2}, format="json").status_code == 200
        assert not Project.objects.filter(network=2).exists()

    def test_change_who_can_see_it(self, company):
        """Rule 4"""
        url = f"{company.url}/"
        assert company.app("lea").patch(url, {"network": 0, "name": "B"}, format="json").status_code == 200

        def publish(name):
            Project.objects.update(network=0)
            return company.app(name).patch(url, {"network": 2}, format="json")

        allowed({"ada"}, publish)
        Project.objects.update(network=2)
        assert company.app("lea").patch(url, {"network": 0}, format="json").status_code == 403

    def test_publish(self, company):
        """Rule 5"""
        url = f"{company.url}/project-deploy-boards/"
        allowed({"ada"}, lambda name: company.app(name).post(url, {}, format="json"))
        board = DeployBoard.objects.get()
        allowed(
            {"ada"},
            lambda name: company.app(name).patch(f"{url}{board.id}/", {"is_votes_enabled": True}, format="json"),
        )
        allowed({"ada", "dora", "sam", "lea", "max", "gus"}, lambda name: company.app(name).get(url))
        ProjectMember.objects.filter(member=company.ada).update(is_active=False)
        allowed(set(), lambda name: company.app(name).delete(f"{url}{board.id}/"))
        ProjectMember.objects.filter(member=company.ada).update(is_active=True)
        allowed({"ada"}, lambda name: company.app(name).delete(f"{url}{board.id}/"))

    @BOTH
    def test_delete(self, company, api, mocker):
        """Rule 6"""
        mocker.patch("beehive.app.views.project.base.webhook_activity.delay")
        mocker.patch("beehive.api.views.project.webhook_activity.delay")
        client, _, url = through(company, api)
        allowed({"ada"}, lambda name: client(name).delete(f"{url}/"))
        assert not Project.objects.exists()

    @BOTH
    def test_archive_and_restore(self, company, api):
        """Rule 7"""
        client, _, url = through(company, api)
        allowed({"ada", "dora", "lea"}, lambda name: client(name).post(f"{url}/archive/"))
        allowed({"ada", "dora", "lea"}, lambda name: client(name).delete(f"{url}/archive/"))
        ProjectMember.objects.filter(member=company.ada).update(is_active=False)
        assert client("ada").post(f"{url}/archive/").status_code == 403

    def test_no_archiving_past_its_endpoint(self, company):
        data = {"archived_at": "2027-01-01T00:00:00Z", "description": "x"}
        assert company.app("lea").patch(f"{company.url}/", data, format="json").status_code == 200
        assert Project.objects.get().archived_at is None


class TestLeads:
    """Rule 8"""

    @BOTH
    def test_naming_one(self, company, api):
        client, _, url = through(company, api)
        row = company.in_project("max")

        def name_lead(name):
            ProjectMember.objects.filter(pk=row.pk).update(role=15)
            return client(name).patch(f"{url}/members/{row.id}/", {"role": 20}, format="json")

        for name in EVERYBODY:
            assert (name_lead(name).status_code == 200) == (name in {"ada", "dora", "lea"}), name
            assert (company.in_project("max").role == 20) == (name in {"ada", "dora", "lea"}), name

    @BOTH
    def test_adding_one(self, company, api, mocker):
        mocker.patch("beehive.app.views.project.member.project_add_user_email.delay")
        client, _, url = through(company, api)

        def add(name, role):
            ProjectMember.objects.filter(member=company.otto).delete(soft=False)
            ProjectUserProperty.objects.filter(user=company.otto).delete(soft=False)
            person = {("member_id" if api == "app" else "member"): str(company.otto.id), "role": role}
            data = {"members": [person]} if api == "app" else person
            return client(name).post(f"{url}/members/", data, format="json")

        allowed({"ada", "dora", "lea"}, lambda name: add(name, 20))
        allowed({"ada", "dora", "lea"}, lambda name: add(name, 15))

    @BOTH
    def test_taking_it_from_one(self, company, api):
        client, _, url = through(company, api)
        row = ProjectMember.objects.create(project=company.project, member=company.otto, role=20)

        def lower(name):
            ProjectMember.objects.filter(pk=row.pk).update(role=20, is_active=True)
            return client(name).patch(f"{url}/members/{row.id}/", {"role": 15}, format="json")

        def remove(name):
            ProjectMember.objects.filter(pk=row.pk).update(role=20, is_active=True)
            return client(name).delete(f"{url}/members/{row.id}/")

        for request in (lower, remove):
            for name in set(EVERYBODY) - {"otto"}:
                assert (request(name).status_code < 300) == (name in {"ada", "dora", "lea"}), name
                row.refresh_from_db()
                assert (row.role == 20 and row.is_active) == (name not in {"ada", "dora", "lea"}), name

    def test_other_ways_of_the_app(self, company, mocker):
        mocker.patch("beehive.app.views.project.member.project_add_user_email.delay")
        row = ProjectMember.objects.create(project=company.project, member=company.otto, role=20)

        def deactivate(name):
            ProjectMember.objects.filter(pk=row.pk).update(role=20, is_active=True)
            return company.app(name).patch(f"{company.url}/members/{row.id}/", {"is_active": False}, format="json")

        def add(name):
            ProjectMember.objects.filter(pk=row.pk).update(role=20, is_active=True)
            ProjectMember.objects.filter(member=company.max).update(role=15)
            people = [{"member_id": str(company.otto.id), "role": 15}, {"member_id": str(company.max.id), "role": 20}]
            return company.app(name).post(f"{company.url}/members/", {"members": people}, format="json")

        for request in (deactivate, add):
            for name in set(EVERYBODY) - {"otto"}:
                may = name in {"ada", "dora", "lea"}
                response = request(name)
                assert (response.status_code < 300) if may else (response.status_code == 403), name
                row.refresh_from_db()
                assert (row.role == 20 and row.is_active) is not may, name
                if request is add:
                    assert (company.in_project("max").role == 20) is may, name

    def test_a_former_lead_comes_back_as_what_a_lead_gives(self, company, mocker):
        mocker.patch("beehive.app.views.project.member.project_add_user_email.delay")
        row = ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        for role in (20, 15):
            ProjectMember.objects.filter(pk=row.pk).update(role=20, is_active=False)
            data = {"members": [{"member_id": str(company.otto.id), "role": role}]}
            assert company.app("lea").post(f"{company.url}/members/", data, format="json").status_code == 201
            assert company.in_project("otto").is_active and company.in_project("otto").role == role

    def test_v1_gives_the_row_of_a_lead_away(self, company):
        row = ProjectMember.objects.create(project=company.project, member=company.sue, role=20)
        for name in ("max", "gus", "lea"):
            url = f"{company.v1_url}/members/{row.id}/"
            response = company.v1(name).patch(url, {"member": str(company.otto.id)}, format="json")
            assert response.status_code == (200 if name == "lea" else 403)
        assert company.in_project("otto").role == 20
        assert not ProjectMember.objects.filter(member=company.sue).exists()

    @BOTH
    def test_a_lead_manages_members_and_guests(self, company, api):
        client, _, url = through(company, api)
        row = f"{url}/members/{company.in_project('max').id}/"
        assert client("lea").patch(row, {"role": 5}, format="json").status_code == 200
        assert client("lea").delete(row).status_code == 204

    def test_a_director_takes_the_lead(self, company):
        url = f"{company.url}/members/{company.in_project('dora').id}/"
        assert company.app("dora").patch(url, {"role": 20}, format="json").status_code == 200
        assert (
            company.app("max")
            .patch(f"{company.url}/members/{company.in_project('max').id}/", {"role": 20}, format="json")
            .status_code
            == 403
        )

    @BOTH
    def test_the_lead_of_the_project(self, company, api):
        client, _, url = through(company, api)

        def name_lead(name):
            Project.objects.update(project_lead=None)
            # Named by the one before, Max would lead the project
            ProjectMember.objects.filter(member=company.max).update(role=15)
            return client(name).patch(f"{url}/", {"project_lead": str(company.max.id)}, format="json")

        allowed({"ada", "dora", "lea"}, name_lead)
        Project.objects.update(project_lead=company.max)
        same = {"project_lead": str(company.max.id), "description": "x"}
        assert client("lea").patch(f"{url}/", same, format="json").status_code == 200
        assert client("lea").patch(f"{url}/", {"project_lead": None}, format="json").status_code == 200
        Project.objects.update(project_lead=company.max)
        # A director in the project does not get the rest of its settings
        assert client("dora").patch(f"{url}/", same, format="json").status_code == 403
        ProjectMember.objects.filter(member=company.ada).update(is_active=False)
        assert client("ada").patch(f"{url}/", {"project_lead": None}, format="json").status_code == 403


class TestWhatALeadDecides:
    """A lead without any right in the workspace changes every role in the project, but in no other"""

    @pytest.fixture(autouse=True)
    def mails(self, mocker):
        mocker.patch("beehive.app.views.project.member.project_add_user_email.delay")

    @BOTH
    def test_stepping_down(self, company, api):
        client, _, url = through(company, api)
        own = f"{url}/members/{company.in_project('lea').id}/"
        for role in (15, 5):
            response = client("lea").patch(own, {"role": role}, format="json")
            assert (response.status_code, response.data["code"]) == (400, "LAST_LEAD")
            assert "projects" not in response.data
        assert company.in_project("lea").role == 20
        ProjectMember.objects.filter(member=company.max).update(role=20)
        assert client("lea").patch(own, {"role": 15}, format="json").status_code == 200
        assert company.in_project("lea").role == 15
        # And has no say any more
        assert client("lea").patch(own, {"role": 20}, format="json").status_code == 403
        row = f"{url}/members/{company.in_project('max').id}/"
        assert client("lea").patch(row, {"role": 15}, format="json").status_code == 403

    def test_all_leads_do_not_go_together(self, company):
        """Each of them could go while the other stays"""
        ProjectMember.objects.filter(member=company.max).update(role=20)
        people = [{"member_id": str(user.id), "role": 15} for user in (company.lea, company.max)]
        for name in ("lea", "dora", "ada"):
            response = company.app(name).post(f"{company.url}/members/", {"members": people}, format="json")
            assert (response.status_code, response.data["code"]) == (400, "LAST_LEAD")
            assert response.data.get("projects") == (["Case A"] if name == "ada" else None)
            assert company.in_project("lea").role == company.in_project("max").role == 20
        people[1]["role"] = 20
        assert company.app("lea").post(f"{company.url}/members/", {"members": people}, format="json").status_code == 201
        assert (company.in_project("lea").role, company.in_project("max").role) == (15, 20)

    @BOTH
    def test_the_role_of_a_platform_admin(self, company, api):
        client, _, url = through(company, api)
        row = f"{url}/members/{company.in_project('ada').id}/"
        for role in (20, 15):
            assert client("lea").patch(row, {"role": role}, format="json").status_code == 200
            assert company.in_project("ada").role == role

    @BOTH
    def test_a_guest_of_the_workspace_stays_a_guest(self, company, api):
        client, _, url = through(company, api)
        row = f"{url}/members/{company.in_project('gus').id}/"
        person = {("member_id" if api == "app" else "member"): str(company.gus.id)}
        for role in (15, 20):
            assert client("lea").patch(row, {"role": role}, format="json").status_code == 400
            data = {**person, "role": role}
            data = {"members": [data]} if api == "app" else data
            assert client("lea").post(f"{url}/members/", data, format="json").status_code == 400
        assert client("lea").patch(f"{url}/", {"project_lead": str(company.gus.id)}, format="json").status_code == 400
        assert company.in_project("gus").role == 5

    @BOTH
    @pytest.mark.parametrize("role", [None, 15, 5])
    def test_nothing_in_another_project(self, company, api, role):
        """Which they are not in, or in as a member or guest"""
        client, root, _ = through(company, api)
        other = Project.objects.create(name="Case B", identifier="BBB", workspace=company.workspace)
        lead = ProjectMember.objects.create(project=other, member=company.sue, role=20)
        row = ProjectMember.objects.create(project=other, member=company.max, role=15)
        if role:
            ProjectMember.objects.create(project=other, member=company.lea, role=role)
        url = f"{root}/projects/{other.id}"
        person = {("member_id" if api == "app" else "member"): str(company.otto.id), "role": 20}
        lea = client("lea")
        for response in (
            lea.patch(f"{url}/members/{row.id}/", {"role": 20}, format="json"),
            lea.patch(f"{url}/members/{lead.id}/", {"role": 15}, format="json"),
            lea.delete(f"{url}/members/{lead.id}/"),
            lea.post(f"{url}/members/", {"members": [person]} if api == "app" else person, format="json"),
            lea.patch(f"{url}/", {"project_lead": str(company.max.id)}, format="json"),
        ):
            assert response.status_code == 403
        # Nor through the project they lead
        through_own = f"{root}/projects/{company.project.id}/members/{lead.id}/"
        assert lea.patch(through_own, {"role": 15}, format="json").status_code == 404
        roles = dict(ProjectMember.objects.filter(project=other).values_list("member__display_name", "role"))
        assert roles == {"sue": 20, "max": 15, **({"lea": role} if role else {})}
        other.refresh_from_db()
        assert other.project_lead is None

    @BOTH
    def test_roles_from_the_directory_stay(self, company, api):
        client, _, url = through(company, api)
        ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        ProjectMember.objects.filter(member__in=[company.max, company.otto]).update(is_from_directory=True)
        lea = client("lea")
        for name, role in (("max", 20), ("otto", 15)):
            row = f"{url}/members/{company.in_project(name).id}/"
            for response in (lea.patch(row, {"role": role}, format="json"), lea.delete(row)):
                assert (response.status_code, response.data["code"]) == (409, "FROM_DIRECTORY")
        data = {"project_lead": str(company.max.id)}
        assert lea.patch(f"{url}/", data, format="json").data["code"] == "FROM_DIRECTORY"
        if api == "app":
            people = {"members": [{"member_id": str(company.max.id), "role": 20}]}
            assert lea.post(f"{url}/members/", people, format="json").data["code"] == "FROM_DIRECTORY"
        assert (company.in_project("max").role, company.in_project("otto").role) == (15, 20)
        assert Project.objects.get().project_lead is None


class TestProjectLeadAndRole:
    """project_lead and the role of a lead agree"""

    @BOTH
    def test_naming_somebody_gives_the_role(self, company, api):
        client, _, url = through(company, api)
        for by, name in (("ada", "max"), ("dora", "sam")):
            data = {"project_lead": str(getattr(company, name).id)}
            assert client(by).patch(f"{url}/", data, format="json").status_code == 200
            assert Project.objects.get().project_lead == getattr(company, name)
            assert company.in_project(name).role == 20
        # Clearing it changes nobody's role
        assert client("ada").patch(f"{url}/", {"project_lead": None}, format="json").status_code == 200
        assert Project.objects.get().project_lead is None
        assert {company.in_project(name).role for name in ("lea", "max", "sam")} == {20}

    @BOTH
    def test_who_can_not_be_named(self, company, api):
        client, root, url = through(company, api)
        ProjectMember.objects.create(project=company.project, member=company.sue, role=15, is_active=False)
        # A guest, somebody not in the project, somebody removed from it, a stranger
        for name in ("gus", "otto", "sue", "stranger"):
            data = {"project_lead": str(getattr(company, name).id), "description": "x"}
            response = client("ada").patch(f"{url}/", data, format="json")
            assert response.status_code == 400 and "project_lead" in response.data, name
        project = Project.objects.get()
        assert (project.project_lead, project.description) == (None, "")
        assert company.in_project("gus").role == 5 and not company.in_project("sue").is_active
        data = {"name": "New", "identifier": "NEW", "project_lead": str(company.gus.id)}
        response = client("ada").post(f"{root}/projects/", data, format="json")
        assert response.status_code == 400 and "project_lead" in response.data
        assert Project.objects.count() == 1

    @BOTH
    def test_a_new_project(self, company, api):
        client, root, _ = through(company, api)
        data = {"name": "New", "identifier": "NEW", "project_lead": str(company.otto.id)}
        assert client("finn").post(f"{root}/projects/", data, format="json").status_code == 201
        project = Project.objects.get(identifier="NEW")
        assert project.project_lead == company.otto
        assert {row.member: row.role for row in ProjectMember.objects.filter(project=project)} == {
            company.finn: 20,
            company.otto: 20,
        }

    @BOTH
    def test_a_disagreement_of_before(self, company, api):
        client, _, url = through(company, api)
        Project.objects.update(project_lead=company.max)
        same = {"project_lead": str(company.max.id), "description": "x"}
        # Sent along by who may not name leads, it gives nothing. A platform admin who is not in the project gets that
        # far in the app only.
        ProjectMember.objects.filter(member=company.ada).update(is_active=False)
        assert client("ada").patch(f"{url}/", same, format="json").status_code == (200 if api == "app" else 403)
        assert company.in_project("max").role == 15
        ProjectMember.objects.filter(member=company.ada).update(is_active=True)
        for name in ("ada", "lea"):
            ProjectMember.objects.filter(member=company.max).update(role=15)
            assert client(name).patch(f"{url}/", same, format="json").status_code == 200
            assert company.in_project("max").role == 20
        # Who can not lead any more stays named without a role
        Project.objects.update(project_lead=company.gus)
        same["project_lead"] = str(company.gus.id)
        assert client("ada").patch(f"{url}/", same, format="json").status_code == 200
        assert company.in_project("gus").role == 5

    @pytest.mark.parametrize("how", [way for way in WAYS if way != "v1 replaced"])
    def test_who_stops_leading_is_no_longer_named(self, company, how, mocker):
        mocker.patch("beehive.app.views.user.base.user_deactivation_email.delay")
        Profile.objects.create(user=company.lea)
        Project.objects.update(project_lead=company.lea)
        # Refused as the last lead, everything stays
        assert lea_goes(company, how).data["code"] == "LAST_LEAD"
        assert Project.objects.get().project_lead == company.lea
        ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        assert lea_goes(company, how).status_code < 300
        assert Project.objects.get().project_lead is None

    def test_the_row_of_the_lead_is_given_away(self, company):
        Project.objects.update(project_lead=company.lea)
        ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        assert lea_goes(company, "v1 replaced", to=company.sue).status_code == 200
        assert Project.objects.get().project_lead is None

    def test_other_changes_leave_it(self, company):
        Project.objects.update(project_lead=company.lea)
        other = Project.objects.create(
            name="Case B", identifier="BBB", workspace=company.workspace, project_lead=company.lea
        )
        for project in (company.project, other):
            ProjectMember.objects.get_or_create(project=project, member=company.lea, defaults={"role": 20})
        ProjectMember.objects.create(project=company.project, member=company.otto, role=20)
        row = company.in_project("max")
        assert (
            company.app("lea").patch(f"{company.url}/members/{row.id}/", {"role": 5}, format="json").status_code == 200
        )
        assert Project.objects.filter(project_lead=company.lea).count() == 2
        assert lea_goes(company, "lowered").status_code == 200
        assert list(Project.objects.filter(project_lead=company.lea)) == [other]


@pytest.mark.django_db(transaction=True)
def test_naming_somebody_who_is_being_removed(company):
    row = company.in_project("max")
    first, second = company.app("ada"), company.app("ada")
    codes = at_once(
        lambda: first.patch(f"{company.url}/", {"project_lead": str(company.max.id)}, format="json"),
        lambda: second.delete(f"{company.url}/members/{row.id}/"),
    )
    # Named and then removed, or removed and then refused
    assert codes in ([200, 204], [204, 400])
    assert Project.objects.get().project_lead is None
    assert not company.in_project("max").is_active


class TestJoining:
    """Rule 9"""

    def join(self, company, name):
        url = f"/api/users/me/workspaces/{company.slug}/projects/invitations/"
        return company.app(name).post(url, {"project_ids": [str(company.project.id)]}, format="json")

    def test_a_private_project(self, company):
        ProjectMember.objects.exclude(member=company.lea).delete(soft=False)
        allowed({"ada", "dora", "finn"}, lambda name: self.join(company, name))
        roles = {row.member.display_name: row.role for row in ProjectMember.objects.all()}
        assert roles == {"lea": 20, "ada": 20, "dora": 15, "finn": 15}
        told = Notification.objects.filter(receiver=company.lea, entity_name="project_member")
        assert {(n.triggered_by.display_name, n.title) for n in told} == {
            (name, f"{name} joined the project Case A") for name in ("ada", "dora", "finn")
        }
        assert told[0].data == {
            "kind": "joined_project",
            "project": {"id": str(company.project.id), "name": "Case A"},
        }
        assert told[0].project == company.project and told[0].entity_identifier == company.project.id
        listed = company.app("lea").get(f"{company.root}/users/notifications/").data
        assert len(listed) == 3
        # Who is in it already joins nothing
        self.join(company, "dora")
        assert told.count() == 3

    def test_a_public_project(self, company):
        Project.objects.update(network=2)
        assert self.join(company, "otto").status_code == 201
        assert company.in_project("otto").role == 15
        assert not Notification.objects.exists()

    def test_the_overview_says_who_can(self, company):
        """Rule 10"""
        Project.objects.create(name="Open", identifier="OPEN", workspace=company.workspace, network=2)

        def overview(name):
            projects = company.app(name).get(f"{company.root}/projects-overview/").data["projects"]
            return {project["name"]: (project["is_member"], project["can_join"]) for project in projects}

        assert overview("finn") == {"Case A": (False, True), "Open": (False, True)}
        assert overview("ada") == overview("dora") == {"Case A": (True, False), "Open": (False, True)}
        assert overview("lea") == overview("sam") == {"Case A": (True, False)}
        assert overview("otto") == overview("sue") == {}
        company.director.rights = ["projects.overview"]
        company.director.save()
        assert overview("finn") == {"Case A": (False, False), "Open": (False, True)}


def book(project, member=None, **fields):
    values = {
        "title": "Secret title",
        "note": "Secret note",
        "start_date": date(2027, 1, 4),
        "end_date": date(2027, 1, 8),
        "hours_per_day": 6,
        "created_by": project.workspace.owner,
        **fields,
    }
    return ResourceBooking.objects.bulk_create(
        [ResourceBooking(project=project, member=member, workspace=project.workspace, **values)]
    )[0]


class TestPlanning:
    @pytest.fixture
    def other(self, company):
        """Otto leads it, Max works there too"""
        other = Project.objects.create(name="Case B", identifier="BBB", workspace=company.workspace)
        ProjectMember.objects.create(project=other, member=company.otto, role=20)
        ProjectMember.objects.create(project=other, member=company.max, role=15)
        return other

    def overview(self, company, name, **params):
        params = {"from": "2027-01-04", "to": "2027-01-08", **params}
        return company.app(name).get(f"{company.root}/bookings/overview/", params)

    def test_who_sees_the_team(self, company, other):
        """Rule 11"""
        allowed({"ada", "dora", "finn", "sam", "lea", "otto"}, lambda name: self.overview(company, name))
        scopes = {name: self.overview(company, name).data["scope"] for name in ("ada", "finn", "sam", "lea")}
        assert scopes == {"ada": "all", "finn": "all", "sam": "joined", "lea": "joined"}
        everything = self.overview(company, "finn").data
        assert {project["name"] for project in everything["projects"]} == {"Case A", "Case B"}
        assert not any(project["is_other"] for project in everything["projects"])
        # It ends with the membership, in the project or the workspace
        for name in ("sam", "lea"):
            WorkspaceMember.objects.filter(member=getattr(company, name)).update(is_active=False)
            assert self.overview(company, name).status_code == 403
        ProjectMember.objects.filter(member=company.sam).update(is_active=False, is_system_engineer=False)
        WorkspaceMember.objects.filter(member=company.sam).update(is_active=True)
        assert self.overview(company, "sam").status_code == 403

    @pytest.mark.parametrize("name", ["sam", "lea"])
    def test_what_is_told_of_other_projects(self, company, other, name):
        own, elsewhere = book(company.project, company.max), book(other, company.max)
        book(other, company.otto), book(other)
        book(company.project, title="Open here")
        data = json.loads(self.overview(company, name).content)
        assert {row["name"]: row["is_other"] for row in data["projects"]} == {"Case A": False, "Case B": True}
        assert data["projects"][1] == {
            "id": str(other.id),
            "name": "Case B",
            "identifier": "",
            "logo_props": {},
            "is_other": True,
        }
        members = {row["member_id"]: row for row in data["members"]}
        assert set(members) == {str(getattr(company, n).id) for n in ("ada", "dora", "sam", "lea", "max")}
        bookings = {row["id"]: row for row in members[str(company.max.id)]["bookings"]}
        assert bookings[str(own.id)]["note"] == "Secret note" and not bookings[str(own.id)]["is_other"]
        assert bookings[str(elsewhere.id)] == {
            "id": str(elsewhere.id),
            "project_id": str(other.id),
            "member_id": str(company.max.id),
            "title": "",
            "note": "",
            "start_date": "2027-01-04",
            "end_date": "2027-01-08",
            "weekdays": [1, 2, 3, 4, 5],
            "hours_per_day": 6.0,
            "is_forced": False,
            "is_overtime": False,
            "is_member_active": True,
            "created_by": None,
            "created_at": None,
            "updated_at": None,
            "is_other": True,
        }
        assert members[str(company.max.id)]["days"]["2027-01-04"]["hours"] == 12
        assert [row["title"] for row in data["open_positions"]] == ["Open here"]
        assert self.overview(company, name, project_id=str(other.id)).status_code == 404

    def test_lead_and_engineer_see_the_projects_of_both(self, company, other):
        ProjectMember.objects.create(project=other, member=company.sam, role=20)
        names = {row["name"] for row in self.overview(company, "sam").data["projects"] if not row["is_other"]}
        assert names == {"Case A", "Case B"}
        # Whereas Lea only leads one of hers
        ProjectMember.objects.create(project=other, member=company.lea, role=15)
        names = {row["name"] for row in self.overview(company, "lea").data["projects"] if not row["is_other"]}
        assert names == {"Case A"}

    def test_it_costs_the_same_for_more_people(self, company, other):
        client = company.app("lea")

        def queries():
            with CaptureQueriesContext(connection) as captured:
                assert (
                    client.get(
                        f"{company.root}/bookings/overview/", {"from": "2027-01-04", "to": "2027-01-08"}
                    ).status_code
                    == 200
                )
            return len(captured)

        book(company.project, company.max), book(other, company.max)
        before = queries()
        for name in ("sam", "dora"):
            book(company.project, getattr(company, name))
        third = Project.objects.create(name="Case C", identifier="CCC", workspace=company.workspace)
        ProjectMember.objects.create(project=third, member=company.sam, role=15, is_system_engineer=True)
        book(third, company.sam)
        assert queries() == before

    def test_who_books(self, company):
        """Rule 12"""
        url = f"{company.url}/bookings/"
        data = {
            "member_id": str(company.max.id),
            "start_date": "2027-01-04",
            "end_date": "2027-01-08",
            "hours_per_day": 1,
        }
        allowed({"ada", "dora", "finn", "lea"}, lambda name: company.app(name).post(url, data, format="json"))
        everybody = {"ada", "dora", "finn", "sam", "lea", "max"}
        allowed(everybody, lambda name: company.app(name).get(url))
        params = {"from": "2027-01-04", "to": "2027-01-08"}
        allowed(everybody, lambda name: company.app(name).get(f"{url}availability/", params))

    def test_who_books_over_the_limit(self, company):
        url = f"{company.url}/bookings/"
        data = {
            "member_id": str(company.max.id),
            "start_date": "2027-01-04",
            "end_date": "2027-01-08",
            "hours_per_day": 9,
            "force": True,
        }

        def book_alone(name):
            # Three times nine hours are more than a day has
            ResourceBooking.objects.all().delete()
            return company.app(name).post(url, data, format="json")

        allowed({"ada", "dora", "finn"}, book_alone)

    def test_a_member_learns_which_project_and_no_more(self, company, other):
        book(other, company.max)
        params = {"from": "2027-01-04", "to": "2027-01-08"}
        response = company.app("sam").get(f"{company.url}/bookings/availability/", params)
        assert "Case B" in response.content.decode() and "Secret" not in response.content.decode()


URL = "https://gitlab.example.com"
APP = {"id": 100, "name": "App", "path_with_namespace": "group/app", "web_url": f"{URL}/group/app"}
MAPPING = {"source_type": "project", "source_id": 100}


class TestGitlab:
    """Rule 13"""

    @pytest.fixture(autouse=True)
    def gitlab(self, mocker):
        mocker.patch.object(gitlab_views.sync_gitlab_mapping, "delay")
        client = mocker.patch.object(gitlab_views, "GitlabClient").return_value
        client.me.return_value = {"id": 1, "username": "sync"}
        client.token_scopes.return_value = ["api"]
        client.source.return_value = APP
        client.projects.return_value = [APP]
        client.search_sources.return_value = [APP]
        client.search_labels.return_value = []
        return client

    @pytest.fixture
    def connected(self, company):
        data = {"url": URL, "token": "glpat-secret"}
        assert company.app("ada").post(f"{company.url}/gitlab/connection/", data, format="json").status_code == 201

    @pytest.fixture
    def other(self, company, gitlab):
        """Sue is the engineer of it. It is connected to another server."""
        project = Project.objects.create(name="Case B", identifier="BBB", workspace=company.workspace)
        ProjectMember.objects.create(project=project, member=company.sue, role=15, is_system_engineer=True)
        url = f"{company.root}/projects/{project.id}"
        data = {"url": "https://b.example.com", "token": "glpat-of-b"}
        assert company.app("sue").post(f"{url}/gitlab/connection/", data, format="json").status_code == 201
        return SimpleNamespace(project=project, url=url)

    @pytest.fixture
    def mapped(self, company, connected):
        State.objects.create(project=company.project, name="Doing", group="started", color="#000000")
        assert company.app("ada").put(f"{company.url}/gitlab-sync/", MAPPING, format="json").status_code == 200
        WorkspaceChange.objects.all().delete(soft=False)

    def settings_requests(self, company, url):
        state = State.objects.filter(project=company.project).first()
        return {
            "put": lambda name: company.app(name).put(
                f"{url}/gitlab-sync/", {**MAPPING, "include_confidential": True}, format="json"
            ),
            "patch": lambda name: company.app(name).patch(
                f"{url}/gitlab-sync/", {"sync_new_items_by_default": False}, format="json"
            ),
            "states": lambda name: company.app(name).patch(
                f"{url}/gitlab-sync/states/", {"states": [{"state_id": str(state.id), "label": None}]}, format="json"
            ),
            "delete": lambda name: company.app(name).delete(f"{url}/gitlab-sync/"),
        }

    def test_the_connection(self, company):
        url = f"{company.url}/gitlab/connection/"
        data = {"url": URL, "token": "glpat-secret"}
        for name in EVERYBODY:
            code = company.app(name).post(url, data, format="json").status_code
            assert code == (201 if name in {"ada", "sam"} else 403), name
            if code == 201:
                assert company.app(name).delete(url).status_code == 204
        company.app("ada").post(url, data, format="json")
        who = {"ada", "sam"}
        allowed(who, lambda name: company.app(name).patch(url, {"token": "glpat-new"}, format="json"))
        allowed(who, lambda name: company.app(name).get(f"{company.url}/gitlab/sources/", {"type": "group"}))
        allowed(who, lambda name: company.app(name).get(f"{company.url}/gitlab/groups/7/projects/"))
        allowed({"ada", "dora", "sam", "lea", "max"}, lambda name: company.app(name).get(url))

    def test_the_settings_of_a_project(self, company, mapped):
        for what, request in self.settings_requests(company, company.url).items():
            allowed({"ada", "sam"}, request)
            GitlabProjectSync.objects.update(is_active=True)
        readers = {"ada", "dora", "sam", "lea", "max"}
        for path in ("", "labels/", "states/"):
            allowed(readers, lambda name: company.app(name).get(f"{company.url}/gitlab-sync/{path}"))
        allowed({"ada", "sam", "lea"}, lambda name: company.app(name).post(f"{company.url}/gitlab-sync/run/"))

    def test_a_platform_admin_need_not_be_in_it(self, company, mapped):
        ProjectMember.objects.filter(member=company.ada).delete(soft=False)
        for request in self.settings_requests(company, company.url).values():
            assert request("ada").status_code < 300
        GitlabProjectSync.objects.update(is_active=True)
        assert company.app("ada").post(f"{company.url}/gitlab-sync/run/").status_code == 202
        [state] = company.app("ada").get(f"{company.url}/gitlab-sync/states/").data
        assert (state["name"], state["group"], state["color"]) == ("Doing", "started", "#000000")

    @pytest.mark.parametrize("change", [{"is_active": False}, {"role": 5}])
    def test_an_engineer_who_was_removed_or_is_a_guest(self, company, mapped, change):
        ProjectMember.objects.filter(member=company.sam).update(is_system_engineer=False, **change)
        requests = self.settings_requests(company, company.url)
        requests["get"] = lambda name: company.app(name).get(f"{company.url}/gitlab-sync/")
        requests["run"] = lambda name: company.app(name).post(f"{company.url}/gitlab-sync/run/")
        for request in requests.values():
            assert request("sam").status_code == 403

    def test_the_refusal_does_not_tell_what_exists(self, company, mapped):
        unmapped = Project.objects.create(name="Case B", identifier="BBB", workspace=company.workspace)
        nowhere = f"{company.root}/projects/{company.lea.id}"
        for url in (company.url, f"{company.root}/projects/{unmapped.id}", nowhere):
            requests = self.settings_requests(company, url)
            requests["get"] = lambda name: company.app(name).get(f"{url}/gitlab-sync/")
            requests["run"] = lambda name: company.app(name).post(f"{url}/gitlab-sync/run/")
            for request in requests.values():
                response = request("sue")
                assert response.status_code == 403
                assert response.data == {"error": "You don't have the required permissions."}

    def test_adding_people_gives_a_lead_no_right(self, company, mapped, mocker):
        mocker.patch("beehive.app.views.project.member.project_add_user_email.delay")
        data = {"members": [{"member_id": str(company.sue.id), "role": 15}]}
        assert company.app("lea").post(f"{company.url}/members/", data, format="json").status_code == 201
        for request in self.settings_requests(company, company.url).values():
            assert request("lea").status_code == 403
            assert request("sue").status_code == 403

    def test_engineer_and_lead_in_one_person(self, company, mapped):
        """Sue is engineer of both, and leads one"""
        led = Project.objects.create(name="Case B", identifier="BBB", workspace=company.workspace)
        ProjectMember.objects.create(project=led, member=company.sue, role=20, is_system_engineer=True)
        ProjectMember.objects.create(project=company.project, member=company.sue, role=15, is_system_engineer=True)
        led_url = f"{company.root}/projects/{led.id}"
        sue = company.app("sue")
        data = {"url": URL, "token": "glpat-secret"}
        assert sue.post(f"{led_url}/gitlab/connection/", data, format="json").status_code == 201
        for url, leads in ((led_url, True), (company.url, False)):
            assert sue.put(f"{url}/gitlab-sync/", MAPPING, format="json").status_code == 200
            assert sue.post(f"{url}/gitlab-sync/run/").status_code == 202
            changed = sue.patch(f"{url}/", {"description": "x"}, format="json").status_code
            archived = sue.post(f"{url}/archive/").status_code
            assert (changed, archived) == ((200, 200) if leads else (403, 403))

    def test_the_log_of_the_connection(self, company, connected):
        url = f"{company.url}/gitlab/connection/"
        client = company.app("sam")
        client.patch(url, {"token": "glpat-secret"}, format="json")
        client.patch(url, {"token": "glpat-new"}, format="json")
        client.patch(url, {"url": "http://gitlab.example.com", "token": "glpat-new"}, format="json")
        client.delete(url)
        client.delete(url)
        old = "http://gitlab.example.com"
        project = {"id": str(company.project.id), "name": "Case A"}
        assert [(c.kind, c.data) for c in WorkspaceChange.objects.order_by("created_at")] == [
            ("gitlab_connected", {"project": project, "url": URL}),
            ("gitlab_changed", {"project": project, "url": URL, "old_url": URL, "token_changed": True}),
            ("gitlab_changed", {"project": project, "url": old, "old_url": URL, "token_changed": False}),
            ("gitlab_disconnected", {"project": project, "url": old}),
        ]
        shown = client.get(f"{company.root}/changes/", {"kind": "gitlab", "project": project["id"]})
        assert len(shown.data["results"]) == 4 and "glpat" not in shown.content.decode()
        assert GitlabConnection.objects.count() == 1

    def test_the_log_of_a_mapping(self, company, mapped, gitlab):
        client, url = company.app("sam"), f"{company.url}/gitlab-sync/"
        state = State.objects.get(project=company.project)
        gitlab.find_label.return_value = {"name": "wip"}
        chosen = {"states": [{"state_id": str(state.id), "label": "wip"}]}
        for _ in range(2):
            # The second time nothing changes
            assert client.put(url, {**MAPPING, "include_confidential": True}, format="json").status_code == 200
        for _ in range(2):
            client.patch(url, {"sync_new_items_by_default": False}, format="json")
        for _ in range(2):
            assert client.patch(f"{url}states/", chosen, format="json").status_code == 200
        for _ in range(2):
            client.delete(url)
        log = [change.data for change in WorkspaceChange.objects.order_by("created_at")]
        assert len(log) == 4 and all(entry["project"]["name"] == "Case A" for entry in log)

        def difference(entry):
            return {key: value for key, value in entry["to"].items() if entry["from"][key] != value}

        assert difference(log[0]) == {"include_confidential": True}
        assert difference(log[1]) == {"sync_new_items_by_default": False}
        assert difference(log[2]) == {}
        assert log[2]["states"] == [{"name": "Doing", "from": "status::Doing", "to": "wip"}]
        assert difference(log[3]) == {"is_active": False}
        assert log[0]["to"]["source_path"] == "group/app"

    def test_a_connection_belongs_to_one_project(self, company, mapped, other, gitlab):
        """Rule 4: neither its token nor its groups reach another project"""
        used = gitlab_views.GitlabClient
        assert GitlabConnection.objects.count() == 2
        requests = {
            "sources": lambda client, url: client.get(f"{url}/gitlab/sources/", {"type": "group"}),
            "groups": lambda client, url: client.get(f"{url}/gitlab/groups/7/projects/"),
            "token": lambda client, url: client.patch(f"{url}/gitlab/connection/", {}, format="json"),
            "mapping": lambda client, url: client.put(f"{url}/gitlab-sync/", MAPPING, format="json"),
            "labels": lambda client, url: client.get(f"{url}/gitlab-sync/labels/"),
        }
        a, b = (company.url, "sam", (URL, "glpat-secret")), (other.url, "sue", ("https://b.example.com", "glpat-of-b"))
        for (url, engineer, credentials), stranger in ((a, "sue"), (b, "sam")):
            for what, request in requests.items():
                for name in (engineer, "ada"):
                    used.reset_mock()
                    response = request(company.app(name), url)
                    assert response.status_code == 200, (what, name)
                    assert {call.args for call in used.call_args_list} == {credentials}, (what, name)
                    assert "glpat" not in response.content.decode()
                used.reset_mock()
                assert request(company.app(stranger), url).status_code == 403, what
                used.assert_not_called()
            assert company.app(stranger).get(f"{url}/gitlab/connection/").status_code == 403
        for mapping in GitlabProjectSync.objects.all():
            assert mapping.connection.project_id == mapping.project_id

    def test_a_project_without_a_connection_borrows_none(self, company, mapped, gitlab):
        """Not even for a platform admin"""
        bare = Project.objects.create(name="Case C", identifier="CCC", workspace=company.workspace)
        url, ada, used = f"{company.root}/projects/{bare.id}", company.app("ada"), gitlab_views.GitlabClient
        used.reset_mock()
        assert ada.get(f"{url}/gitlab/connection/").content == b"null"
        for response in (
            ada.get(f"{url}/gitlab/sources/", {"type": "group"}),
            ada.get(f"{url}/gitlab/groups/7/projects/"),
            ada.put(f"{url}/gitlab-sync/", MAPPING, format="json"),
        ):
            assert (response.status_code, response.data) == (400, {"error": "The project is not connected to GitLab"})
        used.assert_not_called()

    def test_disconnecting_stops_only_that_project(self, company, mapped, other):
        """Rule 5"""
        sue, sam = company.app("sue"), company.app("sam")
        assert sue.put(f"{other.url}/gitlab-sync/", MAPPING, format="json").status_code == 200
        assert sam.delete(f"{company.url}/gitlab/connection/").status_code == 204
        assert sue.get(f"{other.url}/gitlab-sync/").data["is_active"] is True
        assert sue.get(f"{other.url}/gitlab/sources/", {"type": "group"}).status_code == 200
        assert sam.get(f"{company.url}/gitlab-sync/").data["is_active"] is False
        # Another server: only the links of this project go
        data = {"url": "https://c.example.com", "token": "glpat-c"}
        assert sam.post(f"{company.url}/gitlab/connection/", data, format="json").status_code == 201
        assert GitlabProjectSync.objects.get().project == other.project

    def test_there_is_none_of_the_workspace(self, company, connected):
        for path in ("connection/", "sources/?type=group", "groups/7/projects/", "mappings/"):
            assert company.app("ada").get(f"{company.root}/gitlab/{path}").status_code == 404

    def test_who_reads_which_log(self, company, mapped, other):
        """Of one project, by its own engineers and leads"""
        WorkspaceChange.objects.all().delete(soft=False)
        for url in (company.url, other.url):
            assert company.app("ada").delete(f"{url}/gitlab/connection/").status_code == 204

        def log(name, project):
            return company.app(name).get(f"{company.root}/changes/", {"kind": "gitlab", "project": str(project.id)})

        allowed({"ada", "sam", "lea"}, lambda name: log(name, company.project))
        allowed({"ada", "sue"}, lambda name: log(name, other.project))
        for project in (company.project, other.project):
            [entry] = log("ada", project).data["results"]
            assert entry["data"]["project"] == {"id": str(project.id), "name": project.name}
        ProjectMember.objects.filter(member=company.lea).update(role=15)
        assert log("lea", company.project).status_code == 403


class TestSystemEngineer:
    """Who becomes one, and when it ends"""

    def set(self, company, by, name, how="patch", **data):
        client = company.app(by)
        if how == "patch":
            return client.patch(f"{company.url}/members/{company.in_project(name).id}/", data, format="json")
        member = {"member_id": str(getattr(company, name).id), "role": 15, **data}
        return client.post(f"{company.url}/members/", {"members": [member]}, format="json")

    @pytest.fixture(autouse=True)
    def mails(self, mocker):
        mocker.patch("beehive.app.views.project.member.project_add_user_email.delay")

    @staticmethod
    def log():
        found = WorkspaceChange.objects.filter(kind="project_engineer_changed").order_by("created_at")
        return [(c.actor.display_name, c.data["member"]["display_name"], c.data["is_system_engineer"]) for c in found]

    @pytest.mark.parametrize("how", ["patch", "add"])
    def test_who_names_them(self, company, how):
        """Who creates projects, from within it. Leading it is not enough. Finn is not in the project."""
        for is_engineer in (True, False):
            for name in EVERYBODY:
                ProjectMember.objects.filter(member=company.max).update(is_system_engineer=not is_engineer)
                code = self.set(company, name, "max", how, is_system_engineer=is_engineer).status_code
                may = name in {"ada", "dora"}
                assert (code < 300) if may else (code == 403), (name, code)
                assert company.in_project("max").is_system_engineer is (is_engineer is may), name
        assert self.log() == [(by, "max", is_engineer) for is_engineer in (True, False) for by in ("ada", "dora")]

    def test_a_lead_adds_people_but_no_engineer(self, company):
        """Rule 1"""
        assert self.set(company, "lea", "otto", "add", is_system_engineer=True).status_code == 403
        assert not ProjectMember.objects.filter(member=company.otto).exists()
        assert self.set(company, "lea", "otto", "add", is_system_engineer=False).status_code == 201
        # What changes nothing is no decision
        assert self.set(company, "lea", "sam", "add").status_code == 201
        assert self.set(company, "lea", "sam", "add", is_system_engineer=True).status_code == 201
        assert company.in_project("sam").is_system_engineer
        assert self.log() == []

    def test_added_as_one(self, company):
        response = self.set(company, "dora", "otto", "add", is_system_engineer=True)
        assert response.status_code == 201
        assert {str(row["member"]): row["is_system_engineer"] for row in response.data} == {str(company.otto.id): True}
        assert self.log() == [("dora", "otto", True)]
        # Several, and one who leads
        assert self.set(company, "ada", "lea", is_system_engineer=True).data["is_system_engineer"] is True
        assert company.in_project("lea").role == 20
        assert ProjectMember.objects.filter(is_system_engineer=True).count() == 3

    def test_it_is_told(self, company):
        assert self.set(company, "ada", "max", is_system_engineer=True).status_code == 200
        data = {
            "project": {"id": str(company.project.id), "name": "Case A"},
            "member": {"id": str(company.max.id), "display_name": "max"},
            "is_system_engineer": True,
        }
        [change] = company.app("dora").get(f"{company.root}/changes/", {"kind": "roles"}).data["results"]
        assert (change["kind"], change["data"]) == ("project_engineer_changed", data)
        told = Notification.objects.filter(entity_name="project_member")
        assert {n.receiver.display_name for n in told} == {"max", "dora", "finn"}
        assert told[0].data == {"kind": "project_engineer_changed", **data}
        assert told[0].project == company.project and told[0].entity_identifier == company.project.id

    @pytest.mark.parametrize("how", ["patch", "add"])
    def test_a_guest_is_none(self, company, how):
        response = self.set(company, "ada", "gus", how, role=5, is_system_engineer=True)
        assert (response.status_code, response.data["code"]) == (400, "ROLE_MISMATCH")
        response = self.set(company, "ada", "sam", how, role=5, is_system_engineer=True)
        assert (response.status_code, response.data["code"]) == (400, "ROLE_MISMATCH")
        assert company.in_project("sam").role == 15
        for value in ("maybe", None):
            assert self.set(company, "ada", "max", how, is_system_engineer=value).status_code == 400
        assert self.log() == []

    @pytest.mark.parametrize("data", [{}, {"is_system_engineer": False}])
    @pytest.mark.parametrize("how", ["patch", "add"])
    def test_a_lead_lowers_one_to_guest(self, company, how, data):
        assert self.set(company, "lea", "sam", how, role=5, **data).status_code < 300
        assert not company.in_project("sam").is_system_engineer
        assert self.log() == [("lea", "sam", False)]
        assert self.set(company, "lea", "sam", how, role=15).status_code < 300
        assert not company.in_project("sam").is_system_engineer

    @pytest.mark.parametrize("how", [way for way in WAYS if way not in ("lowered", "lowered by adding", "v1 lowered")])
    def test_it_ends_with_the_membership(self, company, how, mocker):
        mocker.patch("beehive.app.views.user.base.user_deactivation_email.delay")
        Profile.objects.create(user=company.lea)
        ProjectMember.objects.create(project=company.project, member=company.sue, role=20)
        ProjectMember.objects.filter(member=company.lea).update(is_system_engineer=True)
        row = company.in_project("lea").id
        assert lea_goes(company, how).status_code < 300
        assert not ProjectMember.objects.get(pk=row).is_system_engineer
        by = "lea" if "leaves" in how or how == "account" else "ada"
        assert self.log() == [(by, "lea", False)]
        if how in ("deactivated", "removed", "leaves", "v1 removed", "v1 leaves"):
            assert self.set(company, "ada", "lea", "add").status_code == 201
            assert company.in_project("lea").is_active and not company.in_project("lea").is_system_engineer

    @pytest.mark.parametrize("how", ["lowered", "lowered by adding", "v1 lowered"])
    def test_a_lower_lead_stays_one(self, company, how):
        ProjectMember.objects.create(project=company.project, member=company.sue, role=20)
        ProjectMember.objects.filter(member=company.lea).update(is_system_engineer=True)
        assert lea_goes(company, how).status_code < 300
        assert (company.in_project("lea").role, company.in_project("lea").is_system_engineer) == (15, True)
        assert self.log() == []

    def test_v1_neither_shows_nor_sets_it(self, company):
        row = f"{company.v1_url}/members/{company.in_project('max').id}/"
        response = company.v1("ada").patch(row, {"is_system_engineer": True, "role": 15}, format="json")
        assert response.status_code == 200 and "is_system_engineer" not in response.content.decode()
        assert not company.in_project("max").is_system_engineer
        for path in ("members/", ""):
            assert "is_system_engineer" not in company.v1("ada").get(f"{company.v1_url}/{path}").content.decode()
        guest = company.v1("lea").patch(
            f"{company.v1_url}/members/{company.in_project('sam').id}/", {"role": 5}, format="json"
        )
        assert guest.status_code == 200 and not company.in_project("sam").is_system_engineer

    def test_the_database_refuses_leftovers(self, company):
        for values in ({"is_active": False}, {"role": 5}):
            with pytest.raises(IntegrityError), transaction.atomic():
                ProjectMember.objects.filter(member=company.sam).update(**values)

    def test_the_members_show_it(self, company):
        for name in ("max", "gus"):
            rows = company.app(name).get(f"{company.url}/members/").data
            assert {str(row["member"]) for row in rows if row["is_system_engineer"]} == {str(company.sam.id)}
        detail = company.app("max").get(f"{company.url}/members/{company.in_project('sam').id}/").data
        assert detail["is_system_engineer"] is True
        for name in ("sam", "max"):
            me = company.app(name).get(f"{company.url}/project-members/me/").data
            assert me["is_system_engineer"] is (name == "sam")

    def test_the_projects_show_ones_own(self, company):
        def shown(name):
            client = company.app(name)
            rows = [
                *client.get(f"{company.root}/projects/").data,
                *client.get(f"{company.root}/projects/details/").data,
            ]
            single = client.get(f"{company.url}/")
            if single.status_code == 200:
                rows.append(single.data)
            [value] = {row["is_system_engineer"] for row in rows}
            assert len(rows) >= 2
            return value

        assert shown("sam") is True
        # Null for nobody, neither for a platform admin who is not in it
        assert shown("lea") is shown("gus") is shown("ada") is False
        ProjectMember.objects.filter(member=company.ada).delete(soft=False)
        assert shown("ada") is False
        changed = company.app("ada").patch(f"{company.url}/", {"description": "x"}, format="json")
        assert changed.data["is_system_engineer"] is False
        data = {"name": "New", "identifier": "NEW"}
        created = company.app("ada").post(f"{company.root}/projects/", data, format="json")
        assert (created.status_code, created.data["is_system_engineer"]) == (201, False)

    def test_the_own_flag_costs_no_query_per_project(self, company):
        client = company.app("sam")

        def queries(path):
            with CaptureQueriesContext(connection) as captured:
                assert client.get(f"{company.root}/projects/{path}").status_code == 200
            return len(captured)

        # Without the next number of a work item, which is asked for each
        paths = ("", "details/?fields=id,is_system_engineer")
        before = [queries(path) for path in paths]
        for number in range(3):
            project = Project.objects.create(name=f"P{number}", identifier=f"P{number}", workspace=company.workspace)
            ProjectMember.objects.create(project=project, member=company.sam, role=15, is_system_engineer=True)
        assert [queries(path) for path in paths] == before


class TestComments:
    """Rule 14"""

    @BOTH
    def test_of_somebody_else(self, company, api):
        client, _, url = through(company, api)
        state = State.objects.create(project=company.project, name="Todo", group="unstarted", color="#000000")
        issue = Issue(project=company.project, name="Item", state=state)
        # A guest only sees their own
        issue.save(created_by_id=company.gus.id)

        def comment_of(user):
            comment = IssueComment(
                project=company.project, workspace=company.workspace, issue=issue, comment_html="<p>a</p>", actor=user
            )
            comment.save(created_by_id=user.id)
            path = "issues" if api == "app" else "work-items"
            return f"{url}/{path}/{issue.id}/comments/{comment.id}/"

        for name in EVERYBODY:
            its, others = comment_of(getattr(company, name)), comment_of(company.max)
            in_project = name in {"ada", "dora", "sam", "lea", "max", "gus"}
            for path, may in ((its, in_project), (others, name in {"ada", "max"})):
                data = {"comment_html": "<p>b</p>"}
                changed = client(name).patch(path, data, format="json").status_code
                deleted = client(name).delete(path).status_code
                assert (changed, deleted) == ((200, 204) if may else (403, 403)), (name, path == its)

    def test_the_pictures_in_it(self, company):
        def picture():
            asset = FileAsset(
                workspace=company.workspace,
                project=company.project,
                asset="picture",
                size=1,
                entity_type=FileAsset.EntityTypeContext.COMMENT_DESCRIPTION,
            )
            asset.save(created_by_id=company.max.id)
            return f"/api/assets/v2/workspaces/{company.slug}/projects/{company.project.id}/{asset.id}/"

        allowed({"ada", "max"}, lambda name: company.app(name).delete(picture()))


class TestWhoLeads:
    def test_a_platform_admin_who_joined_does_not_hide_the_lead(self, company):
        ProjectMember.objects.filter(member=company.ada).update(role=20)

        def leads():
            [project] = company.app("ada").get(f"{company.root}/projects-overview/").data["projects"]
            return [lead["display_name"] for lead in project["leads"]]

        assert leads() == ["lea"]
        ProjectMember.objects.filter(member=company.lea).update(is_active=False)
        assert leads() == ["ada"]

    def test_the_project_card(self, company):
        """lead_ids of the list and of the project itself"""

        def leads():
            client = company.app("ada")
            [listed] = client.get(f"{company.root}/projects/details/").data
            assert client.get(f"{company.url}/").data["lead_ids"] == listed["lead_ids"]
            return listed["lead_ids"]

        # The platform admin who joined and a bot do not hide the lead
        ProjectMember.objects.filter(member=company.ada).update(role=20)
        bot = UserFactory(is_bot=True)
        ProjectMember.objects.create(project=company.project, member=bot, role=20)
        assert leads() == [company.lea.id]
        ProjectMember.objects.filter(member=company.max).update(role=20)
        assert leads() == [company.lea.id, company.max.id]
        # Whoever is named in the project, for as long as they lead it
        Project.objects.update(project_lead=company.max)
        assert leads() == [company.max.id]
        Project.objects.update(project_lead=company.dora)
        assert leads() == [company.lea.id, company.max.id]
        ProjectMember.objects.filter(member__in=[company.lea, company.max]).update(role=15)
        assert leads() == [company.ada.id]
        ProjectMember.objects.filter(member=company.ada).update(role=15)
        assert leads() == [company.dora.id]
        Project.objects.update(project_lead=None)
        assert leads() == []

    def test_the_leads_cost_no_query_per_project(self, company):
        client = company.app("ada")

        def queries():
            with CaptureQueriesContext(connection) as captured:
                assert client.get(f"{company.root}/projects/details/?fields=id,lead_ids").status_code == 200
            return len(captured)

        before = queries()
        for number in range(3):
            project = Project.objects.create(name=f"P{number}", identifier=f"P{number}", workspace=company.workspace)
            ProjectMember.objects.create(project=project, member=company.otto, role=20)
        assert queries() == before


def test_another_workspace_gives_no_rights(company):
    """Rights and roles are of one workspace"""
    from beehive.db.models import Workspace

    other = Workspace.objects.create(name="Other", slug="other", owner=UserFactory())
    WorkspaceMember.objects.create(workspace=other, member=company.finn, role=15)
    project = Project.objects.create(name="Theirs", identifier="THEIRS", workspace=other)
    finn = company.app("finn")
    assert finn.post("/api/workspaces/other/projects/", {"name": "x", "identifier": "X"}).status_code == 403
    assert finn.get(f"{company.root}/projects/{project.id}/bookings/").status_code == 404
    assert finn.get(f"/api/workspaces/other/projects/{project.id}/bookings/").status_code == 403
