# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import copy

# Django imports
from django.db import transaction
from django.db.models import Exists, F, Func, OuterRef, Prefetch, Q, Subquery
from django.utils.decorators import method_decorator
from django.views.decorators.gzip import gzip_page

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from .. import BaseAPIView
from beehive.app.permissions import ROLE, allow_permission
from beehive.app.serializers import IssueViewSerializer, IssueViewWriteSerializer, ViewIssueListSerializer
from beehive.app.serializers.favorite import get_favorite_entities
from beehive.bgtasks.recent_visited_task import recent_visited_task
from beehive.db.models import (
    CycleIssue,
    FileAsset,
    Issue,
    IssueAssignee,
    IssueLabel,
    IssueLink,
    IssueView,
    ModuleIssue,
    Project,
    ProjectMember,
    UserFavorite,
    UserRecentVisit,
    Workspace,
    WorkspaceMember,
)
from beehive.utils.filters import ComplexFilterBackend, IssueFilterSet
from beehive.utils.issue_filters import issue_filters
from beehive.utils.order_queryset import VIEW_ORDER_BY_ALLOWLIST, order_issue_queryset, sanitize_order_by


class ViewMutationError(Exception):
    """Raised when a view cannot be modified or deleted due to business rules."""


def workspace_views_queryset(*, slug, user, order_by="-created_at"):
    return (
        IssueView.objects.filter(workspace__slug=slug, project__isnull=True)
        .filter(Q(owned_by=user) | Q(access=1))
        .order_by(sanitize_order_by(order_by, VIEW_ORDER_BY_ALLOWLIST, "-created_at"))
        .distinct()
    )


def create_workspace_view(*, slug, user, data):
    workspace = Workspace.objects.get(slug=slug)
    query_params = data.get("filters", {})
    query = issue_filters(query_params, "POST") if query_params else {}
    return IssueView.objects.create(workspace_id=workspace.id, owned_by=user, query=query, **data)


def update_workspace_view(*, slug, pk, user, data):
    with transaction.atomic():
        workspace_view = IssueView.objects.select_for_update().get(pk=pk, workspace__slug=slug, project__isnull=True)
        if workspace_view.is_locked:
            raise ViewMutationError("view is locked")
        if workspace_view.owned_by_id != user.id:
            raise ViewMutationError("Only the owner of the view can update the view")

        for field, value in data.items():
            setattr(workspace_view, field, value)
        workspace_view.save()
        return workspace_view


def delete_workspace_view(*, slug, pk, user):
    workspace_view = IssueView.objects.get(pk=pk, workspace__slug=slug, project__isnull=True)
    is_workspace_admin = WorkspaceMember.objects.filter(
        workspace__slug=slug, member=user, role=20, is_active=True
    ).exists()
    if not (is_workspace_admin or workspace_view.owned_by == user):
        raise ViewMutationError("Only admin or owner can delete the view")

    workspace_view.delete()
    UserFavorite.objects.filter(
        workspace__slug=slug,
        entity_identifier=pk,
        project__isnull=True,
        entity_type="view",
    ).delete()


def project_issue_permission_filters(user):
    """Project permission filters for guest users and role-based access control."""
    return Q(
        Q(
            project__project_projectmember__role=5,
            project__guest_view_all_features=True,
        )
        | Q(
            project__project_projectmember__role=5,
            project__guest_view_all_features=False,
            created_by=user,
        )
        | Q(project__project_projectmember__role__gt=5),
        project__project_projectmember__member=user,
        project__project_projectmember__is_active=True,
    )


def annotate_view_issues(issues):
    return (
        issues.annotate(
            cycle_id=Subquery(
                CycleIssue.objects.filter(issue=OuterRef("id"), deleted_at__isnull=True).values("cycle_id")[:1]
            )
        )
        .annotate(
            link_count=IssueLink.objects.filter(issue=OuterRef("id"))
            .order_by()
            .annotate(count=Func(F("id"), function="Count"))
            .values("count")
        )
        .annotate(
            attachment_count=FileAsset.objects.filter(
                issue_id=OuterRef("id"),
                entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
            )
            .order_by()
            .annotate(count=Func(F("id"), function="Count"))
            .values("count")
        )
        .annotate(
            sub_issues_count=Issue.issue_objects.filter(parent=OuterRef("id"))
            .order_by()
            .annotate(count=Func(F("id"), function="Count"))
            .values("count")
        )
        .prefetch_related(Prefetch("issue_assignee", queryset=IssueAssignee.objects.all()))
        .prefetch_related(Prefetch("label_issue", queryset=IssueLabel.objects.all()))
        .prefetch_related(Prefetch("issue_module", queryset=ModuleIssue.objects.all()))
    )


