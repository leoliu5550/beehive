# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A private project is one that nobody outside learns about. A workspace member
who was never in it, and one who left it, look for it wherever the web app shows
things of several projects."""

from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from beehive.db.models import (
    APIToken,
    Cycle,
    CycleIssue,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueSubscriber,
    IssueView,
    Label,
    Module,
    ModuleIssue,
    Notification,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    State,
    UserFavorite,
    UserRecentVisit,
    WorkspaceMember,
)
from beehive.tests.factories import UserFactory

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

# In the name of everything the project has
SECRET = "Zeppelin"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def insider(workspace):
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def secret(workspace, insider):
    """A private project with one of everything, all of it the insider's"""
    project = Project.objects.create(name=f"{SECRET} project", identifier="ZEP", workspace=workspace)
    assert project.network == 0
    ProjectMember.objects.create(project=project, member=insider, role=20)
    scope = {"project": project, "workspace": workspace}
    now = timezone.now()
    state = State.objects.create(name=f"{SECRET} state", group="started", color="#fff", default=True, **scope)
    issue = Issue(name=f"{SECRET} issue", state=state, start_date=now.date(), target_date=now.date(), **scope)
    issue.save(created_by_id=insider.id)
    IssueAssignee.objects.create(issue=issue, assignee=insider, **scope)
    IssueSubscriber.objects.create(issue=issue, subscriber=insider, **scope)
    IssueActivity.objects.create(
        issue=issue, actor=insider, verb="updated", field="name", new_value=f"{SECRET} issue", **scope
    )
    dates = {"start_date": now - timedelta(days=1), "end_date": now + timedelta(days=1)}
    cycle = Cycle.objects.create(name=f"{SECRET} cycle", owned_by=insider, **dates, **scope)
    CycleIssue.objects.create(cycle=cycle, issue=issue, **scope)
    module = Module.objects.create(name=f"{SECRET} module", **scope)
    ModuleIssue.objects.create(module=module, issue=issue, **scope)
    label = Label.objects.create(name=f"{SECRET} label", **scope)
    view = IssueView.objects.create(name=f"{SECRET} view", owned_by=insider, access=1, query={}, **scope)
    page = Page.objects.create(name=f"{SECRET} page", workspace=workspace, owned_by=insider)
    ProjectPage.objects.create(page=page, **scope)
    things = [project, state, issue, cycle, module, label, view, page]
    return SimpleNamespace(project=project, issue=issue, ids=[str(thing.id) for thing in things])


@pytest.fixture(params=["never in it", "left it"])
def outsider(request, workspace, secret):
    """Has a project of their own, so that lists are not empty for want of any"""
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    own = Project.objects.create(name="Own project", identifier="OWN", workspace=workspace)
    ProjectMember.objects.create(project=own, member=user, role=20)
    if request.param == "left it":
        scope = {"project": secret.project, "workspace": workspace}
        ProjectMember.objects.create(member=user, role=20, is_active=False, **scope)
        for entity, identifier in (("project", secret.project.id), ("issue", secret.issue.id)):
            visit = {"entity_name": entity, "entity_identifier": identifier, "visited_at": timezone.now()}
            UserRecentVisit.objects.create(user=user, **visit, **scope)
        UserFavorite.objects.create(
            user=user, entity_type="project", entity_identifier=secret.project.id, name=secret.project.name, **scope
        )
        IssueSubscriber.objects.create(issue=secret.issue, subscriber=user, **scope)
    return user


def assert_nothing(response, secret, statuses=(200,)):
    assert response.status_code in statuses, response.content
    text = b"".join(response).decode() if response.streaming else response.content.decode()
    if response.headers.get("Content-Encoding") == "gzip":
        import gzip

        text = gzip.decompress(response.content).decode()
    for clue in (SECRET, "ZEP", *secret.ids):
        assert clue not in text


