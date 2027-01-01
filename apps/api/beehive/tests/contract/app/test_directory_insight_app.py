# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Who is in a group of Active Directory, what somebody may do, and what a sync changed"""

import json
import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from ldap3.core.exceptions import LDAPBindError, LDAPSocketOpenError

from beehive.db.models import (
    DirectoryGroupRole,
    DirectoryRun,
    DirectorySync,
    Project,
    ProjectMember,
    User,
    Workspace,
    WorkspaceMember,
)
from beehive.tests.company import allowed, company  # noqa: F401
from beehive.tests.contract.app.test_directory_groups_app import (  # noqa: F401
    ad,
    company_people,
    firm,
    project_people,
    put,
    put_project,
    queued,
    turn_on,
)
from beehive.tests.factories import UserFactory
from beehive.utils import directory_sync
from beehive.utils.directory_sync import apply_at_sign_in, sync_workspace

pytestmark = pytest.mark.contract


@pytest.fixture
def running(firm):  # noqa: F811
    """After the first sync, with no runs"""
    turn_on(firm)
    sync_workspace(firm.workspace.id)
    DirectoryRun.objects.all().delete(soft=False)
    return firm


def people(firm, group, name="ada", project=None, root=None):  # noqa: F811
    query = {"project_id": str(getattr(project, "id", project))} if project else {}
    return firm.app(name).get(f"{root or firm.root}/directory/groups/{group}/people/", query)


def sync(firm, trigger="schedule"):  # noqa: F811
    sync_workspace(firm.workspace.id, trigger)


def runs(firm, name="ada", **query):  # noqa: F811
    response = firm.app(name).get(f"{firm.directory}runs/", query)
    assert response.status_code == 200, response.data
    return response.data["results"]


def sign_in(firm, name):  # noqa: F811
    guid = uuid.UUID(bytes_le=firm.ad.entries[firm.ad.dn(name)]["objectGUID"])
    apply_at_sign_in(User.objects.get(id=getattr(firm, name).id), guid)


def brief(run):
    """{(kind, person, project, from, to)}, with the kinds of roles"""

    def role(value):
        return value["kind"] if isinstance(value, dict) else value

    return {
        (
            change["kind"],
            change["person"]["name"],
            change["project"] and change["project"]["name"],
            role(change["from"]),
            role(change["to"]),
        )
        for change in run["changes"]
    }


def counts(**values):
    return {"joined": 0, "left": 0, "role_changed": 0, "renamed": 0, "projects": 0, "changes": 0, **values}


