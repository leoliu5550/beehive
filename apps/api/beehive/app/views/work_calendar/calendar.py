# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import transaction
from django.utils import timezone

# Third party imports
from rest_framework import serializers, status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

# Module imports
from beehive.app.permissions import ROLE, allow_permission
from beehive.app.serializers import CalendarDayWriteSerializer, WorkCalendarSerializer
from beehive.db.models import CalendarDay, WorkCalendar, Workspace
from beehive.utils.calendar_import import MAX_FILE_SIZE, CalendarFileError, read_calendar_file
from beehive.utils.work_calendar import Calendar, special_days, week_of_workspace
from ..base import BaseAPIView
from ..resource_booking.base import invalid, query_range, validated


def week_data(week):
    return {**WorkCalendarSerializer(week).data, "daily_hours": float(Calendar(week).daily_hours)}


def day_data(day):
    return {"id": str(day.id), "date": day.date.isoformat(), "kind": day.kind, "name": day.name}


def lock_calendar(slug):
    """Take turns with every other change of the calendar, in a transaction. Returns the workspace."""
    # NO KEY: adding rows that refer to the workspace need not wait
    return Workspace.objects.select_for_update(no_key=True).get(slug=slug)


def save_days(workspace, days, user):
    """days has the kind and name by date. Call it after lock_calendar."""
    existing = {day.date: day for day in CalendarDay.objects.filter(workspace=workspace, date__in=days)}
    new, changed, now = [], [], timezone.now()
    for date, (kind, name) in days.items():
        day = existing.get(date)
        if day is None:
            new.append(CalendarDay(workspace=workspace, date=date, kind=kind, name=name, created_by=user))
        elif (day.kind, day.name) != (kind, name):
            day.kind, day.name, day.updated_by, day.updated_at = kind, name, user, now
            changed.append(day)
    CalendarDay.objects.bulk_create(new)
    CalendarDay.objects.bulk_update(changed, ["kind", "name", "updated_by", "updated_at"])


class WorkCalendarEndpoint(BaseAPIView):
    """The working time of the workspace, and the dates that differ from it"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        start, end = query_range(request)
        return Response(
            {
                **week_data(week_of_workspace(slug)),
                "days": [day_data(day) for day in special_days(slug, start, end)],
            },
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        with transaction.atomic():
            workspace = lock_calendar(slug)
            week = WorkCalendar.objects.filter(workspace=workspace).first() or WorkCalendar(workspace=workspace)
            values = validated(WorkCalendarSerializer(week, data=request.data, partial=True))
            for field, value in values.items():
                setattr(week, field, value)
            week.save()
        return Response(week_data(week), status=status.HTTP_200_OK)


class CalendarDaysEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        day = validated(CalendarDayWriteSerializer(data=request.data))
        with transaction.atomic():
            workspace = lock_calendar(slug)
            save_days(workspace, {day["date"]: (day["kind"], day["name"])}, request.user)
            saved = CalendarDay.objects.get(workspace=workspace, date=day["date"])
        return Response(day_data(saved), status=status.HTTP_201_CREATED)


class CalendarDayEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, pk):
        CalendarDay.objects.get(pk=pk, workspace__slug=slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CalendarImportEndpoint(BaseAPIView):
    """Shows what a file would change, and with dry_run=false changes it"""

    parser_classes = [MultiPartParser]

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        # Not in a serializer: in a form, it takes a missing value for false
        try:
            is_dry_run = serializers.BooleanField().run_validation(request.data.get("dry_run", True))
        except serializers.ValidationError as e:
            raise invalid(f"dry_run: {e.detail[0]}")
        file = request.FILES.get("file")
        if file is None:
            raise invalid("Choose a file")
        if file.size > MAX_FILE_SIZE:
            raise invalid("The file can have at most 1 MB", code="FILE_TOO_LARGE")
        content = file.read()

        with transaction.atomic():
            workspace = lock_calendar(slug)
            try:
                found = read_calendar_file(content, week_of_workspace(slug).weekdays)
            except CalendarFileError as e:
                raise invalid(str(e), code=e.code)
            existing = {
                day.date: (day.kind, day.name)
                for day in CalendarDay.objects.filter(workspace=workspace, date__in=found.days)
            }
            if not is_dry_run:
                save_days(workspace, found.days, request.user)

        def change(day):
            if day not in existing:
                return "new"
            return "same" if existing[day] == found.days[day] else "changed"

        return Response(
            {
                "days": [
                    {"date": day.isoformat(), "kind": kind, "name": name, "change": change(day)}
                    for day, (kind, name) in sorted(found.days.items())
                ],
                "skipped": found.skipped,
            },
            status=status.HTTP_200_OK,
        )
