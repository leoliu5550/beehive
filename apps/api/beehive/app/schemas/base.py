# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Shared primitives for explicit, typed Input/Output DTO dataclasses."""

from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from rest_framework.fields import DateTimeField

type JsonPrimitive = str | int | float | bool | None
type JsonValue = JsonPrimitive | list[JsonValue] | dict[str, JsonValue]
type JsonObject = dict[str, JsonValue]


class _UnsetType:
    """Sentinel distinguishing an omitted PATCH field from an explicit ``None``."""

    def __repr__(self) -> str:
        return "UNSET"


UNSET = _UnsetType()
type Unset = _UnsetType

_DATETIME_FIELD = DateTimeField()


def _serialize_value(value: object) -> JsonValue:
    if isinstance(value, OutputSchema):
        return value.to_dict()
    if isinstance(value, list):
        return [_serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _serialize_value(v) for k, v in value.items()}
    if isinstance(value, datetime):
        return _DATETIME_FIELD.to_representation(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    raise TypeError(f"Unsupported value type for OutputSchema serialization: {type(value).__name__}")


@dataclass(frozen=True, slots=True)
class InputSchema:
    """Base class for validated request payload dataclasses."""

    def provided_fields(self) -> dict[str, object]:
        """Return only fields explicitly supplied by the caller (excluding ``UNSET``)."""
        return {
            field.name: getattr(self, field.name)
            for field in fields(self)
            if getattr(self, field.name) is not UNSET
        }


@dataclass(frozen=True, slots=True)
class OutputSchema:
    """Base class for typed response payload dataclasses."""

    def to_dict(self, *, only: set[str] | None = None) -> JsonObject:
        """Convert to a JSON-ready dictionary, omitting ``UNSET`` fields."""
        result: JsonObject = {}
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
