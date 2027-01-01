# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for explicit notification endpoints."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from beehive.db.models import Notification, UserNotificationPreference
from beehive.tests.factories import ProjectFactory, ProjectMemberFactory


@pytest.fixture
def project(db, workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="NT")
    ProjectMemberFactory(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def notification(workspace, project, create_user):
    return Notification.objects.create(
        workspace=workspace,
        project=project,
        entity_name="issue",
        title="Work item updated",
        sender="issue_updated",
        receiver=create_user,
        triggered_by=create_user,
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestNotificationEndpoints:
    def test_list_and_unread_counts(self, session_client, workspace, notification):
        listed = session_client.get(f"/api/workspaces/{workspace.slug}/users/notifications/")
        assert listed.status_code == status.HTTP_200_OK
        assert [item["id"] for item in listed.json()] == [str(notification.id)]

        unread = session_client.get(f"/api/workspaces/{workspace.slug}/users/notifications/unread/")
        assert unread.status_code == status.HTTP_200_OK
        assert unread.json() == {
            "total_unread_notifications_count": 1,
            "mention_unread_notifications_count": 0,
        }

    def test_detail_patch_snooze_and_reject_get_delete(self, session_client, workspace, notification):
        url = f"/api/workspaces/{workspace.slug}/users/notifications/{notification.id}/"
        assert session_client.get(url).status_code == status.HTTP_405_METHOD_NOT_ALLOWED
        assert session_client.delete(url).status_code == status.HTTP_405_METHOD_NOT_ALLOWED

        snooze_until = (timezone.now() + timedelta(hours=2)).isoformat()
        patched = session_client.patch(url, {"snoozed_till": snooze_until}, format="json")
        assert patched.status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.snoozed_till is not None

        cleared = session_client.patch(url, {"snoozed_till": None}, format="json")
        assert cleared.status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.snoozed_till is None

    def test_read_unread_archive_unarchive_and_mark_all_read(self, session_client, workspace, notification):
        base = f"/api/workspaces/{workspace.slug}/users/notifications/{notification.id}"

        assert session_client.post(f"{base}/read/").status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.read_at is not None

        assert session_client.delete(f"{base}/read/").status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.read_at is None

        assert session_client.post(f"{base}/archive/").status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.archived_at is not None

        assert session_client.delete(f"{base}/archive/").status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.archived_at is None

        mark_all = session_client.post(
            f"/api/workspaces/{workspace.slug}/users/notifications/mark-all-read/",
            {"type": "all"},
            format="json",
        )
        assert mark_all.status_code == status.HTTP_200_OK
        notification.refresh_from_db()
        assert notification.read_at is not None

    def test_user_notification_preferences_get_and_patch(self, session_client, create_user):
        UserNotificationPreference.objects.get_or_create(user=create_user)
        url = "/api/users/me/notification-preferences/"

        fetched = session_client.get(url)
        assert fetched.status_code == status.HTTP_200_OK
        assert fetched.json()["comment"] is True

        updated = session_client.patch(url, {"comment": False, "mention": False}, format="json")
        assert updated.status_code == status.HTTP_200_OK
        assert updated.json()["comment"] is False
        assert updated.json()["mention"] is False
