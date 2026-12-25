# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

# Django imports
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

# Third party imports
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, Right, allow_permission, has_right, project_role
from plane.app.serializers import (
    BookingConfirmationSerializer,
    BookingPatternSerializer,
    ResourceBookingSerializer,
    ResourceBookingWriteSerializer,
)
from plane.db.models import Project, ProjectMember, ResourceBooking, WorkspaceMember
from plane.utils.resource_planning import (
    MAX_CONFLICT_DAYS,
    availability,
    bookings,
    days_in_range,
    in_range,
    is_more_than_a_day,
    open_bookings,
    taken_bookings,
)
from plane.utils.work_calendar import (
    HOURS_OF_A_DAY,
    ZERO,
    Calendar,
    absences_by_member,
    load_calendar,
    matching_days,
    week_of_workspace,
)
from ..base import BaseAPIView

MAX_OVERVIEW_DAYS = 93
# How long a deleted booking can be taken back
RESTORE_FOR = timedelta(hours=1)
# Changing any of these can take time that is not free
TIME_FIELDS = ("member_id", "start_date", "end_date", "weekdays", "hours_per_day", "is_overtime")


def invalid(error, code="INVALID"):
    return ValidationError({"code": code, "error": error})


def validated(serializer):
    if not serializer.is_valid():
        field, messages = next(iter(serializer.errors.items()))
        # An error in a list is under its index
        message = next(iter(messages.values())) if isinstance(messages, dict) else messages
        message = str(message[0])
        raise invalid(message if field == "non_field_errors" else f"{field}: {message}")
    return serializer.validated_data


def query_value(request, name, field):
    value = request.query_params.get(name)
    if not value:
        return None
    try:
        return field.run_validation(value)
    except ValidationError as e:
        raise invalid(f"{name}: {e.detail[0]}")


def query_range(request):
    start = query_value(request, "from", serializers.DateField())
    end = query_value(request, "to", serializers.DateField())
    if start and end and end < start:
        raise invalid("to is before from")
    return start, end


class ProjectBookingBaseEndpoint(BaseAPIView):
    """Bookings of one project, for its members and for who plans in all projects of the workspace"""

    def check_access(self, request, slug, project_id, write=False):
        """Returns the project and whether the user plans in every project, also over the limit"""
        may_manage = has_right(request.user, slug, Right.BOOKINGS_MANAGE)
        if not may_manage:
            role = project_role(request.user, slug, project_id)
            if role is None or role < (ROLE.ADMIN.value if write else ROLE.MEMBER.value):
                raise PermissionDenied({"error": "You don't have the required permissions."})
        return Project.objects.get(pk=project_id, workspace__slug=slug), may_manage

    def answer(self, slug, ids):
        return ResourceBookingSerializer(bookings(slug).filter(id__in=ids), many=True).data

    def check_time(self, project, slug, may_manage, pattern, force=False, accept_absence=False, exclude=None):
        """Whether the booking is saved over the limit, and the answer that refuses it if so.

        pattern has the TIME_FIELDS. Call it in the transaction that saves the
        booking: it locks the person, so that nobody else can book them or
        change when they are away until then.
        """
        start, end, is_overtime = pattern["start_date"], pattern["end_date"], pattern["is_overtime"]
        calendar = load_calendar(slug, start, end)
        if not calendar.counted_days(start, end, pattern["weekdays"], is_overtime):
            days_off = matching_days(start, end, pattern["weekdays"])[:MAX_CONFLICT_DAYS]
            return False, Response(
                {
                    "code": "NO_WORKING_DAY",
                    "error": "None of these days is a working day",
                    "days_off": [
                        {"date": day.isoformat(), "name": calendar.days[day].name if day in calendar.days else ""}
                        for day in days_off
                    ],
                },
                status=status.HTTP_409_CONFLICT,
            )
        member_id = pattern["member_id"]
        if member_id is None:
            return False, None
        person = (
            WorkspaceMember.objects.select_for_update()
            .filter(workspace_id=project.workspace_id, member_id=member_id, is_active=True)
            .first()
        )
        # The same answer for everybody who is not in the project, or it would tell who has an account
        if (
            person is None
            or not ProjectMember.objects.filter(
                project=project,
                member_id=member_id,
                is_active=True,
                role__gte=ROLE.MEMBER.value,
                member__is_bot=False,
            ).exists()
        ):
            raise invalid("The person is not a member of the project", code="NOT_PROJECT_MEMBER")

        is_forced = False
        if not is_overtime:
            found = availability(slug, project.id, [member_id], pattern, calendar, exclude=exclude)[member_id]
            is_forced = found["is_over_limit"]
            if is_forced and force and not may_manage:
                raise PermissionDenied({"code": "FORCE_NOT_ALLOWED", "error": "You cannot book over the daily limit"})
            refusal = None
            if is_forced and not force:
                refusal = ("BOOKING_CONFLICT", "The person does not have enough free hours on these days")
            elif not is_forced and not found["is_available"] and not accept_absence:
                refusal = ("BOOKING_ABSENCE", "The person is away on these days")
            if refusal:
                return False, Response(
                    {
                        "code": refusal[0],
                        "error": refusal[1],
                        "daily_limit": float(calendar.daily_hours),
                        "conflicts": found["conflicts"],
                        "conflict_count": found["conflict_count"],
                    },
                    status=status.HTTP_409_CONFLICT,
                )
        if is_more_than_a_day(slug, pattern, calendar, exclude=exclude):
            raise invalid(f"The person would have more than {HOURS_OF_A_DAY} hours on a day", code="TOO_MANY_HOURS")
        return is_forced, None

    def check_not_archived(self, project):
        if project.archived_at:
            raise invalid("The project is archived", code="PROJECT_ARCHIVED")


