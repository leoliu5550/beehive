# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Whether single work items are synced with GitLab: the endpoint, the choice at creation and the project's default"""
# ruff: noqa: F811

import json

import pytest
from django.utils import timezone

from beehive.app.views.gitlab import base as views
from beehive.bgtasks.gitlab_sync_task import push_work_item_to_gitlab, sync_gitlab_mapping
from beehive.db.models import (
    DeployBoard,
    DraftIssue,
    GitlabConnection,
    GitlabIssueSwitch,
    GitlabIssueSync,
    GitlabProjectSync,
    Intake,
    Issue,
    IssueActivity,
    Project,
    ProjectMember,
)
from beehive.utils.gitlab.sync import GitlabSyncer

from .test_gitlab_work_item_app import WEB_URL, client_for, gitlab, issue, link, project, url  # noqa: F401

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture(autouse=True)
def _no_tasks(mocker, settings):
    settings.APP_BASE_URL = settings.WEB_URL = "http://testserver"
    mocker.patch("celery.app.task.Task.apply_async")


@pytest.fixture
def push(mocker):
    return mocker.patch.object(push_work_item_to_gitlab, "apply_async")


@pytest.fixture
def mapping(link):
    """With one linked work item, issue"""
    return link.project_sync


@pytest.fixture
def switch_url(url):
    return f"{url}sync/"


