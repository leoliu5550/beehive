# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from collections import defaultdict
from itertools import groupby

# Django imports
from django.db import transaction
from django.db.models import Case, Value, When
from django.db.utils import IntegrityError

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from .. import BaseAPIView
from beehive.app.permissions import ROLE, allow_permission
from beehive.app.serializers import StateSerializer, StateWriteSerializer
from beehive.db.models import Issue, State
from beehive.utils.cache import invalidate_cache


class StateDeletionError(Exception):
    """Raised when a project state violates a deletion rule."""


def project_states_queryset(*, slug, project_id, user):
    """Visible non-triage states of an active project the user belongs to."""
    return (
        State.objects.filter(
            workspace__slug=slug,
            project_id=project_id,
            project__project_projectmember__member=user,
            project__project_projectmember__is_active=True,
            project__archived_at__isnull=True,
            is_triage=False,
        )
        .select_related("project", "workspace")
        .distinct()
    )


def get_project_state(*, slug, project_id, pk, user):
    return project_states_queryset(slug=slug, project_id=project_id, user=user).get(pk=pk)


def list_project_states(*, slug, project_id, user, grouped=False):
    states = StateSerializer(project_states_queryset(slug=slug, project_id=project_id, user=user), many=True).data

    grouped_states = defaultdict(list)
    for state in states:
        grouped_states[state["group"]].append(state)

    for group_states in grouped_states.values():
        count = len(group_states)
        for index, state in enumerate(group_states, start=1):
            state["order"] = index / count

    if grouped:
        return {
            str(key): list(value)
            for key, value in groupby(
                sorted(states, key=lambda state: state["group"]),
                lambda state: state.get("group"),
            )
        }

    return states


def create_project_state(*, project_id, data):
    with transaction.atomic():
        return State.objects.create(project_id=project_id, **data)


def update_project_state(*, state, data):
    for field, value in data.items():
        setattr(state, field, value)
    with transaction.atomic():
        state.save()
    return state


def mark_state_as_default(*, state, project_id):
    # One UPDATE, so concurrent calls can't leave the project with zero or two defaults
    State.objects.filter(project_id=project_id).update(
        default=Case(When(pk=state.pk, then=Value(True)), default=Value(False))
    )


def delete_project_state(*, slug, project_id, pk):
    state = State.objects.get(is_triage=False, pk=pk, project_id=project_id, workspace__slug=slug)

    if state.default:
        raise StateDeletionError("Default state cannot be deleted")

    if Issue.objects.filter(state=pk).exists():
        raise StateDeletionError("The state is not empty, only empty states can be deleted")

    state.delete()


class ProjectStatesEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        grouped = request.GET.get("grouped", False) == "true"
        data = list_project_states(slug=slug, project_id=project_id, user=request.user, grouped=grouped)
        return Response(data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    @invalidate_cache(path="workspaces/:slug/states/", url_params=True, user=False)
    def post(self, request, slug, project_id):
        serializer = StateWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            state = create_project_state(project_id=project_id, data=serializer.validated_data)
        except IntegrityError as e:
            if "already exists" in str(e):
                return Response(
                    {"name": "The state name is already taken"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            raise

        return Response(StateSerializer(state).data, status=status.HTTP_200_OK)


class ProjectStateDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, pk):
        state = get_project_state(slug=slug, project_id=project_id, pk=pk, user=request.user)
        return Response(StateSerializer(state).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, pk):
        state = get_project_state(slug=slug, project_id=project_id, pk=pk, user=request.user)
        serializer = StateWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            state = update_project_state(state=state, data=serializer.validated_data)
        except IntegrityError as e:
            if "already exists" in str(e):
                return Response(
                    {"name": "The state name is already taken"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            raise

        return Response(StateSerializer(state).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    @invalidate_cache(path="workspaces/:slug/states/", url_params=True, user=False)
    def delete(self, request, slug, project_id, pk):
        try:
            delete_project_state(slug=slug, project_id=project_id, pk=pk)
        except StateDeletionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectStateMarkDefaultEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN])
    @invalidate_cache(path="workspaces/:slug/states/", url_params=True, user=False)
    def post(self, request, slug, project_id, pk):
        state = get_project_state(slug=slug, project_id=project_id, pk=pk, user=request.user)
        mark_state_as_default(state=state, project_id=project_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class IntakeStateEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        state = State.triage_objects.filter(workspace__slug=slug, project_id=project_id).first()
        if not state:
            return Response(
                {"error": "Triage state not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(StateSerializer(state).data, status=status.HTTP_200_OK)
