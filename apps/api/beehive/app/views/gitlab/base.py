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
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from beehive.app.permissions import (
    ROLE,
    allow_in_project,
    allow_permission,
    can_read_gitlab,
    can_run_gitlab,
    can_set_up_gitlab,
    is_platform_admin,
    issue_hidden_from_guest,
)
from beehive.app.serializers import (
    GitlabConnectionSerializer,
    GitlabConnectionWriteSerializer,
    GitlabProjectSyncDefaultWriteSerializer,
    GitlabProjectSyncSerializer,
    GitlabProjectSyncWriteSerializer,
    GitlabStateLabelsWriteSerializer,
    GitlabTimeWriteSerializer,
    GitlabWorkItemSerializer,
    GitlabWorkItemSyncWriteSerializer,
)
from beehive.bgtasks.gitlab_sync_task import active_mappings, queue_gitlab_push, sync_gitlab_mapping
from beehive.db.models import (
    BotTypeEnum,
    GitlabConnection,
    GitlabIssueSwitch,
    GitlabIssueSync,
    GitlabProjectSync,
    GitlabStateLabel,
    Issue,
    IssueActivity,
    Project,
    ProjectMember,
    User,
)
from beehive.license.utils.encryption import decrypt_data, encrypt_data
from beehive.utils.gitlab.client import GitlabClient, GitlabError
from beehive.utils.gitlab.common import server_of
from beehive.utils.gitlab.labels import ROUTING_PREFIX
from beehive.utils.gitlab.states import StateLabels
from beehive.utils.gitlab.sync import create_routing_labels
from beehive.utils.workspace_roles import record_change
from ..base import BaseAPIView


def error_response(message):
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def first_error(errors):
    """The first message of a serializer's errors"""
    field, messages = next(iter(errors.items()))
    return str(messages[0]) if field in ("non_field_errors", "url") else f"{field}: {messages[0]}"


def json_or_null(data):
    # Response(None) would have an empty body, which is not JSON
    return JsonResponse(None, safe=False) if data is None else Response(data, status=status.HTTP_200_OK)