@pytest.fixture
def issues_url(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/"


def is_off(issue_id):
    return GitlabIssueSwitch.objects.filter(issue_id=issue_id, is_enabled=False).exists()


class TestGet:
    def test_linked(self, session_client, link, switch_url):
        response = session_client.get(switch_url)
        assert response.status_code == 200
        assert response.data == {"enabled": True, "is_linked": True, "url": WEB_URL, "can_change": True}

    @pytest.mark.parametrize("is_old", [True, False])
    def test_not_linked(self, session_client, link, issue, switch_url, is_old):
        link.delete(soft=False)
        created_at = "2020-01-01T00:00:00Z" if is_old else timezone.now()
        Issue.objects.filter(pk=issue.pk).update(created_at=created_at)
        expected = {"enabled": not is_old, "is_linked": False, "url": None, "can_change": True}
        assert session_client.get(switch_url).data == expected

    @pytest.mark.parametrize("reason", ["none", "paused", "disconnected"])
    def test_null_without_an_active_mapping(self, session_client, link, switch_url, reason):
        if reason == "none":
            GitlabProjectSync.objects.all().delete()
        elif reason == "paused":
            GitlabProjectSync.objects.update(is_active=False)
        else:
            GitlabConnection.objects.update(token="")
        response = session_client.get(switch_url)
        assert (response.status_code, response.content) == (200, b"null")
        response = session_client.put(switch_url, {"enabled": False}, format="json")
        assert response.status_code == 400 and response.data["error"]
        assert not GitlabIssueSwitch.objects.exists()

    def test_the_url_of_a_confidential_issue_is_not_shown(self, session_client, link, switch_url):
        GitlabIssueSync.objects.update(is_confidential=True)
        for enabled in (True, False):
            data = session_client.put(switch_url, {"enabled": enabled}, format="json").data
            assert (data["is_linked"], data["url"]) == (True, None)

    def test_deleted_in_gitlab(self, session_client, link, switch_url):
        GitlabIssueSync.objects.update(is_deleted_in_gitlab=True)
        expected = {"enabled": False, "is_linked": True, "url": None, "can_change": False}
        assert session_client.get(switch_url).data == expected
        for enabled in (True, False):
            response = session_client.put(switch_url, {"enabled": enabled}, format="json")
            assert response.status_code == 400 and response.data["error"]
        assert not GitlabIssueSwitch.objects.exists()

    def test_not_through_another_project(self, session_client, link, workspace, issue, switch_url, create_user):
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        ProjectMember.objects.create(project=other, member=create_user, role=20)
        wrong = switch_url.replace(str(issue.project_id), str(other.id))
        assert session_client.get(wrong).status_code == 404
        assert session_client.put(wrong, {"enabled": False}, format="json").status_code == 404


class TestPut:
    def test_off_and_on(
        self, session_client, link, issue, switch_url, push, create_user, django_capture_on_commit_callbacks
    ):
        before = Issue.objects.get(pk=issue.pk).updated_at
        with django_capture_on_commit_callbacks(execute=True):
            response = session_client.put(switch_url, {"enabled": False}, format="json")
        off = {"enabled": False, "is_linked": True, "url": WEB_URL, "can_change": True}
        assert (response.status_code, response.data) == (200, off)
        assert session_client.get(switch_url).data == off
        push.assert_not_called()
        with django_capture_on_commit_callbacks(execute=True):
            response = session_client.put(switch_url, {"enabled": True}, format="json")
        assert response.data == {**off, "enabled": True}
        push.assert_called_once_with((str(link.project_sync_id), str(issue.id)), countdown=3)
        # Other clients would take it for an edit, and so would the sync
        assert Issue.objects.get(pk=issue.pk).updated_at == before
        activities = IssueActivity.objects.filter(issue=issue).order_by("created_at")
        assert list(activities.values_list("field", "verb", "old_value", "new_value", "actor")) == [
            ("gitlab_sync", "updated", "on", "off", create_user.id),
            ("gitlab_sync", "updated", "off", "on", create_user.id),
        ]
        assert GitlabIssueSwitch.objects.count() == 1

    def test_shown_in_the_history(self, session_client, link, switch_url):
        session_client.put(switch_url, {"enabled": False}, format="json")
        history = session_client.get(switch_url.replace("gitlab/sync/", "history/"))
        assert history.status_code == 200
        assert "gitlab_sync" in [entry.get("field") for entry in json.loads(history.content)]

    def test_the_same_again_changes_nothing(
        self, session_client, link, switch_url, push, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            assert session_client.put(switch_url, {"enabled": True}, format="json").data["enabled"] is True
        assert not GitlabIssueSwitch.objects.exists()
        session_client.put(switch_url, {"enabled": False}, format="json")
        changed_at = GitlabIssueSwitch.objects.get().changed_at
        session_client.put(switch_url, {"enabled": False}, format="json")
        assert GitlabIssueSwitch.objects.get().changed_at == changed_at
        assert IssueActivity.objects.count() == 1
        push.assert_not_called()

    def test_one_from_before_the_mapping(self, session_client, link, issue, switch_url):
        link.delete(soft=False)
        Issue.objects.filter(pk=issue.pk).update(created_at="2020-01-01T00:00:00Z")
        assert session_client.put(switch_url, {"enabled": True}, format="json").data["enabled"] is True
        assert session_client.get(switch_url).data["enabled"] is True

    @pytest.mark.parametrize("data", [{}, {"enabled": None}, {"enabled": "maybe"}])
    def test_invalid(self, session_client, link, switch_url, data):
        response = session_client.put(switch_url, data, format="json")
        assert response.status_code == 400 and isinstance(response.data["error"], str)

    @pytest.mark.parametrize("role, get, put", [(20, 200, 200), (15, 200, 200), (5, 200, 403), (None, 403, 403)])
    def test_permissions(self, workspace, project, link, switch_url, role, get, put):
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=True)
        client = client_for(workspace, project, role)
        response = client.get(switch_url)
        assert response.status_code == get
        if get == 200:
            assert response.data["can_change"] is (put == 200)
        assert client.put(switch_url, {"enabled": False}, format="json").status_code == put
        assert GitlabIssueSwitch.objects.exists() is (put == 200)

    def test_a_guest_who_may_not_see_the_work_item(self, workspace, project, link, issue, switch_url):
        client = client_for(workspace, project, 5)
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=False)
        assert client.get(switch_url).status_code == 403
        Issue.objects.filter(pk=issue.pk).update(created_by=client.user)
        response = client.get(switch_url)
        assert response.status_code == 200 and response.data["can_change"] is False

    def test_a_member_of_another_project(self, workspace, link, switch_url):
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        client = client_for(workspace, other, 20)
        assert client.get(switch_url).status_code == 403
        assert client.put(switch_url, {"enabled": False}, format="json").status_code == 403


def test_time_tracking_while_off(session_client, link, url, switch_url, gitlab):
    session_client.put(switch_url, {"enabled": False}, format="json")
    response = session_client.get(url)
    assert (response.status_code, response.content) == (200, b"null")
    response = session_client.patch(url, {"add_time_spent": 600}, format="json")
    assert response.status_code == 400 and response.data["error"]
    assert gitlab.calls == []
    session_client.put(switch_url, {"enabled": True}, format="json")
    assert session_client.get(url).data["web_url"] == WEB_URL


