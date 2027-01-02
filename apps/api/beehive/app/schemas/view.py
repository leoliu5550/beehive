# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Typed Input/Output dataclasses for workspace/project view endpoints."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, TypedDict
from uuid import UUID

from beehive.db.models import Issue, IssueView
from .base import UNSET, InputSchema, OutputSchema, Unset


class IssueViewFilters(TypedDict, total=False):
    priority: list[str] | None
    state: list[str] | None
    state_group: list[str] | None
    assignees: list[str] | None
    mentions: list[str] | None
    created_by: list[str] | None
    labels: list[str] | None
    cycle: list[str] | None
    module: list[str] | None
    project: list[str] | None
    team_project: list[str] | None
    start_date: list[str] | None
    target_date: list[str] | None
    subscriber: list[str] | None
    issue_type: list[str] | None


class CalendarDisplayFilter(TypedDict, total=False):
    show_weekends: bool
    layout: Literal["month", "week"]
    display_mode: Literal["due_date", "start_date", "date_range"]


class IssueViewDisplayFilters(TypedDict, total=False):
    calendar: CalendarDisplayFilter
    group_by: str | None
    sub_group_by: str | None
    order_by: str | None
    type: str | None
    sub_issue: bool
    show_empty_groups: bool
    layout: str
    calendar_date_range: str


class IssueViewDisplayProperties(TypedDict, total=False):
    assignee: bool
    attachment_count: bool
    created_on: bool
    due_date: bool
    estimate: bool
    estimated_hours: bool
    key: bool
    labels: bool
    link: bool
    priority: bool
    start_date: bool
    state: bool
    sub_issue_count: bool
    updated_on: bool
    modules: bool
    cycle: bool
    issue_type: bool


class LogoEmojiProps(TypedDict, total=False):
    value: str
    url: str


class LogoIconProps(TypedDict, total=False):
    name: str
    color: str
    background_color: str


class LogoProps(TypedDict, total=False):
    in_use: Literal["emoji", "icon"]
    emoji: LogoEmojiProps
    icon: LogoIconProps


type RichFilterScalar = str | bool | int | float | None
type RichFilterCondition = dict[str, RichFilterScalar | list[RichFilterScalar]]
type RichFilterExpression = RichFilterCondition | dict[Literal["and", "or"], list[RichFilterExpression]]
type CompiledIssueQuery = dict[str, str | int | float | bool | list[str] | None]
type HourSharesMap = dict[str, int | float]


@dataclass(frozen=True, slots=True)
class IssueViewCreateInput(InputSchema):
    name: str
    description: str = ""
    filters: IssueViewFilters | Unset = UNSET
    display_filters: IssueViewDisplayFilters | Unset = UNSET
    display_properties: IssueViewDisplayProperties | Unset = UNSET
    rich_filters: RichFilterExpression | Unset = UNSET
    sort_order: float | Unset = UNSET
    logo_props: LogoProps | Unset = UNSET
    archived_at: datetime | None | Unset = UNSET


@dataclass(frozen=True, slots=True)
class IssueViewUpdateInput(InputSchema):
    name: str | Unset = UNSET
    description: str | Unset = UNSET
    filters: IssueViewFilters | Unset = UNSET
    display_filters: IssueViewDisplayFilters | Unset = UNSET
    display_properties: IssueViewDisplayProperties | Unset = UNSET
    rich_filters: RichFilterExpression | Unset = UNSET
    sort_order: float | Unset = UNSET
    logo_props: LogoProps | Unset = UNSET
    archived_at: datetime | None | Unset = UNSET


@dataclass(frozen=True, slots=True)
class IssueViewOutput(OutputSchema):
    id: UUID
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    name: str
    description: str
    query: CompiledIssueQuery
    filters: IssueViewFilters
    display_filters: IssueViewDisplayFilters
    display_properties: IssueViewDisplayProperties
    rich_filters: RichFilterExpression
    access: int
    sort_order: float
    logo_props: LogoProps
    is_locked: bool
    archived_at: datetime | None
    created_by: UUID | None
    updated_by: UUID | None
    workspace: UUID
    project: UUID | None
    owned_by: UUID
    is_favorite: bool | Unset = UNSET

    @classmethod
    def from_model(cls, view: IssueView) -> "IssueViewOutput":
        return cls(
            id=view.id,
            created_at=view.created_at,
            updated_at=view.updated_at,
            deleted_at=view.deleted_at,
            name=view.name,
            description=view.description,
            query=view.query,
            filters=view.filters,
            display_filters=view.display_filters,
            display_properties=view.display_properties,
            rich_filters=view.rich_filters,
            access=view.access,
            sort_order=view.sort_order,
            logo_props=view.logo_props,
            is_locked=view.is_locked,
            archived_at=view.archived_at,
            created_by=view.created_by_id,
            updated_by=view.updated_by_id,
            workspace=view.workspace_id,
            project=view.project_id,
            owned_by=view.owned_by_id,
            is_favorite=getattr(view, "is_favorite", UNSET),
        )


@dataclass(frozen=True, slots=True)
class ViewIssueListItemOutput(OutputSchema):
    id: UUID
    name: str
    state_id: UUID | None
    sort_order: float
    completed_at: datetime | None
    estimate_point: UUID | None
    priority: str | None
    start_date: date | None
    target_date: date | None
    estimated_hours: Decimal | None
    is_overtime: bool
    wanted_role: str | None
    hour_shares: HourSharesMap
    sequence_id: int
    project_id: UUID | None
    parent_id: UUID | None
    cycle_id: UUID | None
    sub_issues_count: int | None
    created_at: datetime
    updated_at: datetime
    created_by: UUID | None
    updated_by: UUID | None
    attachment_count: int | None
    link_count: int | None
    is_draft: bool
    archived_at: date | None
    state__group: str | None
    assignee_ids: list[UUID]
    label_ids: list[UUID]
    module_ids: list[UUID]

    @classmethod
    def from_model(cls, issue: Issue) -> "ViewIssueListItemOutput":
        return cls(
            id=issue.id,
            name=issue.name,
            state_id=issue.state_id,
            sort_order=issue.sort_order,
            completed_at=issue.completed_at,
            estimate_point=issue.estimate_point_id,
            priority=issue.priority,
            start_date=issue.start_date,
            target_date=issue.target_date,
            estimated_hours=issue.estimated_hours,
            is_overtime=issue.is_overtime,
            wanted_role=issue.wanted_role,
            hour_shares=issue.hour_shares,
            sequence_id=issue.sequence_id,
            project_id=issue.project_id,
            parent_id=issue.parent_id,
            cycle_id=getattr(issue, "cycle_id", None),
            sub_issues_count=getattr(issue, "sub_issues_count", None),
            created_at=issue.created_at,
            updated_at=issue.updated_at,
            created_by=issue.created_by_id,
            updated_by=issue.updated_by_id,
            attachment_count=getattr(issue, "attachment_count", None),
            link_count=getattr(issue, "link_count", None),
            is_draft=issue.is_draft,
            archived_at=issue.archived_at,
            state__group=issue.state.group if issue.state else None,
            assignee_ids=[assignee.assignee_id for assignee in issue.issue_assignee.all()],
            label_ids=[label.label_id for label in issue.label_issue.all()],
            module_ids=[module.module_id for module in issue.issue_module.all()],
        )
