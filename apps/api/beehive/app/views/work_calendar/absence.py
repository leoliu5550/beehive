# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

# Module imports
from beehive.app.permissions import ROLE, allow_permission, people_whose_absences
from beehive.app.serializers import AbsenceWriteSerializer
from beehive.db.models import Absence, WorkspaceMember
from beehive.utils.resource_planning import absence_collisions
from beehive.utils.work_calendar import absences, format_time, load_calendar
from ..base import BaseAPIView
from ..resource_booking.base import invalid, query_range, query_value, validated


def absence_data(absence, calendar):
    """Only for who may change it, so may_change is always true"""
    start, end = absence.start_date, absence.end_date
    return {
        "id": str(absence.id),
        "member_id": str(absence.member_id),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "start_time": format_time(absence.start_time),
        "end_time": format_time(absence.end_time),
        "hours": float(sum(calendar.absent_hours([absence], start, end).values())),
        "may_change": True,
    }


class AbsenceBaseEndpoint(BaseAPIView):
    def lock_person(self, request, slug, member_id):
        """Take turns with whoever books the person or changes when they are away, in a transaction.

        Refuses who may not change that, in the same way if there is no such person. Returns the WorkspaceMember.
        """
        person = people_whose_absences(request.user, slug).filter(member_id=member_id).values("id")
        locked = WorkspaceMember.objects.select_for_update().filter(id__in=person).first()
        if locked is None:
            raise PermissionDenied({"error": "You don't have the required permissions."})
        return locked

    def answer(self, slug, absence, status_code):
        """Call it before the person is unlocked, or a booking could be missing in the collisions"""
        calendar = load_calendar(slug, absence.start_date, absence.end_date)
        return Response(
            {**absence_data(absence, calendar), "collisions": absence_collisions(slug, absence)}, status=status_code
        )


class AbsencesEndpoint(AbsenceBaseEndpoint):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        start, end = query_range(request)
        member_id = query_value(request, "member_id", serializers.UUIDField())
        found = absences(slug, start, end).filter(
            member_id__in=people_whose_absences(request.user, slug).values("member_id")
        )
        if member_id:
            found = found.filter(member_id=member_id)
        found = list(found)
        if not found:
            return Response([], status=status.HTTP_200_OK)
        calendar = load_calendar(
            slug, min(absence.start_date for absence in found), max(absence.end_date for absence in found)
        )
        return Response([absence_data(absence, calendar) for absence in found], status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        values = {"member_id": request.user.id, **validated(AbsenceWriteSerializer(data=request.data))}
        with transaction.atomic():
            person = self.lock_person(request, slug, values["member_id"])
            absence = Absence.objects.create(workspace_id=person.workspace_id, **values)
            return self.answer(slug, absence, status.HTTP_201_CREATED)


class AbsenceEndpoint(AbsenceBaseEndpoint):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, pk):
        with transaction.atomic():
            # Always the absence before the person, as with bookings, so that two changes cannot wait for each other
            absence = Absence.objects.select_for_update().get(pk=pk, workspace__slug=slug)
            self.lock_person(request, slug, absence.member_id)
            values = validated(AbsenceWriteSerializer(absence, data=request.data, partial=True))
            if values.get("member_id", absence.member_id) != absence.member_id:
                raise invalid("An absence cannot be given to somebody else")
            for field, value in values.items():
                setattr(absence, field, value)
            absence.save()
            return self.answer(slug, absence, status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, pk):
        with transaction.atomic():
            absence = Absence.objects.select_for_update().get(pk=pk, workspace__slug=slug)
            self.lock_person(request, slug, absence.member_id)
            absence.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