def connected(slug, project_id):
    """The project's own connection, or None. The row outlives a disconnect, without its token."""
    return (
        GitlabConnection.objects.select_related("project")
        .filter(workspace__slug=slug, project_id=project_id)
        .exclude(token="")
        .first()
    )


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
        """Writes for GitLab users without a Beehive account. Not a member, so it cannot be assigned or managed."""
        username = f"gitlab_bot_{workspace.id}"
        bot, _ = User.objects.get_or_create(
            username=username,
            defaults={
                "display_name": "GitLab",
                "first_name": "GitLab",
                "is_bot": True,
                "bot_type": BotTypeEnum.GITLAB_SYNC,
                "email": f"{username}@{urlsplit(settings.WEB_URL or '').hostname or 'beehive.invalid'}",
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

    @staticmethod
    def _record(project, actor, kind, **data):
        record_change(
            project.workspace_id, actor, kind, {"project": {"id": str(project.id), "name": project.name}, **data}
        )

    @allow_in_project(can_read_gitlab)
    def get(self, request, slug, project_id):
        connection = connected(slug, project_id)
        return json_or_null(GitlabConnectionSerializer(connection).data if connection else None)

    @allow_in_project(can_set_up_gitlab)
    def post(self, request, slug, project_id):
        if connected(slug, project_id):
            return error_response("The project is already connected to GitLab")
        serializer = GitlabConnectionWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        url, token = serializer.validated_data["url"], serializer.validated_data["token"]
        project = Project.objects.select_related("workspace").get(pk=project_id, workspace__slug=slug)
        try:
            user = self._check(url, token)
            with transaction.atomic():
                connection = GitlabConnection.objects.filter(project=project).first()
                if connection is None:
                    connection = GitlabConnection(project=project, actor=self._bot(project.workspace))
                elif server_of(connection.url) != server_of(url):
                    # Their links are to issues of the other server
                    for mapping in connection.project_syncs.all():
                        mapping.delete()
                self._save(connection, url, token, user)
                self._record(project, request.user, "gitlab_connected", url=url)
        except GitlabError as e:
            return error_response(str(e))
        return Response(GitlabConnectionSerializer(connection).data, status=status.HTTP_201_CREATED)

    @allow_in_project(can_set_up_gitlab)
    def patch(self, request, slug, project_id):
        connection = connected(slug, project_id)
        if connection is None:
            return Response({"error": "The project is not connected to GitLab"}, status=status.HTTP_404_NOT_FOUND)
        serializer = GitlabConnectionWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        url = serializer.validated_data.get("url", connection.url)
        token = serializer.validated_data.get("token")
        if url != connection.url:
            if server_of(url) != server_of(connection.url) and connection.project_syncs.exists():
                return error_response("The project is synced with this GitLab server, so it cannot be changed")
            # Or somebody could have the stored token, which nobody can read, sent to a server of their own
            if token is None:
                return error_response("Enter the token again to change the URL")
        old_url, old_token = connection.url, decrypt_data(connection.token)
        token = token or old_token
        try:
            user = self._check(url, token)
            with transaction.atomic():
                self._save(connection, url, token, user)
                if (url, token) != (old_url, old_token):
                    self._record(
                        connection.project,
                        request.user,
                        "gitlab_changed",
                        url=url,
                        old_url=old_url,
                        token_changed=token != old_token,
                    )
        except GitlabError as e:
            return error_response(str(e))
        return Response(GitlabConnectionSerializer(connection).data, status=status.HTTP_200_OK)

    @allow_in_project(can_set_up_gitlab)
    def delete(self, request, slug, project_id):
        connection = connected(slug, project_id)
        if connection:
            with transaction.atomic():
                connection.project_syncs.update(is_active=False)
                connection.token = ""
                connection.save()
                self._record(connection.project, request.user, "gitlab_disconnected", url=connection.url)
        return Response(status=status.HTTP_204_NO_CONTENT)


class GitlabSourceBaseEndpoint(BaseAPIView):
    """What a mapping can be made with: what the project's own token sees"""

    def answer(self, slug, project_id, sources):
        """sources gets a GitLab client and returns GitLab's projects or groups"""
        connection = connected(slug, project_id)
        if connection is None:
            return error_response("The project is not connected to GitLab")
        try:
            found = sources(client_of(connection))
        except GitlabError as e:
            return error_response(str(e))
        return Response([source_data(source) for source in found], status=status.HTTP_200_OK)


class GitlabSourcesEndpoint(GitlabSourceBaseEndpoint):
    @allow_in_project(can_set_up_gitlab)
    def get(self, request, slug, project_id):
        source_type = request.query_params.get("type")
        if source_type not in GitlabProjectSync.SourceType.values:
            return error_response("type must be project or group")
        search = request.query_params.get("search", "").strip()
        return self.answer(slug, project_id, lambda client: client.search_sources(source_type, search))


class GitlabGroupProjectsEndpoint(GitlabSourceBaseEndpoint):
    @allow_in_project(can_set_up_gitlab)
    def get(self, request, slug, project_id, group_id):
        return self.answer(slug, project_id, lambda client: client.projects("group", group_id))


def mapping_settings(mapping):
    """What the log says about a mapping"""
    if mapping is None:
        return None
    return {
        "source_type": mapping.source_type,
        "source_path": mapping.source_path,
        "default_gitlab_project_id": mapping.default_gitlab_project_id,
        "include_confidential": mapping.include_confidential,
        "sync_new_items_by_default": mapping.sync_new_items_by_default,
        "is_active": mapping.is_active,
    }


def record_mapping(actor, project, before, after, states=()):
    """Log what changed in the settings of a project, if anything did. states are {name, from, to}."""
    if before == after and not states:
        return
    record_change(
        project.workspace_id,
        actor,
        "gitlab_mapping_changed",
        {
            "project": {"id": str(project.id), "name": project.name},
            "from": before,
            "to": after,
            "states": list(states),
        },
    )


class GitlabProjectSyncEndpoint(BaseAPIView):
    @staticmethod
    def _locked(slug, project_id):
        return (
            GitlabProjectSync.objects.select_for_update(of=("self",))
            .select_related("project")
            .filter(workspace__slug=slug, project_id=project_id)
            .first()
        )

    @allow_in_project(can_read_gitlab)
    def get(self, request, slug, project_id):
        mapping = GitlabProjectSync.objects.filter(workspace__slug=slug, project_id=project_id).first()
        return json_or_null(GitlabProjectSyncSerializer(mapping).data if mapping else None)

    @allow_in_project(can_set_up_gitlab)
    def put(self, request, slug, project_id):
        serializer = GitlabProjectSyncWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        values = serializer.validated_data
        project = Project.objects.get(pk=project_id, workspace__slug=slug)
        connection = connected(slug, project_id)
        if connection is None:
            return error_response("The project is not connected to GitLab")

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
            "gitlab_project_ids": [gitlab_project["id"] for gitlab_project in gitlab_projects],
            "last_error": "",
        }
        if values.get("sync_new_items_by_default") is not None:
            defaults["sync_new_items_by_default"] = values["sync_new_items_by_default"]
        with transaction.atomic():
            mapping = GitlabProjectSync.objects.select_for_update().filter(project=project).first()
            before = mapping_settings(mapping)
            if mapping and any(
                getattr(mapping, field) != defaults[field]
                for field in ("source_type", "source_id", "include_confidential")
            ):
                # Other issues are in reach now, which may not have changed since the last sync
                defaults["cursor"] = None
            mapping, _ = GitlabProjectSync.objects.update_or_create(project=project, defaults=defaults)
            create_routing_labels(mapping, gitlab_projects)
            record_mapping(request.user, project, before, mapping_settings(mapping))
        if mapping.is_active:
            sync_gitlab_mapping.delay(str(mapping.id))
        return Response(GitlabProjectSyncSerializer(mapping).data, status=status.HTTP_200_OK)

    @allow_in_project(can_set_up_gitlab)
    def patch(self, request, slug, project_id):
        """Only the default for new work items, which GitLab need not be asked about"""
        serializer = GitlabProjectSyncDefaultWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        with transaction.atomic():
            mapping = self._locked(slug, project_id)
            if mapping is None:
                return error_response("The project is not synced with GitLab")
            before = mapping_settings(mapping)
            mapping.sync_new_items_by_default = serializer.validated_data["sync_new_items_by_default"]
            # Not all of it: a sync may be running
            mapping.save(update_fields=["sync_new_items_by_default", "updated_by", "updated_at"])
            record_mapping(request.user, mapping.project, before, mapping_settings(mapping))
        return Response(GitlabProjectSyncSerializer(mapping).data, status=status.HTTP_200_OK)

    @allow_in_project(can_set_up_gitlab)
    def delete(self, request, slug, project_id):
        with transaction.atomic():
            mapping = self._locked(slug, project_id)
            if mapping and mapping.is_active:
                before = mapping_settings(mapping)
                mapping.is_active = False
                mapping.save(update_fields=["is_active", "updated_by", "updated_at"])
                record_mapping(request.user, mapping.project, before, mapping_settings(mapping))
        return Response(status=status.HTTP_204_NO_CONTENT)


class GitlabProjectSyncRunEndpoint(BaseAPIView):
    @allow_in_project(can_run_gitlab)
    def post(self, request, slug, project_id):
        mapping = GitlabProjectSync.objects.get(workspace__slug=slug, project_id=project_id)
        if not mapping.is_active:
            return error_response("The sync is turned off")
        sync_gitlab_mapping.delay(str(mapping.id))
        return Response(status=status.HTTP_202_ACCEPTED)


class GitlabProjectLabelsEndpoint(BaseAPIView):
    """Labels in GitLab that a state can be shown by"""

    @allow_in_project(can_read_gitlab)
    def get(self, request, slug, project_id):
        mapping = GitlabProjectSync.objects.get(workspace__slug=slug, project_id=project_id)
        connection = connected(slug, project_id)
        if connection is None:
            return error_response("The project is not connected to GitLab")
        search = request.query_params.get("search", "").strip()
        try:
            found = client_of(connection).search_labels(mapping.source_type, mapping.source_id, search)
        except GitlabError as e:
            return error_response(str(e))
        labels = {}
        for label in found:
            if label["name"].startswith(ROUTING_PREFIX):
                continue
            # Projects can have one of the same name each. It counts as inherited when all of them are.
            known = labels.setdefault(
                label["name"], {"name": label["name"], "color": label["color"], "is_inherited": label["is_inherited"]}
            )
            known["is_inherited"] = known["is_inherited"] and label["is_inherited"]
        return Response(list(labels.values()), status=status.HTTP_200_OK)


class GitlabProjectStatesEndpoint(BaseAPIView):
    """The GitLab label that stands for each state"""

    @staticmethod
    def _answer(mapping):
        labels = StateLabels(mapping)
        return Response(
            [
                {
                    "state_id": str(state.id),
                    # For platform admins, who can not read the states of a project they are not in
                    "name": state.name,
                    "color": state.color,
                    "group": state.group,
                    "label": labels.labels.get(state.id),
                    "is_default": state.id not in labels.chosen,
                }
                for state in labels.states
            ],
            status=status.HTTP_200_OK,
        )

    @allow_in_project(can_read_gitlab)
    def get(self, request, slug, project_id):
        return self._answer(GitlabProjectSync.objects.get(workspace__slug=slug, project_id=project_id))

    @allow_in_project(can_set_up_gitlab)
    def patch(self, request, slug, project_id):
        mapping = GitlabProjectSync.objects.get(workspace__slug=slug, project_id=project_id)
        serializer = GitlabStateLabelsWriteSerializer(data=request.data)
        if not serializer.is_valid():
            messages = serializer.errors.get("states")
            is_text = isinstance(messages, list) and messages and isinstance(messages[0], str)
            return error_response(str(messages[0]) if is_text else "Give the id of each state and a label, or null")
        choices = {choice["state_id"]: choice["label"] for choice in serializer.validated_data["states"]}
        for label in choices.values():
            if label and label.startswith(ROUTING_PREFIX):
                return error_response(f"{label} says where new work items go, so it cannot stand for a state")

        current = StateLabels(mapping)
        states = {state.id: state for state in current.states}
        if not choices.keys() <= states.keys():
            return error_response("The project has no such state")
        wanted = StateLabels(mapping, choices)
        if wanted.shared:
            return error_response(f"Two states cannot share the label {wanted.shared}")
        # A default one is created when it is needed
        unknown = {
            label
            for state_id, label in choices.items()
            if state_id in wanted.chosen and label != current.labels.get(state_id)
        }
        connection = connected(slug, project_id)
        if unknown and connection is None:
            return error_response("The project is not connected to GitLab")
        try:
            for label in sorted(unknown):
                if client_of(connection).find_label(mapping.source_type, mapping.source_id, label) is None:
                    return error_response(f"GitLab has no label {label}")
        except GitlabError as e:
            return error_response(str(e))

        with transaction.atomic():
            # Somebody else may have chosen meanwhile
            GitlabProjectSync.objects.select_for_update().get(pk=mapping.pk)
            wanted = StateLabels(mapping, choices)
            if wanted.shared:
                return error_response(f"Two states cannot share the label {wanted.shared}")
            before = StateLabels(mapping).labels
            for state_id, label in choices.items():
                row = current.rows.get(state_id)
                if state_id in wanted.chosen:
                    values = {"label": label, "is_chosen": True}
                elif row is None or not row.is_chosen:
                    # It is the default already
                    continue
                else:
                    values = {"label": "", "is_chosen": False}
                GitlabStateLabel.objects.update_or_create(
                    project_sync=mapping,
                    state_id=state_id,
                    defaults={**values, "state_name": states[state_id].name},
                    create_defaults={**values, "state_name": states[state_id].name, "project_id": mapping.project_id},
                )
            after = StateLabels(mapping).labels
            changed = [
                {"name": state.name, "from": before.get(state.id), "to": after.get(state.id)}
                for state in current.states
                if before.get(state.id) != after.get(state.id)
            ]
            settings_now = mapping_settings(mapping)
            record_mapping(request.user, mapping.project, settings_now, settings_now, changed)
        if mapping.is_active and connection:
            sync_gitlab_mapping.delay(str(mapping.id))
        return self._answer(mapping)


def visible_link(mapping, issue_id):
    """The work item's link in a mapping, if there is one that is in use and may be shown"""
    if mapping is None:
        return None
    link = GitlabIssueSync.objects.filter(
        issue_id=issue_id,
        project_sync=mapping,
        is_deleted_in_gitlab=False,
        # Nothing is known of it before
        synced_at__isnull=False,
    ).first()
    if link is None or link.gitlab_project_id not in mapping.gitlab_project_ids:
        return None
    if link.is_confidential and not mapping.include_confidential:
        return None
    return link


def mapping_in_use(project_id):
    """The project's mapping, unless it is paused or disconnected"""
    mappings = active_mappings().filter(project_id=project_id).exclude(connection__token="")
    return mappings.select_related("connection").first()


class GitlabWorkItemEndpoint(BaseAPIView):
    """The GitLab issue of a work item, and the time tracked there"""

    def _link(self, slug, project_id, issue_id):
        """The work item's link, if there is one that is in use"""
        # Not found if there is no such work item
        Issue.objects.get(pk=issue_id, workspace__slug=slug, project_id=project_id)
        if GitlabIssueSwitch.objects.filter(issue_id=issue_id, is_enabled=False).exists():
            # Neither read nor written
            return None
        return visible_link(mapping_in_use(project_id), issue_id)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        link = self._link(slug, project_id, issue_id)
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response({"error": "You are not allowed to view this issue"}, status=status.HTTP_403_FORBIDDEN)
        return json_or_null(GitlabWorkItemSerializer(link).data if link else None)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, issue_id):
        link = self._link(slug, project_id, issue_id)
        serializer = GitlabTimeWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        if link is None:
            return error_response("The work item is not linked to a GitLab issue")
        time_estimate = serializer.validated_data.get("time_estimate")
        add_time_spent = serializer.validated_data.get("add_time_spent")
        client = client_of(link.project_sync.connection)
        issue = (link.gitlab_project_id, link.gitlab_iid)
        try:
            gitlab_issue = client.issue(*issue)
        except GitlabError as e:
            return error_response(str(e))
        if gitlab_issue.get("confidential") and not link.project_sync.include_confidential:
            return error_response("The work item is not linked to a GitLab issue")
        if add_time_spent and gitlab_issue["time_stats"]["total_time_spent"] + add_time_spent < 0:
            self._store(link, gitlab_issue["time_stats"])
            return error_response("The time spent cannot go below 0")

        stats, error, is_logged = None, None, False
        try:
            # First, as it is the one GitLab may still refuse: someone else can have changed the total
            if add_time_spent:
                stats = client.add_time_spent(*issue, add_time_spent)
                is_logged = True
            if time_estimate is not None:
                stats = client.set_time_estimate(*issue, time_estimate)
        except GitlabError as e:
            # Or they would log it once more
            error = f"The time spent was saved, but not the estimate. {e}" if is_logged else str(e)
            try:
                # It may have worked and only the answer was lost
                stats = client.issue(*issue)["time_stats"]
            except GitlabError:
                pass
        if stats:
            self._store(link, stats)
        if error:
            return error_response(error)
        return Response(GitlabWorkItemSerializer(link).data, status=status.HTTP_200_OK)

    @staticmethod
    def _store(link, stats):
        """Keep what GitLab holds. A sync that is running does not overwrite it; see GitlabSyncer._store_time."""
        link.time_estimate, link.time_spent = stats["time_estimate"] or 0, stats["total_time_spent"] or 0
        GitlabIssueSync.objects.filter(pk=link.pk).update(
            time_estimate=link.time_estimate, time_spent=link.time_spent, time_written_at=timezone.now()
        )


