# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from beehive.app.views import (
    ProjectBookingAvailabilityEndpoint,
    ProjectBookingEndpoint,
    ProjectBookingRestoreEndpoint,
    ProjectBookingsEndpoint,
    ProjectPlannedWorkCheckEndpoint,
    ProjectPlannedWorkEndpoint,
    WorkspaceBookingOverviewEndpoint,
    WorkspaceMyBookingsEndpoint,
)


urlpatterns = [
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/bookings/",
        ProjectBookingsEndpoint.as_view(),
        name="project-bookings",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/bookings/<uuid:pk>/",
        ProjectBookingEndpoint.as_view(),
        name="project-booking",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/bookings/<uuid:pk>/restore/",
        ProjectBookingRestoreEndpoint.as_view(),
        name="project-booking-restore",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/bookings/availability/",
        ProjectBookingAvailabilityEndpoint.as_view(),
        name="project-booking-availability",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/planned-work/",
        ProjectPlannedWorkEndpoint.as_view(),
        name="project-planned-work",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/planned-work/check/",
        ProjectPlannedWorkCheckEndpoint.as_view(),
        name="project-planned-work-check",
    ),
    path(
        "workspaces/<str:slug>/bookings/overview/",
        WorkspaceBookingOverviewEndpoint.as_view(),
        name="workspace-booking-overview",
    ),
    path(
        "workspaces/<str:slug>/bookings/me/",
        WorkspaceMyBookingsEndpoint.as_view(),
        name="workspace-my-bookings",
    ),
]
