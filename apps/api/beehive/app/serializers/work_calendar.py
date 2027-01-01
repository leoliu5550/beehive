# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from beehive.db.models import CalendarDay
from beehive.utils.calendar_import import is_plausible
from beehive.utils.work_calendar import MAX_ABSENCE_DAYS


class HalfHourField(serializers.TimeField):
    """A time without seconds, at the full or half hour. Written as 09:00."""

    def __init__(self, **kwargs):
        super().__init__(format="%H:%M", input_formats=["%H:%M", "%H:%M:%S"], **kwargs)

    def to_internal_value(self, value):
        value = super().to_internal_value(value)
        if value.minute % 30 or value.second or value.microsecond:
            raise serializers.ValidationError("Enter the time in steps of half an hour")
        return value


class FromToSerializer(serializers.Serializer):
    """With partial, what is missing is taken from the instance"""

    def value(self, attrs, field):
        return attrs[field] if field in attrs else getattr(self.instance, field, None)

    def check_from_to(self, attrs, start_field, end_field):
        """Both are given and in order, or neither is. Returns them."""
        start, end = self.value(attrs, start_field), self.value(attrs, end_field)
        if (start is None) != (end is None):
            raise serializers.ValidationError(f"Enter both {start_field} and {end_field}, or neither")
        if start is not None and end <= start:
            raise serializers.ValidationError(f"{end_field} must be after {start_field}")
        return start, end


class WorkCalendarSerializer(FromToSerializer):
    weekdays = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=7), allow_empty=False, max_length=7
    )
    day_start = HalfHourField()
    day_end = HalfHourField()
    lunch_start = HalfHourField(allow_null=True)
    lunch_end = HalfHourField(allow_null=True)

    def validate_weekdays(self, value):
        return sorted(set(value))

    def validate(self, attrs):
        day_start, day_end = self.check_from_to(attrs, "day_start", "day_end")
        lunch_start, lunch_end = self.check_from_to(attrs, "lunch_start", "lunch_end")
        if lunch_start is not None:
            if lunch_start < day_start or lunch_end > day_end:
                raise serializers.ValidationError("The lunch break must be within the working time")
            if (lunch_start, lunch_end) == (day_start, day_end):
                raise serializers.ValidationError("The lunch break cannot be the whole working time")
        return attrs


class CalendarDayWriteSerializer(serializers.Serializer):
    date = serializers.DateField()
    kind = serializers.ChoiceField(choices=CalendarDay.Kind.choices)
    name = serializers.CharField(max_length=255, allow_blank=True, default="")

    def validate_date(self, value):
        if not is_plausible(value):
            raise serializers.ValidationError("Enter a date between 2000 and 2100")
        return value


class AbsenceWriteSerializer(FromToSerializer):
    member_id = serializers.UUIDField(required=False)
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    start_time = HalfHourField(allow_null=True, required=False)
    end_time = HalfHourField(allow_null=True, required=False)

    def validate(self, attrs):
        start, end = self.value(attrs, "start_date"), self.value(attrs, "end_date")
        if end < start:
            raise serializers.ValidationError("The end date is before the start date")
        if (end - start).days >= MAX_ABSENCE_DAYS:
            raise serializers.ValidationError(f"An absence can last at most {MAX_ABSENCE_DAYS} days")
        self.check_from_to(attrs, "start_time", "end_time")
        return attrs
