# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from beehive.app.views import (
    AbsenceEndpoint,
    AbsencesEndpoint,
    CalendarDayEndpoint,
    CalendarDaysEndpoint,
    CalendarImportEndpoint,
    WorkCalendarEndpoint,
)


urlpatterns = [
    path("workspaces/<str:slug>/calendar/", WorkCalendarEndpoint.as_view(), name="work-calendar"),
    path("workspaces/<str:slug>/calendar/days/", CalendarDaysEndpoint.as_view(), name="calendar-days"),
    path("workspaces/<str:slug>/calendar/days/<uuid:pk>/", CalendarDayEndpoint.as_view(), name="calendar-day"),
    path("workspaces/<str:slug>/calendar/import/", CalendarImportEndpoint.as_view(), name="calendar-import"),
    path("workspaces/<str:slug>/absences/", AbsencesEndpoint.as_view(), name="absences"),
    path("workspaces/<str:slug>/absences/<uuid:pk>/", AbsenceEndpoint.as_view(), name="absence"),
]
