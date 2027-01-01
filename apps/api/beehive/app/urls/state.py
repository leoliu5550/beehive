# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from beehive.app.views import (
    IntakeStateEndpoint,
    ProjectStateDetailEndpoint,
    ProjectStateMarkDefaultEndpoint,
    ProjectStatesEndpoint,
)


urlpatterns = [
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/states/",
        ProjectStatesEndpoint.as_view(),
        name="project-states",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/states/<uuid:pk>/",
        ProjectStateDetailEndpoint.as_view(),
        name="project-state",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/intake-state/",
        IntakeStateEndpoint.as_view(),
        name="intake-state",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/states/<uuid:pk>/mark-default/",
        ProjectStateMarkDefaultEndpoint.as_view(),
        name="project-state",
    ),
]