class TestPeopleOfAGroup:
    def test_who_may(self, running):
        ids, project = running.ids, running.project
        other = Project.objects.create(name="Case B", identifier="BBB", workspace=running.workspace)
        assert put_project(running, project=other, lead=[ids.guests]).status_code == 200
        readers = {"ada", "dora", "finn", "sam", "sue", "lea", "max"}
        # Without a project, and of a group that is not mapped in it: only platform admins
        allowed({"ada"}, lambda name: people(running, ids.team, name))
        allowed({"ada"}, lambda name: people(running, ids.staff, name, project))
        allowed({"ada"}, lambda name: people(running, ids.guests, name, project))
        allowed({"ada"}, lambda name: people(running, ids.team, name, "nonsense"))
        allowed({"ada"}, lambda name: people(running, ids.team, name, uuid.uuid4()))
        allowed(readers, lambda name: people(running, ids.team, name, project))
        # By the right to choose groups, not for its members
        allowed({"ada", "dora", "finn"}, lambda name: people(running, ids.guests, name, other))
        other.delete()
        allowed({"ada"}, lambda name: people(running, ids.guests, name, other))

    def test_nobody_learns_whether_a_group_exists(self, running):
        unmapped = running.ad.group("Secret")
        running.ad.searches.clear()
        answers = [people(running, guid, "max", running.project) for guid in (unmapped, uuid.uuid4())]
        assert [answer.status_code for answer in answers] == [403, 403]
        assert answers[0].data == answers[1].data and running.ad.searches == []

    def test_another_workspace(self, running):
        foreign = Workspace.objects.create(name="Other", slug="other", owner=running.stranger)
        WorkspaceMember.objects.create(workspace=foreign, member=running.stranger, role=20)
        group, project, root = running.ids.team, running.project, f"/api/workspaces/{foreign.slug}"
        assert people(running, group, "stranger").status_code == 403
        assert people(running, group, "stranger", project).status_code == 403
        assert people(running, group, "max", project, root).status_code == 403
        assert people(running, group, "ada", project, root).status_code == 403

    def test_what_is_answered(self, running):
        fake, ids = running.ad, running.ids
        fake.person("Zoe", mail="zoe@example.com")
        fake.person("nobody")
        fake.person("twin a", mail="twin@example.com")
        fake.person("twin b", mail="twin@example.com")
        fake.group("Nested", "Zoe", "nobody", "twin a", rid=7001)
        fake.person("primary", mail="primary@example.com", primary=7001)
        fake.put("A Team", "Nested")
        fake.set("sue", userAccountControl="514")
        User.objects.filter(id=running.max.id).update(avatar="https://example.com/max.png")
        answer = people(running, ids.team).data
        assert (answer["id"], answer["name"], answer["count"]) == (str(ids.team), "A Team", 6)
        assert answer["people"][0] == {
            "name": "max",
            "email": "max@example.com",
            "user_id": str(running.max.id),
            "avatar_url": "https://example.com/max.png",
            "is_disabled": False,
            "reason": None,
        }
        assert [(one["name"], one["user_id"], one["is_disabled"], one["reason"]) for one in answer["people"][1:]] == [
            ("nobody", None, False, "NO_MAIL"),
            ("primary", None, False, None),
            ("sue", str(running.sue.id), True, None),
            ("twin a", None, False, "ACCOUNT_TAKEN"),
            ("Zoe", None, False, None),
        ]
        # It only reads
        assert not User.objects.filter(email="zoe@example.com").exists()

    def test_a_group_that_is_not_mapped(self, running):
        running.ad.person("otto", mail=running.otto.email)
        group = running.ad.group("New", "otto")
        [otto] = people(running, group).data["people"]
        # By the mail, as at the first sync
        assert otto["user_id"] == str(running.otto.id)
        assert people(running, running.ad.group("Empty")).data["people"] == []

    def test_at_most_500_and_the_same_queries(self, running):
        with CaptureQueriesContext(connection) as few:
            people(running, running.ids.team)
        names = [f"p{number:03}" for number in range(510)]
        for name in names:
            running.ad.person(name, mail=f"{name}@example.com")
        UserFactory.create_batch(3)
        running.ad.put("A Team", *names)
        running.ad.page_size = 500
        with CaptureQueriesContext(connection) as many:
            answer = people(running, running.ids.team).data
        assert (len(answer["people"]), answer["count"]) == (500, 512)
        assert len(many) <= len(few) + 2

    @pytest.mark.parametrize(
        "error, code",
        [
            (LDAPSocketOpenError("dc01 svc-password"), "DIRECTORY_UNREACHABLE"),
            (LDAPBindError("svc-password"), "DIRECTORY_REFUSED"),
        ],
    )
    def test_trouble(self, running, error, code):
        running.ad.error = error
        response = people(running, running.ids.team)
        assert response.status_code == 400 and set(response.data) == {"code", "error"}
        assert response.data["code"] == code and "svc" not in str(response.data)

    def test_a_missing_group(self, running):
        running.ad.remove("A Team")
        response = people(running, running.ids.team, "max", running.project)
        assert response.status_code == 400
        assert (response.data["code"], response.data["groups"]) == ("GROUP_NOT_FOUND", ["A Team"])