def project_views_queryset(*, slug, project_id, user):
    favorite_subquery = UserFavorite.objects.filter(
        user=user,
        entity_identifier=OuterRef("pk"),
        entity_type="view",
        project_id=project_id,
        workspace__slug=slug,
    )
    return (
        IssueView.objects.filter(
            workspace__slug=slug,
            project_id=project_id,
            project__project_projectmember__member=user,
            project__project_projectmember__is_active=True,
            project__archived_at__isnull=True,
        )
        .filter(Q(owned_by=user) | Q(access=1))
        .select_related("project", "workspace")
        .annotate(is_favorite=Exists(favorite_subquery))
        .order_by("-is_favorite", "name")
        .distinct()
    )


def create_project_view(*, project_id, user, data):
    query_params = data.get("filters", {})
    query = issue_filters(query_params, "POST") if query_params else {}
    return IssueView.objects.create(project_id=project_id, owned_by=user, query=query, **data)


def update_project_view(*, slug, project_id, pk, user, data):
    with transaction.atomic():
        issue_view = IssueView.objects.select_for_update().get(pk=pk, workspace__slug=slug, project_id=project_id)
        if issue_view.is_locked:
            raise ViewMutationError("view is locked")
        if issue_view.owned_by_id != user.id:
            raise ViewMutationError("Only the owner of the view can update the view")

        for field, value in data.items():
            setattr(issue_view, field, value)
        issue_view.save()
        return issue_view


def delete_project_view(*, slug, project_id, pk, user):
    project_view = IssueView.objects.get(pk=pk, project_id=project_id, workspace__slug=slug)
    is_project_admin = ProjectMember.objects.filter(
        workspace__slug=slug,
        project_id=project_id,
        member=user,
        role=20,
        is_active=True,
    ).exists()
    if not (is_project_admin or project_view.owned_by_id == user.id):
        raise ViewMutationError("Only admin or owner can delete the view")

    project_view.delete()
    UserFavorite.objects.filter(
        project_id=project_id,
        workspace__slug=slug,
        entity_identifier=pk,
        entity_type="view",
    ).delete()
    UserRecentVisit.objects.filter(
        project_id=project_id,
        workspace__slug=slug,
        entity_identifier=pk,
        entity_name="view",
    ).delete(soft=False)


class WorkspaceViewsEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        queryset = workspace_views_queryset(
            slug=slug,
            user=request.user,
            order_by=request.GET.get("order_by", "-created_at"),
        )
        if WorkspaceMember.objects.filter(workspace__slug=slug, member=request.user, role=5, is_active=True).exists():
            queryset = queryset.filter(owned_by=request.user)
        fields = [field for field in request.GET.get("fields", "").split(",") if field]
        views = IssueViewSerializer(queryset, many=True, fields=fields or None).data
        return Response(views, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def post(self, request, slug):
        serializer = IssueViewWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        view = create_workspace_view(slug=slug, user=request.user, data=serializer.validated_data)
        return Response(IssueViewSerializer(view).data, status=status.HTTP_201_CREATED)


class WorkspaceViewDetailEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug, pk):
        issue_view = (
            workspace_views_queryset(
                slug=slug,
                user=request.user,
                order_by=request.GET.get("order_by", "-created_at"),
            )
            .filter(pk=pk)
            .first()
        )
        if issue_view is None:
            return Response(
                {"error": "The required object does not exist."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # A workspace GUEST sees only views they own. 404 matches the missing-view branch above.
        if (
            WorkspaceMember.objects.filter(workspace__slug=slug, member=request.user, role=5, is_active=True).exists()
            and issue_view.owned_by_id != request.user.id
        ):
            return Response(
                {"error": "The required object does not exist."},
                status=status.HTTP_404_NOT_FOUND,
            )

        recent_visited_task.delay(
            slug=slug,
            project_id=None,
            entity_name="view",
            entity_identifier=pk,
            user_id=request.user.id,
        )
        return Response(IssueViewSerializer(issue_view).data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[], level="WORKSPACE", creator=True, model=IssueView)
    def patch(self, request, slug, pk):
        serializer = IssueViewWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            workspace_view = update_workspace_view(
                slug=slug,
                pk=pk,
                user=request.user,
                data=serializer.validated_data,
            )
        except ViewMutationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(IssueViewSerializer(workspace_view).data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE", creator=True, model=IssueView)
    def delete(self, request, slug, pk):
        try:
            delete_workspace_view(slug=slug, pk=pk, user=request.user)
        except ViewMutationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceViewIssuesEndpoint(BaseAPIView):
    filter_backends = (ComplexFilterBackend,)
    filterset_class = IssueFilterSet

    @method_decorator(gzip_page)
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        issue_queryset = Issue.issue_objects.filter(workspace__slug=slug)
        issue_queryset = self.filter_queryset(issue_queryset)

        order_by_param = request.GET.get("order_by", "-created_at")

        # Apply legacy filters and project permission filters
        legacy_filters = issue_filters(request.query_params, "GET")
        issue_queryset = issue_queryset.filter(**legacy_filters).filter(project_issue_permission_filters(request.user))

        total_issue_count_queryset = copy.deepcopy(issue_queryset).only("id")
        issue_queryset = annotate_view_issues(issue_queryset)
        issue_queryset, order_by_param = order_issue_queryset(
            issue_queryset=issue_queryset, order_by_param=order_by_param
        )

        return self.paginate(
            order_by=order_by_param,
            request=request,
            queryset=issue_queryset,
            on_results=lambda issues: ViewIssueListSerializer(issues, many=True).data,
            total_count_queryset=total_issue_count_queryset,
        )


class ProjectViewsEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        queryset = project_views_queryset(slug=slug, project_id=project_id, user=request.user)
        project = Project.objects.get(id=project_id)
        if (
            ProjectMember.objects.filter(
                workspace__slug=slug,
                project_id=project_id,
                member=request.user,
                role=5,
                is_active=True,
            ).exists()
            and not project.guest_view_all_features
        ):
            queryset = queryset.filter(owned_by=request.user)
        fields = [field for field in request.GET.get("fields", "").split(",") if field]
        views = IssueViewSerializer(queryset, many=True, fields=fields or None).data
        return Response(views, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def post(self, request, slug, project_id):
        serializer = IssueViewWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        view = create_project_view(project_id=project_id, user=request.user, data=serializer.validated_data)
        return Response(IssueViewSerializer(view).data, status=status.HTTP_201_CREATED)


class ProjectViewDetailEndpoint(BaseAPIView):
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, pk):
        issue_view = (
            project_views_queryset(slug=slug, project_id=project_id, user=request.user)
            .filter(pk=pk, project_id=project_id)
            .first()
        )
        if issue_view is None:
            return Response(
                {"error": "The required object does not exist."},
                status=status.HTTP_404_NOT_FOUND,
            )

        project = Project.objects.get(id=project_id)
        if (
            ProjectMember.objects.filter(
                workspace__slug=slug,
                project_id=project_id,
                member=request.user,
                role=5,
                is_active=True,
            ).exists()
            and not project.guest_view_all_features
            and issue_view.owned_by != request.user
        ):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )

        recent_visited_task.delay(
            slug=slug,
            project_id=project_id,
            entity_name="view",
            entity_identifier=pk,
            user_id=request.user.id,
        )
        return Response(IssueViewSerializer(issue_view).data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[], creator=True, model=IssueView)
    def patch(self, request, slug, project_id, pk):
        serializer = IssueViewWriteSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            issue_view = update_project_view(
                slug=slug,
                project_id=project_id,
                pk=pk,
                user=request.user,
                data=serializer.validated_data,
            )
        except ViewMutationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(IssueViewSerializer(issue_view).data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN], creator=True, model=IssueView)
    def delete(self, request, slug, project_id, pk):
        try:
            delete_project_view(slug=slug, project_id=project_id, pk=pk, user=request.user)
        except ViewMutationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectViewFavoritesEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        view_id = request.data.get("view")
        # 404 unless the view is in this project and visible to the user
        get_favorite_entities("view", request.user.id, project_id).get(pk=view_id, workspace__slug=slug)
        UserFavorite.objects.create(
            user=request.user,
            entity_identifier=view_id,
            entity_type="view",
            project_id=project_id,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectViewFavoriteDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, view_id):
        view_favorite = UserFavorite.objects.get(
            project=project_id,
            user=request.user,
            workspace__slug=slug,
            entity_type="view",
            entity_identifier=view_id,
        )
        view_favorite.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)