class GitlabWorkItemSyncEndpoint(BaseAPIView):
    """Whether a work item is synced with GitLab"""

    @staticmethod
    def _state(issue, mapping):
        """(whether it is synced, its link or None). One whose GitLab issue is gone is not synced any more."""
        link = GitlabIssueSync.objects.filter(issue=issue, project_sync=mapping).first()
        is_deleted = link is not None and link.is_deleted_in_gitlab
        return not is_deleted and GitlabIssueSwitch.is_on(issue, mapping, link), link

    def _answer(self, request, slug, issue, mapping):
        enabled, link = self._state(issue, mapping)
        shown = visible_link(mapping, issue.id)
        role = (
            ProjectMember.objects.filter(project_id=issue.project_id, member=request.user, is_active=True)
            .values_list("role", flat=True)
            .first()
        )
        # As allow_permission has it for put
        may_write = role is not None and (role >= ROLE.MEMBER.value or is_platform_admin(request.user, slug))
        return Response(
            {
                "enabled": enabled,
                "is_linked": link is not None,
                "url": shown.url if shown else None,
                "can_change": may_write and not (link and link.is_deleted_in_gitlab),
            },
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        # Not found if there is no such work item
        issue = Issue.objects.get(pk=issue_id, workspace__slug=slug, project_id=project_id)
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response({"error": "You are not allowed to view this issue"}, status=status.HTTP_403_FORBIDDEN)
        mapping = mapping_in_use(project_id)
        return self._answer(request, slug, issue, mapping) if mapping else json_or_null(None)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def put(self, request, slug, project_id, issue_id):
        serializer = GitlabWorkItemSyncWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_error(serializer.errors))
        enabled = serializer.validated_data["enabled"]
        with transaction.atomic():
            # One change at a time, or two of them could be recorded as one
            issue = Issue.objects.select_for_update(of=("self",)).get(
                pk=issue_id, workspace__slug=slug, project_id=project_id
            )
            mapping = mapping_in_use(project_id)
            if mapping is None:
                return error_response("The project is not synced with GitLab")
            was_enabled, link = self._state(issue, mapping)
            if link and link.is_deleted_in_gitlab:
                return error_response("The GitLab issue of this work item was deleted")
            if enabled != was_enabled:
                now = timezone.now()
                GitlabIssueSwitch.objects.update_or_create(
                    issue=issue,
                    defaults={"is_enabled": enabled, "changed_at": now},
                    create_defaults={"is_enabled": enabled, "changed_at": now, "project_id": project_id},
                )
                self._record(request, issue, enabled, now)
                if enabled:
                    transaction.on_commit(lambda: queue_gitlab_push(project_id, issue_id, request.user.id))
        return self._answer(request, slug, issue, mapping)

    @staticmethod
    def _record(request, issue, enabled, now):
        # Not by the task issue_activity, which marks the work item as edited: that would tell other clients of a
        # change that is none, and have Beehive win over what was edited in GitLab while the sync was off
        IssueActivity.objects.create(
            issue=issue,
            project_id=issue.project_id,
            actor=request.user,
            verb="updated",
            field="gitlab_sync",
            old_value="off" if enabled else "on",
            new_value="on" if enabled else "off",
            comment=f"turned GitLab sync {'on' if enabled else 'off'}",
            epoch=int(now.timestamp()),
        )