class ProjectBookingsEndpoint(ProjectBookingBaseEndpoint):
    def get(self, request, slug, project_id):
        self.check_access(request, slug, project_id)
        start, end = query_range(request)
        found = in_range(bookings(slug).filter(project_id=project_id), start, end)
        return Response(ResourceBookingSerializer(found, many=True).data, status=status.HTTP_200_OK)

    def post(self, request, slug, project_id):
        project, may_manage = self.check_access(request, slug, project_id, write=True)
        self.check_not_archived(project)
        values = {
            "member_id": None,
            "is_overtime": False,
            **validated(ResourceBookingWriteSerializer(data=request.data)),
        }
        force, accept_absence, count = values.pop("force"), values.pop("accept_absence"), values.pop("count")
        with transaction.atomic():
            is_forced, refusal = self.check_time(project, slug, may_manage, values, force, accept_absence)
            if refusal:
                return refusal
            created = ResourceBooking.objects.bulk_create(
                ResourceBooking(
                    **values,
                    project=project,
                    workspace_id=project.workspace_id,
                    is_forced=is_forced,
                    created_by=request.user,
                )
                for _ in range(count)
            )
        return Response(self.answer(slug, [booking.id for booking in created]), status=status.HTTP_201_CREATED)


class ProjectBookingEndpoint(ProjectBookingBaseEndpoint):
    def patch(self, request, slug, project_id, pk):
        project, may_manage = self.check_access(request, slug, project_id, write=True)
        self.check_not_archived(project)
        with transaction.atomic():
            # Always the booking before the person, so that two changes cannot wait for each other
            booking = ResourceBooking.objects.select_for_update().get(pk=pk, project=project)
            values = {**validated(ResourceBookingWriteSerializer(booking, data=request.data, partial=True))}
            force, accept_absence = values.pop("force", False), values.pop("accept_absence", False)
            values.pop("count", None)
            changes_time = any(field in values and values[field] != getattr(booking, field) for field in TIME_FIELDS)
            for field, value in values.items():
                setattr(booking, field, value)
            if changes_time:
                pattern = {field: getattr(booking, field) for field in TIME_FIELDS}
                booking.is_forced, refusal = self.check_time(
                    project, slug, may_manage, pattern, force, accept_absence, exclude=booking.id
                )
                if refusal:
                    return refusal
            booking.save()
        return Response(self.answer(slug, [booking.id])[0], status=status.HTTP_200_OK)

    def delete(self, request, slug, project_id, pk):
        project, _ = self.check_access(request, slug, project_id, write=True)
        booking = ResourceBooking.objects.get(pk=pk, project=project)
        # Not delete(): nothing belongs to a booking, and its task would delete it again if it ran after a restore
        booking.deleted_at = timezone.now()
        booking.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectBookingRestoreEndpoint(ProjectBookingBaseEndpoint):
    """Takes back that a booking was deleted, if it could be created again"""

    def post(self, request, slug, project_id, pk):
        project, may_manage = self.check_access(request, slug, project_id, write=True)
        self.check_not_archived(project)
        confirmed = validated(BookingConfirmationSerializer(data=request.data))
        with transaction.atomic():
            booking = ResourceBooking.all_objects.select_for_update().get(
                pk=pk, project=project, deleted_at__gt=timezone.now() - RESTORE_FOR
            )
            pattern = {field: getattr(booking, field) for field in TIME_FIELDS}
            booking.is_forced, refusal = self.check_time(project, slug, may_manage, pattern, **confirmed)
            if refusal:
                return refusal
            booking.deleted_at = None
            booking.save()
        return Response(self.answer(slug, [booking.id])[0], status=status.HTTP_200_OK)


