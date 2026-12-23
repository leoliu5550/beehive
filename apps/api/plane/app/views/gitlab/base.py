# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import uuid
from urllib.parse import urlsplit

# Django imports
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.http import JsonResponse

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import (
    GitlabConnectionSerializer,
    GitlabConnectionWriteSerializer,
    GitlabProjectSyncSerializer,
    GitlabProjectSyncWriteSerializer,
)
from plane.bgtasks.gitlab_sync_task import sync_gitlab_mapping
from plane.db.models import (
    BotTypeEnum,
    GitlabConnection,
    GitlabProjectSync,
    Project,
    ProjectMember,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.license.utils.encryption import decrypt_data, encrypt_data
from plane.utils.gitlab.client import GitlabClient, GitlabError
from plane.utils.gitlab.sync import create_routing_labels
from ..base import BaseAPIView

DEFAULT_PORTS = {"http": 80, "https": 443}


def error_response(message):
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def first_error(errors):
    """The first message of a serializer's errors"""
    field, messages = next(iter(errors.items()))
    return str(messages[0]) if field in ("non_field_errors", "url") else f"{field}: {messages[0]}"


def json_or_null(data):
    # Response(None) would have an empty body, which is not JSON
    return JsonResponse(None, safe=False) if data is None else Response(data, status=status.HTTP_200_OK)


def server_of(url):
    """What tells one GitLab server from another. Moving from http to https is not a new server."""
    parts = urlsplit(url)
    port = parts.port if parts.port != DEFAULT_PORTS[parts.scheme] else None
    return parts.hostname, port, parts.path.rstrip("/")


def connected(slug):
    """The workspace's connection, or None. The row outlives a disconnect, without its token."""
    return GitlabConnection.objects.filter(workspace__slug=slug).exclude(token="").first()


def client_of(connection):
    return GitlabClient(connection.url, decrypt_data(connection.token))


def source_data(source):
    return {
        "id": source["id"],
        "name": source["name"],
        "full_path": source.get("path_with_namespace") or source["full_path"],
        "web_url": source["web_url"],
    }


class GitlabConnectionEndpoint(BaseAPIView):
    def _check(self, url, token):
        """Returns the GitLab user the token belongs to"""
        client = GitlabClient(url, token)
        user = client.me()
        scopes = client.token_scopes()
        if scopes is not None and "api" not in scopes:
            raise GitlabError('The token needs the "api" scope')
        return user

    def _bot(self, workspace):
        """Writes for GitLab users without a Plane account. Not a member, so it cannot be assigned or managed."""
        username = f"gitlab_bot_{workspace.id}"
        bot, _ = User.objects.get_or_create(
            username=username,
            defaults={
                "display_name": "GitLab",
                "first_name": "GitLab",
                "is_bot": True,
                "bot_type": BotTypeEnum.GITLAB_SYNC,
                "email": f"{username}@{urlsplit(settings.WEB_URL or '').hostname or 'plane.so'}",
                "password": make_password(uuid.uuid4().hex),
                "is_password_autoset": True,
            },
        )
        return bot

    def _save(self, connection, url, token, user):
        connection.url = url
        connection.token = encrypt_data(token)
        if not connection.token:
            raise GitlabError("The token could not be stored")
        connection.gitlab_user_id = user["id"]
        connection.gitlab_username = user["username"]
        connection.save()

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        connection = connected(slug)
        return json_or_null(GitlabConnectionSerializer(connection).data if connection else None)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        if connected(slug):
            return error_response("The workspace is already connected to GitLab")
        serializer = GitlabConnectionWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        url, token = serializer.validated_data["url"], serializer.validated_data["token"]
        workspace = Workspace.objects.get(slug=slug)
        try:
            user = self._check(url, token)
            with transaction.atomic():
                connection = GitlabConnection.objects.filter(workspace=workspace).first()
                if connection is None:
                    connection = GitlabConnection(workspace=workspace, actor=self._bot(workspace))
                elif server_of(connection.url) != server_of(url):
                    # Their links are to issues of the other server
                    for mapping in connection.project_syncs.all():
                        mapping.delete()
                self._save(connection, url, token, user)
        except GitlabError as e:
            return error_response(str(e))
        return Response(GitlabConnectionSerializer(connection).data, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        connection = connected(slug)
        if connection is None:
            return Response({"error": "The workspace is not connected to GitLab"}, status=status.HTTP_404_NOT_FOUND)
        serializer = GitlabConnectionWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        url = serializer.validated_data.get("url", connection.url)
        token = serializer.validated_data.get("token")
        if url != connection.url:
            if server_of(url) != server_of(connection.url) and connection.project_syncs.exists():
                return error_response("Projects are synced with this GitLab server, so it cannot be changed")
            # Or an admin could have the stored token, which nobody can read, sent to a server of their own
            if token is None:
                return error_response("Enter the token again to change the URL")
        token = token or decrypt_data(connection.token)
        try:
            self._save(connection, url, token, self._check(url, token))
        except GitlabError as e:
            return error_response(str(e))
        return Response(GitlabConnectionSerializer(connection).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug):
        connection = connected(slug)
        if connection:
            with transaction.atomic():
                connection.project_syncs.update(is_active=False)
                connection.token = ""
                connection.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GitlabSourceBaseEndpoint(BaseAPIView):
    """What a mapping can be made with, for those who can make one"""

    def answer(self, request, slug, sources):
        """sources gets a GitLab client and returns GitLab's projects or groups"""
        is_member = WorkspaceMember.objects.filter(workspace__slug=slug, member=request.user, is_active=True)
        administers_project = ProjectMember.objects.filter(
            workspace__slug=slug,
            member=request.user,
            role=ROLE.ADMIN.value,
            is_active=True,
            project__deleted_at__isnull=True,
        )
        if not is_member.filter(role=ROLE.ADMIN.value).exists() and not (
            is_member.exists() and administers_project.exists()
        ):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        connection = connected(slug)
        if connection is None:
            return error_response("The workspace is not connected to GitLab")
        try:
            found = sources(client_of(connection))
        except GitlabError as e:
            return error_response(str(e))
        return Response([source_data(source) for source in found], status=status.HTTP_200_OK)


class GitlabSourcesEndpoint(GitlabSourceBaseEndpoint):
    def get(self, request, slug):
        source_type = request.query_params.get("type")
        if source_type not in GitlabProjectSync.SourceType.values:
            return error_response("type must be project or group")
        search = request.query_params.get("search", "").strip()
        return self.answer(request, slug, lambda client: client.search_sources(source_type, search))


class GitlabGroupProjectsEndpoint(GitlabSourceBaseEndpoint):
    def get(self, request, slug, group_id):
        return self.answer(request, slug, lambda client: client.projects("group", group_id))


class GitlabProjectSyncEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        mapping = GitlabProjectSync.objects.filter(workspace__slug=slug, project_id=project_id).first()
        return json_or_null(GitlabProjectSyncSerializer(mapping).data if mapping else None)

    @allow_permission([ROLE.ADMIN])
    def put(self, request, slug, project_id):
        serializer = GitlabProjectSyncWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        values = serializer.validated_data
        project = Project.objects.get(pk=project_id, workspace__slug=slug)
        connection = connected(slug)
        if connection is None:
            return error_response("The workspace is not connected to GitLab")

        client = client_of(connection)
        source_type, source_id = values["source_type"], values["source_id"]
        try:
            source = client.source(source_type, source_id)
            gitlab_projects = [source] if source_type == "project" else client.projects(source_type, source_id)
        except GitlabError as e:
            return error_response(str(e))
        default_id = source_id if source_type == "project" else values["default_gitlab_project_id"]
        if default_id not in {gitlab_project["id"] for gitlab_project in gitlab_projects}:
            return error_response("The default GitLab project is not in the group")

        defaults = {
            "connection": connection,
            "source_type": source_type,
            "source_id": source_id,
            "source_path": source_data(source)["full_path"],
            "default_gitlab_project_id": default_id,
            "include_confidential": values["include_confidential"],
            "is_active": values["is_active"],
            "last_error": "",
        }
        with transaction.atomic():
            mapping = GitlabProjectSync.objects.select_for_update().filter(project=project).first()
            if mapping and any(
                getattr(mapping, field) != defaults[field]
                for field in ("source_type", "source_id", "include_confidential")
            ):
                # Other issues are in reach now, which may not have changed since the last sync
                defaults["cursor"] = None
            mapping, _ = GitlabProjectSync.objects.update_or_create(project=project, defaults=defaults)
            create_routing_labels(mapping, gitlab_projects)
        if mapping.is_active:
            sync_gitlab_mapping.delay(str(mapping.id))
        return Response(GitlabProjectSyncSerializer(mapping).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id):
        GitlabProjectSync.objects.filter(workspace__slug=slug, project_id=project_id).update(is_active=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class GitlabProjectSyncRunEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        mapping = GitlabProjectSync.objects.get(workspace__slug=slug, project_id=project_id)
        if not mapping.is_active:
            return error_response("The sync is turned off")
        sync_gitlab_mapping.delay(str(mapping.id))
        return Response(status=status.HTTP_202_ACCEPTED)
