# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db.models import BooleanField, Case, Exists, OuterRef, Q, When
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from ..base import BaseAPIView
from beehive.app.permissions import ROLE, allow_permission
from beehive.app.serializers import (
    NotificationSerializer,
    NotificationSnoozeSerializer,
    UserNotificationPreferenceSerializer,
    UserNotificationPreferenceWriteSerializer,
)
from beehive.db.models import (
    Issue,
    IssueAssignee,
    IssueSubscriber,
    Notification,
    ProjectMember,
    UserNotificationPreference,
    WorkspaceMember,
)
from beehive.utils.order_queryset import NOTIFICATION_ORDER_BY_ALLOWLIST, sanitize_order_by

# Work items, and what is told by beehive.utils.workspace_roles
LISTED_ENTITIES = ("issue", "workspace_role", "project_member")


def notifications_of(user, slug):
    """The user's notifications, without those of projects they have left: they tell what work items were called"""
    member = ProjectMember.objects.filter(project_id=OuterRef("project_id"), member=user, is_active=True)
    return Notification.objects.filter(
        Q(project__isnull=True) | Exists(member), workspace__slug=slug, receiver_id=user.id
    )


def get_user_notification(*, user, slug, pk):
    return notifications_of(user, slug).get(pk=pk)


def list_notifications_queryset(
    *, user, slug, snoozed="false", archived="false", read=None, notification_type="all", mentioned=False
):
    q_filters = Q()
    intake_issue = Issue.objects.filter(
        pk=OuterRef("entity_identifier"),
        issue_intake__status__in=[0, 2, -2],
        workspace__slug=slug,
    )

    notifications = (
        notifications_of(user, slug)
        .filter(entity_name__in=LISTED_ENTITIES)
        .annotate(is_inbox_issue=Exists(intake_issue))
        .annotate(is_intake_issue=Exists(intake_issue))
        .annotate(
            is_mentioned_notification=Case(
                When(sender__icontains="mentioned", then=True),
                default=False,
                output_field=BooleanField(),
            )
        )
        .select_related("workspace", "project", "triggered_by", "receiver")
        .order_by("snoozed_till", "-created_at")
    )

    snoozed_filters = {
        "true": Q(snoozed_till__lt=timezone.now()) | Q(snoozed_till__isnull=False),
        "false": Q(snoozed_till__gte=timezone.now()) | Q(snoozed_till__isnull=True),
    }
    notifications = notifications.filter(snoozed_filters[snoozed])

    archived_filters = {
        "true": Q(archived_at__isnull=False),
        "false": Q(archived_at__isnull=True),
    }
    notifications = notifications.filter(archived_filters[archived])

    if read == "false":
        notifications = notifications.filter(read_at__isnull=True)
    elif read == "true":
        notifications = notifications.filter(read_at__isnull=False)

    if mentioned:
        notifications = notifications.filter(sender__icontains="mentioned")
    else:
        notifications = notifications.exclude(sender__icontains="mentioned")

    types = notification_type.split(",")
    if "subscribed" in types:
        issue_ids = (
            IssueSubscriber.objects.filter(workspace__slug=slug, subscriber_id=user.id)
            .annotate(created=Exists(Issue.objects.filter(created_by=user, pk=OuterRef("issue_id"))))
            .annotate(assigned=Exists(IssueAssignee.objects.filter(pk=OuterRef("issue_id"), assignee=user)))
            .filter(created=False, assigned=False)
            .values_list("issue_id", flat=True)
        )
        q_filters |= Q(entity_identifier__in=issue_ids)

    if "assigned" in types:
        issue_ids = IssueAssignee.objects.filter(workspace__slug=slug, assignee_id=user.id).values_list(
            "issue_id", flat=True
        )
        q_filters |= Q(entity_identifier__in=issue_ids)

    if "created" in types:
        if WorkspaceMember.objects.filter(workspace__slug=slug, member=user, role__lt=15, is_active=True).exists():
            notifications = notifications.none()
        else:
            issue_ids = Issue.objects.filter(workspace__slug=slug, created_by=user).values_list("pk", flat=True)
            q_filters |= Q(entity_identifier__in=issue_ids)

    return notifications.filter(q_filters)


def update_notification_snooze(*, notification, snoozed_till):
    notification.snoozed_till = snoozed_till
    notification.save()
    return notification


def set_notification_read(*, notification, read_at):
    notification.read_at = read_at
    notification.save()
    return notification


def set_notification_archived(*, notification, archived_at):
    notification.archived_at = archived_at
    notification.save()
    return notification


def unread_notification_counts(*, user, slug):
    base_unread = notifications_of(user, slug).filter(
        read_at__isnull=True,
        archived_at__isnull=True,
        snoozed_till__isnull=True,
    )
    return {
        "total_unread_notifications_count": int(base_unread.exclude(sender__icontains="mentioned").count()),
        "mention_unread_notifications_count": int(base_unread.filter(sender__icontains="mentioned").count()),
    }