class TestCreate:
    @pytest.mark.parametrize("default", [True, False])
    @pytest.mark.parametrize("choice", [True, False, None, "left out"])
    def test_choice_and_default(self, session_client, mapping, issues_url, default, choice):
        GitlabProjectSync.objects.update(sync_new_items_by_default=default)
        data = {"name": "New"} if choice == "left out" else {"name": "New", "gitlab_sync": choice}
        response = session_client.post(issues_url, data, format="json")
        assert response.status_code == 201 and "gitlab_sync" not in response.data
        expected = choice if isinstance(choice, bool) else default
        assert is_off(response.data["id"]) is not expected
        assert session_client.get(f"{issues_url}{response.data['id']}/gitlab/sync/").data["enabled"] is expected

    def test_a_form_that_leaves_it_out(self, session_client, mapping, issues_url):
        """There a missing boolean usually counts as false"""
        response = session_client.post(issues_url, {"name": "New"}, format="multipart")
        assert response.status_code == 201 and not is_off(response.data["id"])

    def test_not_a_boolean(self, session_client, mapping, issues_url):
        assert session_client.post(issues_url, {"name": "New", "gitlab_sync": "x"}, format="json").status_code == 400

    @pytest.mark.parametrize("is_mapped", [True, False])
    def test_ignored_without_an_active_mapping(self, session_client, mapping, issues_url, is_mapped):
        if is_mapped:
            GitlabProjectSync.objects.update(is_active=False)
        else:
            GitlabProjectSync.objects.all().delete()
        response = session_client.post(issues_url, {"name": "New", "gitlab_sync": False}, format="json")
        assert response.status_code == 201 and not GitlabIssueSwitch.objects.exists()

    def test_an_edit_does_not_change_it(self, session_client, mapping, issue, issues_url):
        response = session_client.patch(f"{issues_url}{issue.id}/", {"name": "X", "gitlab_sync": False}, format="json")
        assert response.status_code == 204 and not GitlabIssueSwitch.objects.exists()


class TestDefaultOnEveryPath:
    """Each request creates one work item besides the one that is there"""

    @pytest.fixture(autouse=True)
    def off_by_default(self, mapping):
        GitlabProjectSync.objects.update(sync_new_items_by_default=False)

    @staticmethod
    def created(issue):
        return Issue.objects.exclude(pk=issue.pk).get().id

    @pytest.fixture
    def intake(self, workspace, project):
        Project.objects.filter(pk=project.pk).update(intake_view=True)
        return Intake.objects.create(name="Intake", project=project, workspace=workspace)

    def test_sub_item(self, session_client, issues_url, issue):
        response = session_client.post(issues_url, {"name": "Sub", "parent_id": str(issue.id)}, format="json")
        assert response.status_code == 201 and is_off(response.data["id"])

    @pytest.mark.parametrize("choice", [None, True])
    def test_draft(self, session_client, workspace, project, issue, create_user, choice):
        draft = DraftIssue(name="Draft", workspace=workspace, project=project)
        draft.save(created_by_id=create_user.id)
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/draft-to-issue/{draft.id}/",
            {"name": "Draft", "gitlab_sync": choice},
            format="json",
        )
        assert response.status_code == 201, response.data
        assert is_off(self.created(issue)) is not choice

    def test_intake_where_nobody_can_choose(self, session_client, workspace, project, issue, intake):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/",
            {"issue": {"name": "Asked", "gitlab_sync": True}},
            format="json",
        )
        assert response.status_code == 200, response.data
        assert is_off(self.created(issue))

    def test_public_intake(self, session_client, workspace, project, issue, intake):
        board = DeployBoard.objects.create(
            entity_name="project", entity_identifier=project.id, project=project, workspace=workspace, intake=intake
        )
        response = session_client.post(
            f"/api/public/anchor/{board.anchor}/intakes/{intake.id}/intake-issues/",
            {"issue": {"name": "Asked", "priority": "low"}},
            format="json",
        )
        assert response.status_code == 200, response.data
        assert is_off(self.created(issue))

    def test_external_api(self, api_key_client, workspace, project, issue):
        # The field is unknown there, so it is ignored
        response = api_key_client.post(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/",
            {"name": "New", "gitlab_sync": True},
            format="json",
        )
        assert response.status_code == 201, response.data
        assert "gitlab_sync" not in response.data and is_off(self.created(issue))

    def test_intake_of_the_external_api(self, api_key_client, workspace, project, issue, intake):
        response = api_key_client.post(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/",
            {"issue": {"name": "Asked"}},
            format="json",
        )
        assert response.status_code == 201, response.data
        assert is_off(self.created(issue))


