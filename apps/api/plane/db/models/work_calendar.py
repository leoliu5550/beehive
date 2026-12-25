# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from datetime import time

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import F, Q

# Module imports
from .base import BaseModel
from .resource_booking import get_default_weekdays


class WorkCalendar(BaseModel):
    """When people of a workspace work in an ordinary week. Without a row, the defaults apply."""

    workspace = models.OneToOneField("db.Workspace", on_delete=models.CASCADE, related_name="work_calendar")
    # ISO weekdays, 1 for Monday to 7 for Sunday, sorted
    weekdays = models.JSONField(default=get_default_weekdays)
    # Local times, wherever somebody is
    day_start = models.TimeField(default=time(9))
    day_end = models.TimeField(default=time(18))
    # Both null without a lunch break
    lunch_start = models.TimeField(null=True, blank=True, default=time(12))
    lunch_end = models.TimeField(null=True, blank=True, default=time(13))

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(day_end__gt=F("day_start")), name="work_calendar_end_after_start"),
            models.CheckConstraint(
                condition=Q(lunch_start__isnull=True, lunch_end__isnull=True)
                | Q(
                    lunch_start__isnull=False,
                    lunch_end__isnull=False,
                    lunch_end__gt=F("lunch_start"),
                    lunch_start__gte=F("day_start"),
                    lunch_end__lte=F("day_end"),
                ),
                name="work_calendar_lunch_within_the_day",
            ),
        ]
        verbose_name = "Work Calendar"
        verbose_name_plural = "Work Calendars"
        db_table = "work_calendars"
        ordering = ("-created_at",)


class CalendarDay(BaseModel):
    """A date on which the week does not decide whether people work"""

    class Kind(models.TextChoices):
        OFF = "off"
        WORKING = "working"

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="calendar_days")
    date = models.DateField()
    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "date"],
                condition=Q(deleted_at__isnull=True),
                name="calendar_day_unique_workspace_date_when_deleted_at_null",
            ),
        ]
        verbose_name = "Calendar Day"
        verbose_name_plural = "Calendar Days"
        db_table = "calendar_days"
        ordering = ("date",)


class Absence(BaseModel):
    """Somebody is away. Nobody has to say why, so there is no field for it."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="absences")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="absences")
    # Both inclusive
    start_date = models.DateField()
    end_date = models.DateField()
    # On each of the days. Both null for whole days.
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="absence_end_not_before_start"),
            models.CheckConstraint(
                condition=Q(start_time__isnull=True, end_time__isnull=True)
                | Q(start_time__isnull=False, end_time__isnull=False, end_time__gt=F("start_time")),
                name="absence_whole_days_or_from_to",
            ),
        ]
        indexes = [models.Index(fields=["workspace", "member", "end_date"], name="absence_member_end_idx")]
        verbose_name = "Absence"
        verbose_name_plural = "Absences"
        db_table = "absences"
        ordering = ("start_date", "start_time", "created_at", "id")