class TestAccess:
    def access(self, firm, user, name="ada", root=None):  # noqa: F811
        return firm.app(name).get(f"{root or firm.root}/members/{user.id}/access/")

    def test_who_may(self, running):
        allowed({"ada"}, lambda name: self.access(running, running.max, name))
        foreign = Workspace.objects.create(name="Other", slug="other", owner=running.stranger)
        WorkspaceMember.objects.create(workspace=foreign, member=running.stranger, role=20)
        root = f"/api/workspaces/{foreign.slug}"
        assert self.access(running, running.max, "stranger").status_code == 403
        assert self.access(running, running.max, "stranger", root).status_code == 404
        assert self.access(running, running.stranger).status_code == 404
        # Who left with the first sync
        assert self.access(running, running.otto).status_code == 404

    def test_what_is_answered(self, running):
        archived = Project.objects.create(
            name="a first", identifier="FST", workspace=running.workspace, archived_at=timezone.now()
        )
        ProjectMember.objects.create(project=archived, member=running.dora, role=20)
        left = Project.objects.create(name="Left", identifier="LFT", workspace=running.workspace)
        ProjectMember.objects.create(project=left, member=running.dora, role=15, is_active=False)
        gone = Project.objects.create(name="Gone", identifier="GNE", workspace=running.workspace)
        ProjectMember.objects.create(project=gone, member=running.dora, role=15)
        Project.objects.filter(id=gone.id).update(deleted_at=timezone.now())
        ProjectMember.objects.filter(project=running.project, member=running.dora).update(is_active=True)
        answer = self.access(running, running.dora).data
        assert answer["user_id"] == str(running.dora.id)
        assert answer["workspace"] == {
            "role": 15,
            "custom_roles": [{"id": str(running.director.id), "key": "director", "name": running.director.name}],
            "is_from_directory": True,
            "directory_groups": ["Directors"],
        }
        assert [(one["name"], one["is_archived"]) for one in answer["projects"]] == [
            ("a first", True),
            ("Case A", False),
        ]
        assert answer["projects"][0] == {
            "id": str(archived.id),
            "name": "a first",
            "identifier": "FST",
            "logo_props": archived.logo_props,
            "is_archived": True,
            "role": 20,
            "is_system_engineer": False,
            "is_from_directory": False,
            "directory_groups": [],
        }
        [sam] = self.access(running, running.sam).data["projects"]
        assert (sam["is_system_engineer"], sam["is_from_directory"], sam["directory_groups"]) == (
            True,
            True,
            ["A Engineers"],
        )

    def test_the_queries_do_not_grow(self, running):
        with CaptureQueriesContext(connection) as few:
            self.access(running, running.sam)
        for number in range(5):
            project = Project.objects.create(name=f"P{number}", identifier=f"P{number}", workspace=running.workspace)
            ProjectMember.objects.create(project=project, member=running.sam, role=15)
        with CaptureQueriesContext(connection) as many:
            assert len(self.access(running, running.sam).data["projects"]) == 6
        assert len(many) == len(few)