class TestProjectDefault:
    SOURCE = {"source_type": "group", "source_id": 7, "default_gitlab_project_id": 100}
    OFF = {"sync_new_items_by_default": False}

    @pytest.fixture
    def mapping_url(self, workspace, project):
        return f"/api/workspaces/{workspace.slug}/projects/{project.id}/gitlab-sync/"

    @pytest.fixture
    def client_class(self, mocker, link):
        client_class = mocker.patch.object(views, "GitlabClient")
        client = client_class.return_value
        client.source.return_value = {"id": 7, "name": "G", "full_path": "group", "web_url": "https://x"}
        client.projects.return_value = [{"id": 100, "path_with_namespace": "group/app"}]
        return client_class

    @pytest.fixture
    def admin(self, workspace, project):
        """The system engineer of the project, no admin of the workspace"""
        client = client_for(workspace, project, 15)
        ProjectMember.objects.filter(member=client.user).update(is_system_engineer=True)
        return client

    @pytest.mark.parametrize("method", ["put", "patch"])
    def test_change(self, admin, mapping, mapping_url, client_class, method):
        assert admin.get(mapping_url).data["sync_new_items_by_default"] is True
        GitlabProjectSync.objects.update(cursor="2026-01-01T00:00:00Z")
        running = GitlabProjectSync.objects.get()
        data = {**self.SOURCE, **self.OFF} if method == "put" else self.OFF
        response = getattr(admin, method)(mapping_url, data, format="json")
        assert response.status_code == 200 and response.data["sync_new_items_by_default"] is False
        assert response.data == admin.get(mapping_url).data
        assert GitlabProjectSync.objects.get().cursor == running.cursor
        # Which a running sync asks before each item, to see whether it is still wanted
        assert GitlabSyncer(running)._settings_unchanged().exists()

    @pytest.mark.parametrize("left_out", [{}, {"sync_new_items_by_default": None}])
    def test_put_without_it_keeps_it(self, admin, mapping, mapping_url, client_class, left_out):
        GitlabProjectSync.objects.update(**self.OFF)
        response = admin.put(mapping_url, {**self.SOURCE, **left_out}, format="json")
        assert response.status_code == 200 and response.data["sync_new_items_by_default"] is False

    @pytest.mark.parametrize("is_active", [True, False])
    def test_patch_neither_asks_gitlab_nor_syncs(self, admin, mapping, mapping_url, client_class, mocker, is_active):
        queued = mocker.patch.object(sync_gitlab_mapping, "delay")
        GitlabProjectSync.objects.update(is_active=is_active, last_error="GitLab could not be reached")
        before = GitlabProjectSync.objects.values().get()
        assert admin.patch(mapping_url, self.OFF, format="json").status_code == 200
        client_class.assert_not_called()
        queued.assert_not_called()
        after = GitlabProjectSync.objects.values().get()
        changed = {key for key in before if before[key] != after[key]}
        assert changed - {"updated_at", "updated_by_id"} == {"sync_new_items_by_default"}

    @pytest.mark.parametrize(
        "data",
        [
            {},
            [],
            {"sync_new_items_by_default": None},
            {"sync_new_items_by_default": "maybe"},
            {"sync_new_items_by_default": False, "is_active": False},
            {"is_active": False},
        ],
    )
    def test_patch_takes_nothing_else(self, admin, mapping, mapping_url, data):
        response = admin.patch(mapping_url, data, format="json")
        assert response.status_code == 400 and isinstance(response.data["error"], str)
        stored = GitlabProjectSync.objects.get()
        assert stored.sync_new_items_by_default is True and stored.is_active is True

    def test_patch_without_a_mapping(self, admin, mapping_url):
        response = admin.patch(mapping_url, self.OFF, format="json")
        assert response.status_code == 400 and response.data["error"]

    @pytest.mark.parametrize("role", [20, 15, 5, None])
    def test_who_may_not(self, workspace, project, mapping, mapping_url, client_class, role):
        client = client_for(workspace, project, role)
        assert client.put(mapping_url, {**self.SOURCE, **self.OFF}, format="json").status_code == 403
        assert client.patch(mapping_url, self.OFF, format="json").status_code == 403
        assert GitlabProjectSync.objects.get().sync_new_items_by_default is True

    def test_an_admin_of_another_project_may_not(self, workspace, mapping, mapping_url):
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        assert client_for(workspace, other, 20).patch(mapping_url, self.OFF, format="json").status_code == 403

    def test_existing_work_items_stay_as_they_are(self, admin, mapping, mapping_url, switch_url):
        admin.patch(mapping_url, self.OFF, format="json")
        assert admin.get(switch_url).data["enabled"] is True
