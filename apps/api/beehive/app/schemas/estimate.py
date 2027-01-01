# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Typed Input/Output dataclasses for estimate and estimate-point endpoints."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from beehive.db.models import Estimate, EstimatePoint
from .base import UNSET, InputSchema, OutputSchema, Unset


@dataclass(frozen=True, slots=True)
class EstimatePointCreateInput(InputSchema):
    value: str
    key: int = 0
    description: str = ""


@dataclass(frozen=True, slots=True)
class EstimatePointUpdateInput(InputSchema):
    key: int | Unset = UNSET
    value: str | Unset = UNSET
    description: str | Unset = UNSET


@dataclass(frozen=True, slots=True)
class EstimatePointPatchItemInput(InputSchema):
    id: str | None
    key: int | Unset = UNSET
    value: str | Unset = UNSET


@dataclass(frozen=True, slots=True)
class EstimateCreateInput(InputSchema):
    name: str
    estimate_type: str
    last_used: bool
    points: list[EstimatePointCreateInput]


@dataclass(frozen=True, slots=True)
class EstimateUpdateInput(InputSchema):
    points: list[EstimatePointPatchItemInput]
    name: str | Unset = UNSET
    estimate_type: str | Unset = UNSET
    has_estimate_payload: bool = False


@dataclass(frozen=True, slots=True)
class EstimatePointOutput(OutputSchema):
    id: UUID
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    key: int
    description: str
    value: str
    created_by: UUID | None
    updated_by: UUID | None
    project: UUID
    workspace: UUID
    estimate: UUID

    @classmethod
    def from_model(cls, point: EstimatePoint) -> "EstimatePointOutput":
        return cls(
            id=point.id,
            created_at=point.created_at,
            updated_at=point.updated_at,
            deleted_at=point.deleted_at,
            key=point.key,
            description=point.description,
            value=point.value,
            created_by=point.created_by_id,
            updated_by=point.updated_by_id,
            project=point.project_id,
            workspace=point.workspace_id,
            estimate=point.estimate_id,
        )


@dataclass(frozen=True, slots=True)
class EstimateOutput(OutputSchema):
    id: UUID
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    name: str
    description: str
    type: str
    last_used: bool
    created_by: UUID | None
    updated_by: UUID | None
    project: UUID
    workspace: UUID
    points: list[EstimatePointOutput]

    @classmethod
    def from_model(cls, estimate: Estimate) -> "EstimateOutput":
        return cls(
            id=estimate.id,
            created_at=estimate.created_at,
            updated_at=estimate.updated_at,
            deleted_at=estimate.deleted_at,
            name=estimate.name,
            description=estimate.description,
            type=estimate.type,
            last_used=estimate.last_used,
            created_by=estimate.created_by_id,
            updated_by=estimate.updated_by_id,
            project=estimate.project_id,
            workspace=estimate.workspace_id,
            points=[EstimatePointOutput.from_model(point) for point in estimate.points.all()],
        )
