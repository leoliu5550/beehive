# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from beehive.app.views import (
    GitlabConnectionEndpoint,
    GitlabGroupProjectsEndpoint,
    GitlabProjectLabelsEndpoint,
    GitlabProjectStatesEndpoint,
    GitlabProjectSyncEndpoint,
    GitlabProjectSyncRunEndpoint,
    GitlabSourcesEndpoint,
    GitlabWorkItemEndpoint,
    GitlabWorkItemSyncEndpoint,
)


urlpatterns = [
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/gitlab/connection/",
        GitlabConnectionEndpoint.as_view(),
        name="gitlab-connection",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/gitlab/sources/",
        GitlabSourcesEndpoint.as_view(),
        name="gitlab-sources",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/gitlab/groups/<int:group_id>/projects/",
        GitlabGroupProjectsEndpoint.as_view(),
        name="gitlab-group-projects",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/gitlab-sync/",
        GitlabProjectSyncEndpoint.as_view(),
        name="gitlab-project-sync",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/gitlab-sync/run/",
        GitlabProjectSyncRunEndpoint.as_view(),
        name="gitlab-project-sync-run",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/gitlab-sync/labels/",
        GitlabProjectLabelsEndpoint.as_view(),
        name="gitlab-project-labels",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/gitlab-sync/states/",
        GitlabProjectStatesEndpoint.as_view(),
        name="gitlab-project-states",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/gitlab/",
        GitlabWorkItemEndpoint.as_view(),
        name="gitlab-work-item",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/gitlab/sync/",
        GitlabWorkItemSyncEndpoint.as_view(),
        name="gitlab-work-item-sync",
    ),
]
