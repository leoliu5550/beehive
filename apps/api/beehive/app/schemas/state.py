# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Typed Input/Output dataclasses for project state endpoints."""

from dataclasses import dataclass
from uuid import UUID

from beehive.db.models import State, StateGroup
from .base import UNSET, InputSchema, OutputSchema, Unset


@dataclass(frozen=True, slots=True)
class StateCreateInput(InputSchema):
    name: str
    color: str
    group: str = StateGroup.BACKLOG.value
    description: str = ""
    sequence: float | Unset = UNSET


@dataclass(frozen=True, slots=True)
class StateUpdateInput(InputSchema):
    name: str | Unset = UNSET
    color: str | Unset = UNSET
    group: str | Unset = UNSET
    description: str | Unset = UNSET
    sequence: float | Unset = UNSET


@dataclass(frozen=True, slots=True)
class StateOutput(OutputSchema):
    id: UUID
    project_id: UUID
    workspace_id: UUID
    name: str
    color: str
    group: str
    default: bool
    description: str
    sequence: float
    order: float | Unset = UNSET

    @classmethod
    def from_model(cls, state: State, *, order: float | Unset = UNSET) -> "StateOutput":
        return cls(
            id=state.id,
            project_id=state.project_id,
            workspace_id=state.workspace_id,
            name=state.name,
            color=state.color,
            group=state.group,
            default=state.default,
            description=state.description,
            sequence=state.sequence,
            order=order,
        )