class ProjectBookingAvailabilityEndpoint(ProjectBookingBaseEndpoint):
    """Who in the project has the time for a booking"""

    def get(self, request, slug, project_id):
        project, _ = self.check_access(request, slug, project_id)
        params = request.query_params
        data = {
            "start_date": params.get("from"),
            "end_date": params.get("to"),
            "hours_per_day": params.get("hours_per_day") or Calendar(week_of_workspace(slug)).daily_hours,
        }
        if params.get("weekdays"):
            data["weekdays"] = params["weekdays"].split(",")
        pattern = validated(BookingPatternSerializer(data=data))
        exclude = query_value(request, "exclude", serializers.UUIDField())
        member_ids = list(
            ProjectMember.objects.filter(
                project=project,
                is_active=True,
                role__gte=ROLE.MEMBER.value,
                member__is_bot=False,
                member_id__in=WorkspaceMember.objects.filter(workspace_id=project.workspace_id, is_active=True).values(
                    "member_id"
                ),
            )
            .order_by("member__display_name", "member_id")
            .values_list("member_id", flat=True)
        )
        calendar = load_calendar(slug, pattern["start_date"], pattern["end_date"])
        found = availability(slug, project.id, member_ids, pattern, calendar, exclude=exclude)
        for row in found.values():
            del row["is_over_limit"]
        return Response(
            [{"member_id": str(member_id), **found[member_id]} for member_id in member_ids],
            status=status.HTTP_200_OK,
        )


