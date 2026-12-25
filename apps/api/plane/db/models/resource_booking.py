# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import F, Q

# Module imports
from .project import ProjectBaseModel


def get_default_weekdays():
    return [1, 2, 3, 4, 5]


class ResourceBooking(ProjectBaseModel):
    """Hours planned for a person on a project, or for somebody still to be found"""

    # Null for an open position
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="resource_bookings",
    )
    # The role or purpose. Required for an open position.
    title = models.CharField(max_length=255, blank=True, default="")
    # Both inclusive
    start_date = models.DateField()
    end_date = models.DateField()
    # ISO weekdays, 1 for Monday to 7 for Sunday, sorted
    weekdays = models.JSONField(default=get_default_weekdays)
    hours_per_day = models.DecimalField(max_digits=4, decimal_places=2)
    note = models.TextField(blank=True, default="")
    # Saved over the daily limit by a workspace admin
    is_forced = models.BooleanField(default=False)
    # Also on days off, and on top of the working hours instead of within them
    is_overtime = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=F("start_date")), name="resource_booking_end_not_before_start"
            ),
            models.CheckConstraint(
                condition=Q(hours_per_day__gt=0, hours_per_day__lte=24), name="resource_booking_hours_of_a_day"
            ),
            models.CheckConstraint(
                condition=Q(member__isnull=False) | ~Q(title=""), name="resource_booking_open_position_has_title"
            ),
        ]
        verbose_name = "Resource Booking"
        verbose_name_plural = "Resource Bookings"
        db_table = "resource_bookings"
        ordering = ("start_date", "created_at", "id")
