# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Shared primitives for explicit, typed Input/Output DTO dataclasses."""

from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from rest_framework.fields import DateTimeField


class _UnsetType:
    """Sentinel distinguishing an omitted PATCH field from an explicit ``None``."""

    def __repr__(self) -> str:
        return "UNSET"


UNSET = _UnsetType()
type Unset = _UnsetType

_DATETIME_FIELD = DateTimeField()


def _serialize_value(value: Any) -> Any:
    if isinstance(value, OutputSchema):
        return value.to_dict()
    if isinstance(value, list):
        return [_serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {k: _serialize_value(v) for k, v in value.items()}
    if isinstance(value, datetime):
        return _DATETIME_FIELD.to_representation(value)
    if isinstance(value, UUID):
        return str(value)
    return value


@dataclass(frozen=True, slots=True)
class InputSchema:
    """Base class for validated request payload dataclasses."""

    def provided_fields(self) -> dict[str, Any]:
        """Return only fields explicitly supplied by the caller (excluding ``UNSET``)."""
        return {
            field.name: getattr(self, field.name)
            for field in fields(self)
            if getattr(self, field.name) is not UNSET
        }


@dataclass(frozen=True, slots=True)
class OutputSchema:
    """Base class for typed response payload dataclasses."""

    def to_dict(self, *, only: set[str] | None = None) -> dict[str, Any]:
        """Convert to a JSON-ready dictionary, omitting ``UNSET`` fields."""
        result: dict[str, Any] = {}
        for field in fields(self):
            if only is not None and field.name not in only:
                continue
            value = getattr(self, field.name)
            if value is UNSET:
                continue
            if is_dataclass(value) and isinstance(value, OutputSchema):
                result[field.name] = value.to_dict()
            else:
                result[field.name] = _serialize_value(value)
        return result