WORKSPACE_PATHS = [
    "projects/",
    "projects/details/",
    f"search/?search={SECRET}&workspace_search=true",
    "search/?search=ZEP&workspace_search=true",
    "entity-search/?query_type=project,issue,cycle,module,page,user_mention&count=50",
    f"entity-search/?query_type=project,issue,cycle,module,page&query={SECRET}",
    "issues/",
    "views/",
    "labels/",
    "states/",
    "estimates/",
    "modules/",
    "cycles/",
    "project-members/",
    "user-favorites/",
    "project-stats/",
    "analytics/?x_axis=state_id&y_axis=issue_count",
    "advance-analytics-stats/?type=work-items",
    "advance-analytics-charts/?type=custom-work-items&x_axis=CYCLES&y_axis=WORK_ITEM_COUNT",
    "users/notifications/",
    "bookings/me/",
    "absences/",
    "calendar/",
]


@pytest.mark.parametrize("path", WORKSPACE_PATHS)
def test_workspace_lists(workspace, secret, insider, outsider, path):
    assert_nothing(client_for(outsider).get(f"/api/workspaces/{workspace.slug}/{path}"), secret)


def test_the_lists_do_show_it_to_the_insider(workspace, secret, insider):
    """Or the test above would prove nothing"""
    client = client_for(insider)
    shown = set()
    for path in WORKSPACE_PATHS:
        response = client.get(f"/api/workspaces/{workspace.slug}/{path}")
        try:
            assert_nothing(response, secret)
        except AssertionError:
            shown.add(path)
    empty = {"views/", "estimates/", "user-favorites/", "users/notifications/", "bookings/me/"}
    # The last two say nothing of projects at all
    empty |= {"absences/", "calendar/"}
    assert set(WORKSPACE_PATHS) - shown == empty


def test_project_by_id(workspace, secret, outsider):
    client = client_for(outsider)
    base = f"/api/workspaces/{workspace.slug}/projects/{secret.project.id}/"
    paths = ["", "issues/", f"issues/{secret.issue.id}/", "members/", "states/", "cycles/", "modules/", "views/"]
    paths += ["pages/", "issue-labels/", "bookings/", "gitlab-sync/", "advance-analytics/"]
    for path in paths:
        response = client.get(f"{base}{path}")
        # The existence of an id that somebody already has is not hidden, but nothing else is told
        assert_nothing(response, secret, statuses=(200, 403, 404))
        if response.status_code == 200:
            assert not response.data
    assert_nothing(client.get(f"/api/workspaces/{workspace.slug}/work-items/ZEP-1/"), secret, statuses=(403, 404))
    joined = client.post(
        f"/api/users/me/workspaces/{workspace.slug}/projects/invitations/",
        {"project_ids": [str(secret.project.id)]},
        format="json",
    )
    assert joined.status_code == 403
    assert not ProjectMember.objects.filter(project=secret.project, member=outsider, is_active=True).exists()


def test_recent_visits(workspace, secret, outsider):
    """They keep the id of what somebody visited while in the project, and nothing about it"""
    visits = client_for(outsider).get(f"/api/workspaces/{workspace.slug}/recent-visits/")
    assert visits.status_code == 200 and SECRET not in visits.content.decode()
    assert {visit["entity_data"] for visit in visits.data} <= {None}


def test_numbers_of_analytics(workspace, secret, insider, outsider):
    base = f"/api/workspaces/{workspace.slug}"

    def numbers(user):
        client = client_for(user)
        overview = client.get(f"{base}/advance-analytics/").data
        chart = client.get(f"{base}/advance-analytics-charts/?type=projects").data
        return {
            **{name: overview[f"total_{name}"]["count"] for name in ("projects", "work_items", "cycles")},
            "users": client.get(f"{base}/advance-analytics/?project_ids={secret.project.id}").data["total_users"][
                "count"
            ],
            "items tab": client.get(f"{base}/advance-analytics/?tab=work-items").data["total_work_items"]["count"],
            "chart": {row["key"]: row["count"] for row in chart if row["key"] not in ("members", "intake")},
            "default": client.get(f"{base}/default-analytics/").data["total_issues"],
        }

    chart = ("work_items", "cycles", "modules", "pages", "views")
    # What there is to see, so that the zeros below mean something
    assert numbers(insider) == {
        "projects": 1,
        "work_items": 1,
        "cycles": 1,
        "users": 1,
        "items tab": 1,
        "chart": dict.fromkeys(chart, 1),
        "default": 1,
    }
    assert numbers(outsider) == {
        # Their own
        "projects": 1,
        "work_items": 0,
        "cycles": 0,
        "users": 0,
        "items tab": 0,
        "chart": dict.fromkeys(chart, 0),
        "default": 0,
    }