class TestRuns:
    def test_who_may(self, running):
        allowed({"ada"}, lambda name: running.app(name).get(f"{running.directory}runs/"))
        sync(running, "manual")
        foreign = Workspace.objects.create(name="Other", slug="other", owner=running.ada)
        WorkspaceMember.objects.create(workspace=foreign, member=running.ada, role=20)
        assert running.app("ada").get(f"/api/workspaces/{foreign.slug}/directory/runs/").data["results"] == []

    def test_the_first_sync(self, firm):  # noqa: F811
        turn_on(firm)
        sync(firm, "settings")
        [run] = runs(firm)
        assert (run["trigger"], run["status"], run["error"]) == ("settings", "done", None)
        assert run["started_at"] <= run["finished_at"]
        # dora was in the project by hand, ada too
        assert brief(run) == {
            ("left", "otto", None, "member", None),
            ("joined", "sue", "Case A", None, "member"),
            ("left", "ada", "Case A", "member", None),
            ("left", "dora", "Case A", "member", None),
            ("left", "gus", "Case A", "guest", None),
        }
        assert run["counts"] == counts(joined=1, left=4, projects=1, changes=5)
        [joined] = [change for change in run["changes"] if change["kind"] == "joined"]
        assert joined == {
            "kind": "joined",
            "person": {"id": str(firm.sue.id), "name": "sue"},
            "project": {"id": str(firm.project.id), "name": "Case A"},
            "from": None,
            "to": "member",
            "groups": ["A Team"],
        }

    def test_joined_left_changed_and_renamed(self, running):
        fake = running.ad
        fake.person("new", mail="new@example.com")
        fake.put("Staff", "new")
        fake.put("A Team", "new")
        fake.take("Staff", "sue")
        fake.take("A Team", "sue")
        fake.take("Directors", "finn")
        fake.put("Staff", "finn")
        fake.put("A Leads", "sam")
        fake.set("max", displayName="Max Wang")
        sync(running)
        [run] = runs(running)
        assert brief(run) == {
            ("joined", "new", None, None, "member"),
            ("joined", "new", "Case A", None, "member"),
            ("left", "sue", None, "member", None),
            ("left", "sue", "Case A", "member", None),
            ("role_changed", "finn", None, "custom", "member"),
            ("role_changed", "sam", "Case A", "engineer", "lead"),
            ("renamed", "Max Wang", None, "max", "Max Wang"),
        }
        assert run["counts"] == counts(joined=1, left=1, role_changed=2, renamed=1, projects=1, changes=7)
        found = {(change["person"]["name"], bool(change["project"])): change for change in run["changes"]}
        assert found["sue", False]["groups"] == ["Staff"] and found["sue", True]["groups"] == ["A Team"]
        assert found["sam", True]["groups"] == ["A Engineers", "A Leads"]
        director = running.director
        assert found["finn", False]["from"] == {
            "kind": "custom",
            "custom_role": str(director.id),
            "custom_roles": [{"id": str(director.id), "key": "director", "name": director.name}],
        }
        # The workspace first
        assert [bool(change["project"]) for change in run["changes"]] == [False] * 4 + [True] * 3
        assert "@" not in json.dumps(run, default=str)

    def test_who_leaves_only_a_project(self, running):
        """The groups that gave the role are told, although the membership no longer has them"""
        running.ad.take("A Team", "max")
        running.ad.take("A Engineers", "sam")
        sync(running)
        [run] = runs(running)
        assert [(change["person"]["name"], change["from"], change["groups"]) for change in run["changes"]] == [
            ("max", "member", ["A Team"]),
            ("sam", "engineer", ["A Engineers"]),
        ]
        assert run["counts"] == counts(left=2, projects=1, changes=2)

    def test_a_guest_of_the_workspace_is_lowered_in_projects(self, running):
        running.ad.take("Staff", "lea", "max")
        running.ad.put("Guests", "lea", "max")
        running.ad.put("A Leads", "max")
        sync(running)
        [run] = runs(running)
        assert brief(run) == {
            ("role_changed", name, project, before, "guest")
            for name in ("lea", "max")
            for project, before in ((None, "member"), ("Case A", "lead" if name == "lea" else "member"))
        }

    def test_an_admin_who_is_lowered(self, running):
        running.ad.put("Admins", "dora")
        sync(running)
        running.ad.take("Admins", "ada")
        running.ad.put("Staff", "ada")
        sync(running)
        assert [brief(run) for run in runs(running, "dora")] == [
            {("role_changed", "ada", None, "admin", "member")},
            {("role_changed", "dora", None, "custom", "admin")},
        ]

    def test_quiet_ones(self, running):
        sync(running)
        assert runs(running) == []
        for trigger in ("manual", "settings"):
            sync(running, trigger)
        assert [(run["trigger"], run["counts"], run["changes"]) for run in runs(running)] == [
            ("settings", counts(), []),
            ("manual", counts(), []),
        ]

    def test_the_same_failure_once(self, running):
        running.ad.error = LDAPSocketOpenError("svc-password")
        for _ in range(3):
            sync(running)
        [run] = runs(running)
        assert (run["status"], run["error"], run["changes"]) == ("failed", {"code": "DIRECTORY_UNREACHABLE"}, [])
        running.ad.error = LDAPBindError("svc-password")
        sync(running)
        assert len(runs(running)) == 2
        # By hand there is always an answer
        sync(running, "manual")
        assert len(runs(running)) == 3
        running.ad.error = None
        sync(running)
        assert len(runs(running)) == 3
        # It did not fail in between
        running.ad.error = LDAPBindError("svc-password")
        sync(running)
        assert len(runs(running)) == 4

    def test_a_missing_group(self, running):
        running.ad.remove("A Team")
        for _ in range(2):
            sync(running)
        [run] = runs(running)
        assert (run["status"], run["error"]) == ("done", {"code": "GROUP_NOT_FOUND", "groups": ["A Team"]})

    def test_a_step_that_fails_is_not_reported_but_those_before_are(self, running):
        running.ad.take("Staff", "sue")
        running.ad.take("A Team", "max", "sue")
        with patch.object(directory_sync, "_record_members", side_effect=[None, RuntimeError]):
            sync(running)
        [run] = runs(running)
        assert (run["status"], run["error"]) == ("failed", {"code": "FAILED"})
        assert {change[:3] for change in brief(run)} == {("left", "sue", None), ("left", "sue", "Case A")}
        assert "max" in project_people(running) and "sue" not in company_people(running)
        with patch.object(directory_sync, "end_sessions", side_effect=RuntimeError):
            running.ad.take("Guests", "gus")
            sync(running, "manual")
        assert runs(running)[0]["changes"] == [] and "gus" in company_people(running)

    def test_a_retry_is_not_told_twice(self, running):
        running.ad.take("Staff", "sue")
        running.ad.take("A Team", "sue", "max")
        lock, calls = directory_sync._lock, []

        def outdated_at(*numbers):
            def locked(*args):
                calls.append(1)
                if len(calls) in numbers:
                    raise directory_sync.Outdated()
                return lock(*args)

            return locked

        # The first attempt before the workspace, the second one after it
        with patch.object(directory_sync, "_lock", outdated_at(1, 3)):
            sync(running)
        assert len(calls) == 5
        [run] = runs(running)
        assert run["status"] == "done" and run["counts"] == counts(left=2, projects=1, changes=3)

    def test_turned_off_after_something_changed(self, running):
        running.ad.take("Staff", "sue")
        running.ad.take("A Team", "sue")
        apply_to_workspace = directory_sync._apply_to_workspace

        def then_off(*args):
            changes = apply_to_workspace(*args)
            DirectorySync.objects.update(enabled=False)
            return changes

        with patch.object(directory_sync, "_apply_to_workspace", then_off):
            sync(running)
        [run] = runs(running)
        assert (run["status"], run["error"]) == ("failed", {"code": "DIRECTORY_OFF"}) and run["changes"]

    def test_at_most_200_changes(self, running):
        for number in range(205):
            running.ad.person(f"n{number}", mail=f"n{number}@example.com")
        running.ad.put("Staff", *(f"n{number}" for number in range(205)))
        running.ad.page_size = 500
        sync(running)
        [run] = runs(running)
        assert len(run["changes"]) == 200 and run["counts"] == counts(joined=205, changes=205)

    def test_the_newest_200_in_pages(self, running):
        other = Workspace.objects.create(name="Other", slug="other", owner=running.ada)
        now = timezone.now()
        for workspace, number in ((running.workspace, 205), (other, 1)):
            made = DirectoryRun.objects.bulk_create(
                DirectoryRun(workspace=workspace, trigger="manual", started_at=now) for _ in range(number)
            )
            for age, run in enumerate(made, 1):
                run.created_at = now - timedelta(minutes=age)
            DirectoryRun.objects.bulk_update(made, ["created_at"])
        sync(running, "manual")
        kept = DirectoryRun.all_objects.filter(workspace=running.workspace)
        assert kept.count() == 200 and kept.earliest("created_at").created_at == now - timedelta(minutes=199)
        assert DirectoryRun.objects.filter(workspace=other).count() == 1
        first = running.app("ada").get(f"{running.directory}runs/").data
        assert len(first["results"]) == 20 and first["next_page_results"]
        second = runs(running, cursor=first["next_cursor"])
        assert len(second) == 20 and second[0]["finished_at"] < first["results"][-1]["finished_at"]

    def test_the_last_one(self, running):
        sync(running, "manual")
        with CaptureQueriesContext(connection) as queries:
            answer = running.app("ada").get(running.directory).data["last_run"]
        [query] = [one["sql"] for one in queries if 'FROM "directory_runs"' in one["sql"]]
        assert '"changes"' not in query
        [run] = runs(running)
        assert answer == {key: value for key, value in run.items() if key != "changes"}

    def test_it_is_there_before_the_sync_is_said_to_be_over(self, running):
        save, seen = directory_sync._save_result, []

        def save_result(*args, **values):
            seen.append(DirectoryRun.objects.count())
            save(*args, **values)

        with patch.object(directory_sync, "_save_result", save_result):
            sync(running, "manual")
        assert seen == [1]

    @pytest.mark.django_db(transaction=True)
    def test_a_run_that_cannot_be_saved(self, running):
        running.ad.take("A Team", "sue", "max")
        running.ad.take("Staff", "sue")
        with patch.object(directory_sync, "RUNS_KEPT", "nonsense"):
            sync(running)
            running.ad.take("Staff", "max")
            sign_in(running, "max")
        assert not {"sue", "max"} & set(company_people(running))
        found = DirectorySync.objects.get()
        assert (found.error, found.running_since) == (None, None) and found.last_success_at
        assert runs(running) == []

    def test_at_sign_in(self, running):
        sign_in(running, "max")
        assert runs(running) == []
        running.ad.take("A Team", "max")
        running.ad.put("A Leads", "max")
        running.ad.take("Staff", "sue")
        with CaptureQueriesContext(connection) as queries:
            sign_in(running, "max")
        # Saved, and the old ones deleted
        assert len([one for one in queries if '"directory_runs"' in one["sql"]]) == 2
        [run] = runs(running)
        assert (run["trigger"], run["status"]) == ("sign_in", "done")
        assert brief(run) == {("role_changed", "max", "Case A", "member", "lead")}

    def test_who_started_it(self, running, django_capture_on_commit_callbacks):
        def started(request):
            running.queued.reset_mock()
            with django_capture_on_commit_callbacks(execute=True):
                assert request().status_code < 300
            [call] = running.queued.call_args_list
            return call.args

        workspace_id = str(running.workspace.id)
        assert started(lambda: running.app("ada").post(f"{running.directory}sync/")) == (workspace_id, "manual")
        assert started(lambda: put(running)) == (workspace_id, "settings")
        group = [running.ids.leads]
        assert started(lambda: put_project(running, lead=group)) == (workspace_id, "settings")
        assert DirectoryGroupRole.objects.filter(project=running.project).count() == 1
