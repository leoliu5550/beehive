# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Typed Input/Output dataclasses for notification endpoints."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, TypedDict
from uuid import UUID

from beehive.db.models import Notification, User, UserNotificationPreference
from .base import UNSET, InputSchema, OutputSchema, Unset


class NotificationIssueLiteData(TypedDict, total=False):
    id: str
    name: str
    identifier: str
    sequence_id: int
    state_name: str
    state_group: str


class NotificationIssueActivityData(TypedDict, total=False):
    id: str
    verb: str
    field: str
    actor: str
    issue_comment: str
    new_value: str | None
    old_value: str | None
    old_identifier: str | None
    new_identifier: str | None


class IssueNotificationData(TypedDict, total=False):
    issue: NotificationIssueLiteData
    issue_activity: NotificationIssueActivityData


class NotificationProjectRef(TypedDict):
    id: str
    name: str


class NotificationMemberRef(TypedDict, total=False):
    id: str
    display_name: str
    avatar_url: str | None


class ProjectMemberNotificationData(TypedDict, total=False):
    kind: Literal["joined_project", "project_without_lead"]
    project: NotificationProjectRef
    source: Literal["directory"]


class WorkspaceRoleNotificationData(TypedDict, total=False):
    kind: str
    key: str | None
    name: str
    old_name: str
    rights: list[str]
    added: list[str]
    removed: list[str]
    member: NotificationMemberRef
    project: NotificationProjectRef
    is_system_engineer: bool
    source: Literal["directory"]


type NotificationData = IssueNotificationData | ProjectMemberNotificationData | WorkspaceRoleNotificationData


@dataclass(frozen=True, slots=True)
class NotificationListQuery(InputSchema):
    snoozed: str = "false"
    archived: str = "false"
    read: str | None = None
    notification_type: str = "all"
    mentioned: bool = False


@dataclass(frozen=True, slots=True)
class NotificationSnoozeInput(InputSchema):
    snoozed_till: datetime | None = None


@dataclass(frozen=True, slots=True)
class MarkAllReadInput(InputSchema):
    snoozed: bool = False
    archived: bool = False
    notification_type: str = "all"


@dataclass(frozen=True, slots=True)
class UserNotificationPreferenceUpdateInput(InputSchema):
    property_change: bool | Unset = UNSET
    state_change: bool | Unset = UNSET
    comment: bool | Unset = UNSET
    mention: bool | Unset = UNSET
    issue_completed: bool | Unset = UNSET


@dataclass(frozen=True, slots=True)
class UserLiteOutput(OutputSchema):
    id: UUID
    first_name: str
    last_name: str
    avatar: str
    avatar_url: str | None
    is_bot: bool
    display_name: str

    @classmethod
    def from_model(cls, user: User) -> "UserLiteOutput":
        return cls(
            id=user.id,
            first_name=user.first_name,
            last_name=user.last_name,
            avatar=user.avatar,
            avatar_url=user.avatar_url,
            is_bot=user.is_bot,
            display_name=user.display_name,
        )


@dataclass(frozen=True, slots=True)
class NotificationOutput(OutputSchema):
    id: UUID
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    data: NotificationData | None
    entity_identifier: UUID | None
    entity_name: str
    title: str
    message: str | None
    message_html: str
    message_stripped: str | None
    sender: str
    read_at: datetime | None
    snoozed_till: datetime | None
    archived_at: datetime | None
    created_by: UUID | None
    updated_by: UUID | None
    workspace: UUID
    project: UUID | None
    triggered_by: UUID | None
    receiver: UUID
    triggered_by_details: UserLiteOutput | None
    is_inbox_issue: bool | Unset = UNSET
    is_intake_issue: bool | Unset = UNSET
    is_mentioned_notification: bool | Unset = UNSET

    @classmethod
    def from_model(cls, notification: Notification) -> "NotificationOutput":
        triggered_by_details = (
            UserLiteOutput.from_model(notification.triggered_by) if notification.triggered_by is not None else None
        )
        return cls(
            id=notification.id,
            created_at=notification.created_at,
            updated_at=notification.updated_at,
            deleted_at=notification.deleted_at,
            data=notification.data,
            entity_identifier=notification.entity_identifier,
            entity_name=notification.entity_name,
            title=notification.title,
            message=notification.message,
            message_html=notification.message_html,
            message_stripped=notification.message_stripped,
            sender=notification.sender,
            read_at=notification.read_at,
            snoozed_till=notification.snoozed_till,
            archived_at=notification.archived_at,
            created_by=notification.created_by_id,
            updated_by=notification.updated_by_id,
            workspace=notification.workspace_id,
            project=notification.project_id,
            triggered_by=notification.triggered_by_id,
            receiver=notification.receiver_id,
            triggered_by_details=triggered_by_details,
            is_inbox_issue=getattr(notification, "is_inbox_issue", UNSET),
            is_intake_issue=getattr(notification, "is_intake_issue", UNSET),
            is_mentioned_notification=getattr(notification, "is_mentioned_notification", UNSET),
        )


@dataclass(frozen=True, slots=True)
class UnreadNotificationCountsOutput(OutputSchema):
    total_unread_notifications_count: int
    mention_unread_notifications_count: int


@dataclass(frozen=True, slots=True)
class UserNotificationPreferenceOutput(OutputSchema):
    id: UUID
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    property_change: bool
    state_change: bool
    comment: bool
    mention: bool
    issue_completed: bool
    created_by: UUID | None
    updated_by: UUID | None
    user: UUID
    workspace: UUID | None
    project: UUID | None

    @classmethod
    def from_model(cls, preference: UserNotificationPreference) -> "UserNotificationPreferenceOutput":
        return cls(
            id=preference.id,
            created_at=preference.created_at,
            updated_at=preference.updated_at,
            deleted_at=preference.deleted_at,
            property_change=preference.property_change,
            state_change=preference.state_change,
            comment=preference.comment,
            mention=preference.mention,
            issue_completed=preference.issue_completed,
            created_by=preference.created_by_id,
            updated_by=preference.updated_by_id,
            user=preference.user_id,
            workspace=preference.workspace_id,
            project=preference.project_id,
        )
