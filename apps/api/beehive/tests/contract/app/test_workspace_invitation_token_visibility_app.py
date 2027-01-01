# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Only workspace admins see and manage invitations on
``/api/workspaces/<slug>/invitations/``, and with them ``token`` and ``invite_link``.
"""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from beehive.db.models import WorkspaceMember, WorkspaceMemberInvite
from beehive.tests.factories import UserFactory

ADMIN_INVITE_TOKEN = "admin-invite-token-value"
MEMBER_INVITE_TOKEN = "member-invite-token-value"


def _list_url(slug):
    return f"/api/workspaces/{slug}/invitations/"


def _detail_url(slug, pk):
    return f"/api/workspaces/{slug}/invitations/{pk}/"


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def member_client(workspace):
    user = UserFactory(username="invitations-member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15, is_active=True)
    return _client(user)


@pytest.fixture
def admin_invite(workspace):
    return WorkspaceMemberInvite.objects.create(
        workspace=workspace, email="new-admin@plane.so", token=ADMIN_INVITE_TOKEN, role=20
    )


@pytest.fixture
def member_invite(workspace):
    return WorkspaceMemberInvite.objects.create(
        workspace=workspace, email="new-member@plane.so", token=MEMBER_INVITE_TOKEN, role=15
    )


def _assert_no_tokens(response):
    body = response.content.decode()
    assert ADMIN_INVITE_TOKEN not in body
    assert MEMBER_INVITE_TOKEN not in body


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.usefixtures("admin_invite", "member_invite", "mock_celery")
class TestWorkspaceInvitationTokenVisibility:
    def test_member_does_not_list_them(self, member_client, workspace):
        response = member_client.get(_list_url(workspace.slug))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        _assert_no_tokens(response)

    def test_member_does_not_retrieve_one(self, member_client, workspace, admin_invite):
        response = member_client.get(_detail_url(workspace.slug, admin_invite.id))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        _assert_no_tokens(response)

    @pytest.mark.parametrize("which", ["admin_invite", "member_invite"])
    def test_member_cannot_update_one(self, request, member_client, workspace, which):
        invite = request.getfixturevalue(which)
        role = invite.role

        response = member_client.patch(_detail_url(workspace.slug, invite.id), {"role": 5}, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN
        _assert_no_tokens(response)
        invite.refresh_from_db()
        assert invite.role == role

    def test_nobody_joins_without_the_token(self, workspace, admin_invite):
        account = UserFactory(email=admin_invite.email)

        response = _client(account).post(
            reverse("workspace-join", kwargs={"slug": workspace.slug, "pk": admin_invite.id}),
            {"accepted": True, "token": ""},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not WorkspaceMember.objects.filter(workspace=workspace, member=account).exists()
        assert WorkspaceMemberInvite.objects.filter(pk=admin_invite.pk).exists()

    @pytest.mark.parametrize("which", ["admin_invite", "member_invite"])
    def test_member_cannot_delete_one(self, request, member_client, workspace, which):
        invite = request.getfixturevalue(which)

        response = member_client.delete(_detail_url(workspace.slug, invite.id))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert WorkspaceMemberInvite.objects.filter(pk=invite.pk).exists()

    def test_admin_list_includes_tokens(self, session_client, workspace):
        response = session_client.get(_list_url(workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        tokens = {row["token"] for row in response.data}
        assert tokens == {ADMIN_INVITE_TOKEN, MEMBER_INVITE_TOKEN}
        for row in response.data:
            assert row["token"] in row["invite_link"]

    def test_admin_can_delete_admin_invitation(self, session_client, workspace, admin_invite):
        response = session_client.delete(_detail_url(workspace.slug, admin_invite.id))

        assert response.status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.parametrize("role", [5, 15, 20])
    def test_member_invites_nobody(self, member_client, workspace, role):
        response = member_client.post(
            _list_url(workspace.slug), {"emails": [{"email": "another@plane.so", "role": role}]}, format="json"
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not WorkspaceMemberInvite.objects.filter(workspace=workspace, email="another@plane.so").exists()

    def test_invitee_joins_with_emailed_token(self, workspace, admin_invite):
        invitee = UserFactory(email=admin_invite.email)

        response = _client(invitee).post(
            reverse("workspace-join", kwargs={"slug": workspace.slug, "pk": admin_invite.id}),
            {"accepted": True, "token": ADMIN_INVITE_TOKEN},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert WorkspaceMember.objects.get(workspace=workspace, member=invitee).role == 20
