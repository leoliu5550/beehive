# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from beehive.app.views import (
    ProjectViewDetailEndpoint,
    ProjectViewFavoriteDetailEndpoint,
    ProjectViewFavoritesEndpoint,
    ProjectViewsEndpoint,
    WorkspaceViewDetailEndpoint,
    WorkspaceViewIssuesEndpoint,
    WorkspaceViewsEndpoint,
)


urlpatterns = [
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/views/",
        ProjectViewsEndpoint.as_view(),
        name="project-view",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/views/<uuid:pk>/",
        ProjectViewDetailEndpoint.as_view(),
        name="project-view",
    ),
    path(
        "workspaces/<str:slug>/views/",
        WorkspaceViewsEndpoint.as_view(),
        name="global-view",
    ),
    path(
        "workspaces/<str:slug>/views/<uuid:pk>/",
        WorkspaceViewDetailEndpoint.as_view(),
        name="global-view",
    ),
    path(
        "workspaces/<str:slug>/issues/",
        WorkspaceViewIssuesEndpoint.as_view(),
        name="global-view-issues",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/user-favorite-views/",
        ProjectViewFavoritesEndpoint.as_view(),
        name="user-favorite-view",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/user-favorite-views/<uuid:view_id>/",
        ProjectViewFavoriteDetailEndpoint.as_view(),
        name="user-favorite-view",
    ),
]
