# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from collections import defaultdict
from itertools import groupby
from uuid import UUID

# Django imports
from django.db import transaction
from django.db.models import Case, QuerySet, Value, When
from django.db.utils import IntegrityError

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from .. import BaseAPIView
from beehive.app.permissions import ROLE, allow_permission
from beehive.app.schemas import StateCreateInput, StateOutput, StateUpdateInput
from beehive.app.serializers import StateWriteSerializer
from beehive.db.models import Issue, State, User
from beehive.utils.cache import invalidate_cache


class StateDeletionError(Exception):
    """Raised when a project state violates a deletion rule."""


def project_states_queryset(*, slug: str, project_id: UUID, user: User) -> QuerySet[State]:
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


def get_project_state(*, slug: str, project_id: UUID, pk: UUID, user: User) -> State:
    return project_states_queryset(slug=slug, project_id=project_id, user=user).get(pk=pk)


def list_project_states(
    *, slug: str, project_id: UUID, user: User, grouped: bool = False
) -> list[StateOutput] | dict[str, list[StateOutput]]:
    raw_states = list(project_states_queryset(slug=slug, project_id=project_id, user=user))

    by_group: dict[str, list[State]] = defaultdict(list)
    for state in raw_states:
        by_group[state.group].append(state)

    order_by_id: dict[UUID, float] = {}
    for group_states in by_group.values():
        count = len(group_states)
        for index, state in enumerate(group_states, start=1):
            order_by_id[state.id] = index / count

    outputs = [StateOutput.from_model(state, order=order_by_id[state.id]) for state in raw_states]

    if grouped:
        return {
            str(key): list(value)
            for key, value in groupby(
                sorted(outputs, key=lambda state: state.group),
                lambda state: state.group,
            )
        }

    return outputs


def create_project_state(*, project_id: UUID, payload: StateCreateInput) -> StateOutput:
    with transaction.atomic():
        state = State.objects.create(project_id=project_id, **payload.provided_fields())
    return StateOutput.from_model(state)


def update_project_state(*, state: State, payload: StateUpdateInput) -> StateOutput:
    for field, value in payload.provided_fields().items():
        setattr(state, field, value)
    with transaction.atomic():
        state.save()
    return StateOutput.from_model(state)


def mark_state_as_default(*, state: State, project_id: UUID) -> None:
    # One UPDATE, so concurrent calls can't leave the project with zero or two defaults
    State.objects.filter(project_id=project_id).update(
        default=Case(When(pk=state.pk, then=Value(True)), default=Value(False))
    )


def delete_project_state(*, slug: str, project_id: UUID, pk: UUID) -> None:
    state = State.objects.get(is_triage=False, pk=pk, project_id=project_id, workspace__slug=slug)

    if state.default:
        raise StateDeletionError("Default state cannot be deleted")

    if Issue.objects.filter(state=pk).exists():
        raise StateDeletionError("The state is not empty, only empty states can be deleted")

    state.delete()


def get_intake_state(*, slug: str, project_id: UUID) -> StateOutput | None:
    state = State.triage_objects.filter(workspace__slug=slug, project_id=project_id).first()
    return StateOutput.from_model(state) if state is not None else None


class ProjectStatesEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        grouped = request.GET.get("grouped", False) == "true"
        result = list_project_states(slug=slug, project_id=project_id, user=request.user, grouped=grouped)
        if isinstance(result, dict):
            body = {group: [item.to_dict() for item in items] for group, items in result.items()}
        else:
            body = [item.to_dict() for item in result]
        return Response(body, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    @invalidate_cache(path="workspaces/:slug/states/", url_params=True, user=False)
    def post(self, request, slug, project_id):
        serializer = StateWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            output = create_project_state(project_id=project_id, payload=serializer.to_create_input())
        except IntegrityError as e:
            if "already exists" in str(e):
                return Response(
                    {"name": "The state name is already taken"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            raise

        return Response(output.to_dict(), status=status.HTTP_200_OK)


class ProjectStateDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, pk):
        state = get_project_state(slug=slug, project_id=project_id, pk=pk, user=request.user)
        return Response(StateOutput.from_model(state).to_dict(), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, pk):
        state = get_project_state(slug=slug, project_id=project_id, pk=pk, user=request.user)
        serializer = StateWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            output = update_project_state(state=state, payload=serializer.to_update_input())
        except IntegrityError as e:
            if "already exists" in str(e):
                return Response(
                    {"name": "The state name is already taken"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            raise

        return Response(output.to_dict(), status=status.HTTP_200_OK)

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
        output = get_intake_state(slug=slug, project_id=project_id)
        if output is None:
            return Response(
                {"error": "Triage state not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(output.to_dict(), status=status.HTTP_200_OK)