def mark_all_notifications_read(*, user, slug, snoozed=False, archived=False, notification_type="all"):
    notifications = (
        notifications_of(user, slug)
        .filter(read_at__isnull=True)
        .select_related("workspace", "project", "triggered_by", "receiver")
        .order_by("snoozed_till", "-created_at")
    )

    if snoozed:
        notifications = notifications.filter(Q(snoozed_till__lt=timezone.now()) | Q(snoozed_till__isnull=False))
    else:
        notifications = notifications.filter(Q(snoozed_till__gte=timezone.now()) | Q(snoozed_till__isnull=True))

    if archived:
        notifications = notifications.filter(archived_at__isnull=False)
    else:
        notifications = notifications.filter(archived_at__isnull=True)

    if notification_type == "watching":
        issue_ids = IssueSubscriber.objects.filter(workspace__slug=slug, subscriber_id=user.id).values_list(
            "issue_id", flat=True
        )
        notifications = notifications.filter(entity_identifier__in=issue_ids)

    if notification_type == "assigned":
        issue_ids = IssueAssignee.objects.filter(workspace__slug=slug, assignee_id=user.id).values_list(
            "issue_id", flat=True
        )
        notifications = notifications.filter(entity_identifier__in=issue_ids)

    if notification_type == "created":
        if WorkspaceMember.objects.filter(workspace__slug=slug, member=user, role__lt=15, is_active=True).exists():
            notifications = Notification.objects.none()
        else:
            issue_ids = Issue.objects.filter(workspace__slug=slug, created_by=user).values_list("pk", flat=True)
            notifications = notifications.filter(entity_identifier__in=issue_ids)

    now = timezone.now()
    updated_notifications = []
    for notification in notifications:
        notification.read_at = now
        updated_notifications.append(notification)
    Notification.objects.bulk_update(updated_notifications, ["read_at"], batch_size=100)


def update_user_notification_preference(*, preference, data):
    for field, value in data.items():
        setattr(preference, field, value)
    preference.save()
    return preference


class NotificationsEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        notifications = list_notifications_queryset(
            user=request.user,
            slug=slug,
            snoozed=request.GET.get("snoozed", "false"),
            archived=request.GET.get("archived", "false"),
            read=request.GET.get("read", None),
            notification_type=request.GET.get("type", "all"),
            mentioned=request.GET.get("mentioned", False),
        )

        if request.GET.get("per_page", False) and request.GET.get("cursor", False):
            return self.paginate(
                order_by=sanitize_order_by(
                    request.GET.get("order_by", "-created_at"),
                    NOTIFICATION_ORDER_BY_ALLOWLIST,
                    "-created_at",
                ),
                request=request,
                queryset=notifications,
                on_results=lambda items: NotificationSerializer(items, many=True).data,
            )

        return Response(NotificationSerializer(notifications, many=True).data, status=status.HTTP_200_OK)


class NotificationDetailEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def patch(self, request, slug, pk):
        notification = get_user_notification(user=request.user, slug=slug, pk=pk)
        # Only snoozed_till can be updated
        serializer = NotificationSnoozeSerializer(data={"snoozed_till": request.data.get("snoozed_till", None)})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        notification = update_notification_snooze(
            notification=notification,
            snoozed_till=serializer.validated_data.get("snoozed_till"),
        )
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)


class NotificationReadEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def post(self, request, slug, pk):
        notification = get_user_notification(user=request.user, slug=slug, pk=pk)
        notification = set_notification_read(notification=notification, read_at=timezone.now())
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def delete(self, request, slug, pk):
        notification = get_user_notification(user=request.user, slug=slug, pk=pk)
        notification = set_notification_read(notification=notification, read_at=None)
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)


class NotificationArchiveEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def post(self, request, slug, pk):
        notification = get_user_notification(user=request.user, slug=slug, pk=pk)
        notification = set_notification_archived(notification=notification, archived_at=timezone.now())
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def delete(self, request, slug, pk):
        notification = get_user_notification(user=request.user, slug=slug, pk=pk)
        notification = set_notification_archived(notification=notification, archived_at=None)
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)


class UnreadNotificationEndpoint(BaseAPIView):
    use_read_replica = True

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        return Response(unread_notification_counts(user=request.user, slug=slug), status=status.HTTP_200_OK)


class MarkAllReadNotificationEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def post(self, request, slug):
        mark_all_notifications_read(
            user=request.user,
            slug=slug,
            snoozed=request.data.get("snoozed", False),
            archived=request.data.get("archived", False),
            notification_type=request.data.get("type", "all"),
        )
        return Response({"message": "Successful"}, status=status.HTTP_200_OK)


class UserNotificationPreferenceEndpoint(BaseAPIView):
    def get(self, request):
        preference = UserNotificationPreference.objects.get(user=request.user)
        return Response(UserNotificationPreferenceSerializer(preference).data, status=status.HTTP_200_OK)

    def patch(self, request):
        preference = UserNotificationPreference.objects.get(user=request.user)
        serializer = UserNotificationPreferenceWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        preference = update_user_notification_preference(preference=preference, data=serializer.validated_data)
        return Response(UserNotificationPreferenceSerializer(preference).data, status=status.HTTP_200_OK)