def test_profile_of_somebody_in_the_project(workspace, secret, insider, outsider):
    client = client_for(outsider)
    base = f"/api/workspaces/{workspace.slug}"
    stats = client.get(f"{base}/user-stats/{insider.id}/")
    assert_nothing(stats, secret)
    numbers = ["created_issues", "assigned_issues", "completed_issues", "pending_issues", "subscribed_issues"]
    assert [stats.data[name] for name in numbers] == [0] * 5
    assert not list(stats.data["state_distribution"]) and not list(stats.data["priority_distribution"])
    for path in ("user-profile", "user-issues", "user-activity"):
        assert_nothing(client.get(f"{base}/{path}/{insider.id}/"), secret)


def notify(user, secret):
    return Notification.objects.create(
        workspace=secret.project.workspace,
        project=secret.project,
        receiver=user,
        entity_identifier=secret.issue.id,
        entity_name="issue",
        title=f"{SECRET} title",
        sender="in_app:issue_activities:subscribed",
        data={"issue": {"id": str(secret.issue.id), "name": secret.issue.name, "identifier": "ZEP"}},
    )


def test_notifications_from_before_they_left(workspace, secret, insider, outsider):
    notifications = {user: notify(user, secret) for user in (insider, outsider)}
    url = f"/api/workspaces/{workspace.slug}/users/notifications/"
    assert len(client_for(insider).get(url).data) == 1
    client = client_for(outsider)
    assert_nothing(client.get(url), secret)
    assert client.get(f"{url}unread/").data["total_unread_notifications_count"] == 0
    assert client.post(f"{url}{notifications[outsider].id}/read/").status_code == 404
    assert client.patch(f"{url}{notifications[outsider].id}/", {}, format="json").status_code == 404
    assert client_for(insider).post(f"{url}{notifications[insider].id}/read/").status_code == 200


class TestNewProjectsArePrivate:
    def test_web_app(self, workspace, session_client):
        url = f"/api/workspaces/{workspace.slug}/projects/"
        for body, network in (({}, 0), ({"network": 2}, 2)):
            data = {"name": f"New {network}", "identifier": f"N{network}", **body}
            response = session_client.post(url, data, format="json")
            assert response.status_code == 201
            assert response.data["network"] == network
            assert Project.objects.get(pk=response.data["id"]).network == network

    def test_external_api(self, workspace, api_key_client):
        """It has no field for it, so what it creates is private whatever is asked for"""
        url = f"/api/v1/workspaces/{workspace.slug}/projects/"
        for name, body in (("A", {}), ("B", {"network": 2})):
            response = api_key_client.post(url, {"name": name, "identifier": name, **body}, format="json")
            assert response.status_code == 201
            assert response.data["network"] == 0

    def test_external_api_hides_it(self, workspace, secret, outsider):
        token = APIToken.objects.create(user=outsider, label="t", token=uuid4().hex)
        client = APIClient()
        client.credentials(HTTP_X_API_KEY=token.token)
        base = f"/api/v1/workspaces/{workspace.slug}"
        assert_nothing(client.get(f"{base}/projects/"), secret)
        assert_nothing(client.get(f"{base}/work-items/search/?search={SECRET}"), secret)
        for path in ("", "work-items/", "members/"):
            response = client.get(f"{base}/projects/{secret.project.id}/{path}")
            assert_nothing(response, secret, statuses=(403, 404))
