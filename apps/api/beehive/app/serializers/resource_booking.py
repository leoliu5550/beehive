# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from decimal import Decimal

# Third party imports
from rest_framework import serializers

# Module imports
from beehive.db.models import ResourceBooking
from beehive.db.models.resource_booking import get_default_weekdays
from beehive.utils.resource_planning import MAX_BOOKING_DAYS
from beehive.utils.work_calendar import matching_days
from beehive.utils.work_item_hours import EstimatedHoursField, HourSharesField
from .base import BaseSerializer


class ResourceBookingSerializer(BaseSerializer):
    """Reads bookings of ``beehive.utils.resource_planning.bookings()``"""

    project_id = serializers.UUIDField()
    member_id = serializers.UUIDField(allow_null=True)
    hours_per_day = serializers.FloatField()
    is_member_active = serializers.BooleanField(allow_null=True)

    class Meta:
        model = ResourceBooking
        fields = [
            "id",
            "project_id",
            "member_id",
            "title",
            "start_date",
            "end_date",
            "weekdays",
            "hours_per_day",
            "note",
            "is_forced",
            "is_overtime",
            "is_member_active",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class BookingPatternSerializer(serializers.Serializer):
    """The days of a booking and the hours on each of them"""

    start_date = serializers.DateField()
    end_date = serializers.DateField()
    weekdays = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=7),
        default=get_default_weekdays,
        allow_empty=False,
        max_length=7,
    )
    hours_per_day = serializers.DecimalField(max_digits=4, decimal_places=2, max_value=24)

    def validate_weekdays(self, value):
        return sorted(set(value))

    def validate_hours_per_day(self, value):
        if value <= 0:
            raise serializers.ValidationError("Enter more than 0 hours")
        if value % Decimal("0.25"):
            raise serializers.ValidationError("Enter the hours in steps of 0.25")
        return value

    def _value(self, attrs, field):
        return attrs[field] if field in attrs else getattr(self.instance, field)

    def validate(self, attrs):
        start, end = self._value(attrs, "start_date"), self._value(attrs, "end_date")
        if end < start:
            raise serializers.ValidationError("The end date is before the start date")
        if (end - start).days >= MAX_BOOKING_DAYS:
            raise serializers.ValidationError(f"A booking can last at most {MAX_BOOKING_DAYS} days")
        if not matching_days(start, end, self._value(attrs, "weekdays")):
            raise serializers.ValidationError("None of the weekdays is between the start and the end date")
        return attrs


class WorkItemCheckSerializer(serializers.Serializer):
    """The fields of a work item that decide whose time it takes"""

    issue_id = serializers.UUIDField(allow_null=True, default=None)
    estimated_hours = EstimatedHoursField(allow_null=True, default=None)
    start_date = serializers.DateField(allow_null=True, default=None)
    target_date = serializers.DateField(allow_null=True, default=None)
    is_overtime = serializers.BooleanField(default=False)
    assignee_ids = serializers.ListField(child=serializers.UUIDField(), default=list, max_length=500)
    hour_shares = HourSharesField(default=dict)


class BookingConfirmationSerializer(serializers.Serializer):
    """What somebody confirms after they were asked"""

    # Save over the daily limit
    force = serializers.BooleanField(default=False)
    # Save although the person is away
    accept_absence = serializers.BooleanField(default=False)


class ResourceBookingWriteSerializer(BookingConfirmationSerializer, BookingPatternSerializer):
    member_id = serializers.UUIDField(allow_null=True, required=False)
    title = serializers.CharField(max_length=255, allow_blank=True, required=False)
    note = serializers.CharField(allow_blank=True, required=False)
    is_overtime = serializers.BooleanField(required=False)
    # That many open positions
    count = serializers.IntegerField(min_value=1, max_value=20, default=1)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        member_id = attrs.get("member_id", self.instance and self.instance.member_id)
        if member_id is None and not attrs.get("title", self.instance.title if self.instance else ""):
            raise serializers.ValidationError("Enter a title for the open position")
        if member_id is not None and attrs.get("count", 1) > 1:
            raise serializers.ValidationError("Only open positions can be added several at a time")
        return attrs