class WorkspaceBookingOverviewEndpoint(BaseAPIView):
    """People's time, over all projects.

    Everybody's, or that of the people in the projects the viewer leads or is system engineer of. What these do in
    other projects counts towards their hours, but only the project's name is told.
    """

    @staticmethod
    def _projects(user, slug):
        """The projects to tell all about, and whether these are all"""
        projects = Project.objects.filter(workspace__slug=slug, archived_at__isnull=True)
        if has_right(user, slug, Right.TEAM_OVERVIEW):
            return projects, True
        own = projects.filter(
            Exists(
                ProjectMember.objects.filter(
                    Q(role=ROLE.ADMIN.value) | Q(is_system_engineer=True),
                    project_id=OuterRef("id"),
                    member=user,
                    is_active=True,
                )
            )
        )
        if not own.exists():
            raise PermissionDenied({"error": "You don't have the required permissions."})
        return own, False

    @staticmethod
    def _floats(by_project):
        return {project: float(hours) for project, hours in by_project.items()}

    @staticmethod
    def _booking(booking, is_other):
        data = {**ResourceBookingSerializer(booking).data, "is_other": is_other}
        if is_other:
            data.update(title="", note="", is_forced=False, created_by=None, created_at=None, updated_at=None)
        return data

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        shown_projects, sees_all = self._projects(request.user, slug)
        start, end = query_range(request)
        if not start or not end:
            raise invalid("from and to are required")
        if (end - start).days >= MAX_OVERVIEW_DAYS:
            raise invalid(f"The range can be at most {MAX_OVERVIEW_DAYS} days")
        project_id = query_value(request, "project_id", serializers.UUIDField())
        projects = [
            {**project, "is_other": False}
            for project in shown_projects.order_by("name").values("id", "name", "identifier", "logo_props")
        ]
        shown_ids = {project["id"] for project in projects}
        if project_id and project_id not in shown_ids:
            return Response({"error": "The project does not exist"}, status=status.HTTP_404_NOT_FOUND)

        calendar = load_calendar(slug, start, end)
        bookings_of = defaultdict(list)
        # By person, day and project
        hours_of = defaultdict(lambda: defaultdict(lambda: defaultdict(Decimal)))
        overtime_of = defaultdict(lambda: defaultdict(lambda: defaultdict(Decimal)))
        people = WorkspaceMember.objects.filter(
            workspace__slug=slug, is_active=True, role__gte=ROLE.MEMBER.value, member__is_bot=False
        )
        taken = in_range(taken_bookings(slug), start, end)
        if not sees_all:
            people = people.filter(
                member_id__in=ProjectMember.objects.filter(
                    project_id__in=shown_ids, is_active=True, role__gte=ROLE.MEMBER.value
                ).values("member_id")
            )
            taken = taken.filter(member_id__in=people.values("member_id"))
        for booking in taken:
            bookings_of[booking.member_id].append(booking)
            hours = (overtime_of if booking.is_overtime else hours_of)[booking.member_id]
            for day in days_in_range(booking, start, end, calendar):
                hours[day][str(booking.project_id)] += booking.hours_per_day

        if not sees_all:
            others = {booking.project_id for found in bookings_of.values() for booking in found} - shown_ids
            projects += [
                {"id": other_id, "name": name, "identifier": "", "logo_props": {}, "is_other": True}
                for other_id, name in Project.objects.filter(id__in=others).order_by("name").values_list("id", "name")
            ]

        open_positions = in_range(open_bookings(slug), start, end)
        if not sees_all:
            open_positions = open_positions.filter(project_id__in=shown_ids)
        if project_id:
            open_positions = open_positions.filter(project_id=project_id)

        daily_hours = calendar.daily_hours
        capacity = daily_hours * len(calendar.working_days(start, end))
        absences_of = absences_by_member(slug, start, end, people.values("member_id"))
        members = []
        for member_id in people.order_by("member__display_name", "member_id").values_list("member_id", flat=True):
            days, overtime = hours_of[member_id], overtime_of[member_id]
            if project_id and not any(
                str(project_id) in by_project for by_project in (*days.values(), *overtime.values())
            ):
                continue
            absent = calendar.absent_hours(absences_of[member_id], start, end)
            overtime_hours = {day: sum(by_project.values()) for day, by_project in overtime.items()}
            members.append(
                {
                    "member_id": str(member_id),
                    "bookings": [
                        self._booking(booking, booking.project_id not in shown_ids)
                        for booking in bookings_of[member_id]
                    ],
                    "days": {
                        day.isoformat(): {
                            "hours": float(sum(days.get(day, {}).values())),
                            "by_project": self._floats(days.get(day, {})),
                            "overtime_by_project": self._floats(overtime.get(day, {})),
                        }
                        for day in sorted({*days, *overtime})
                    },
                    "time": {
                        day.isoformat(): {
                            "available_hours": float(
                                daily_hours - absent.get(day, ZERO) if calendar.is_working(day) else ZERO
                            ),
                            "absent_hours": float(absent.get(day, ZERO)),
                            "overtime_hours": float(overtime_hours.get(day, ZERO)),
                        }
                        for day in sorted({*absent, *overtime_hours})
                    },
                    "total_hours": float(sum(sum(by_project.values()) for by_project in days.values())),
                    "overtime_hours": float(sum(overtime_hours.values())),
                    "capacity_hours": float(capacity - sum(absent.values())),
                }
            )
        return Response(
            {
                "scope": "all" if sees_all else "joined",
                "daily_limit": float(daily_hours),
                "calendar": {
                    "daily_hours": float(daily_hours),
                    "weekdays": calendar.weekdays,
                    "days": [
                        {"date": day.date.isoformat(), "kind": day.kind, "name": day.name}
                        for day in calendar.days.values()
                    ],
                },
                "projects": projects,
                "members": members,
                "open_positions": [self._booking(booking, False) for booking in open_positions],
            },
            status=status.HTTP_200_OK,
        )


class WorkspaceMyBookingsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        start, end = query_range(request)
        own = in_range(taken_bookings(slug), start, end).filter(member=request.user).select_related("project")
        return Response(
            [
                {
                    "project_id": str(booking.project_id),
                    "project_name": booking.project.name,
                    "title": booking.title,
                    "start_date": booking.start_date.isoformat(),
                    "end_date": booking.end_date.isoformat(),
                    "weekdays": booking.weekdays,
                    "hours_per_day": float(booking.hours_per_day),
                    "is_overtime": booking.is_overtime,
                }
                for booking in own
            ],
            status=status.HTTP_200_OK,
        )
