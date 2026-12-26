/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import {
  getBookingChanges,
  getBookingProblems,
  getDefaultWeekdays,
  getScheduleProblems,
  getSkippedDays,
  isBookedOn,
  isOnlyAbsence,
  isScheduleChanged,
  isTitleOfRole,
  isWithoutWorkingDay,
  getDatesInRange,
} from "@plane/services";
import type {
  TBookingConfirmation,
  TBookingConflictDay,
  TBookingSchedule,
  TIsoWeekday,
  TPlainDate,
  TPlanningCalendar,
  TPlanningColumn,
  TResourceBooking,
  TResourceBookingPayload,
} from "@plane/types";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import useDebounce from "@/hooks/use-debounce";
import {
  getBookingConflict,
  getDaysOff,
  getPlanningErrorMessage,
  isTooManyHours,
  planningService,
  useBookingAvailability,
  usePlannedWork,
  useRefreshPlanning,
} from "@/hooks/use-planning";
import { useWorkCalendar } from "@/hooks/use-work-calendar";
// local imports
import { useBookingUndo } from "./use-booking-undo";

/** What the booking dialog is opened for. */
export type TBookingTarget =
  | {
      mode: "create";
      projectId: string | null;
      memberId: string | null;
      range: TPlanningColumn;
      calendar: TPlanningCalendar;
    }
  /** `assign` only asks for the person. */
  | { mode: "edit" | "assign"; booking: TResourceBooking };

type TDraft = {
  projectId: string | null;
  memberId: string | null;
  title: string;
  startDate: TPlainDate;
  endDate: TPlainDate;
  weekdays: TIsoWeekday[];
  // as typed, so that a number can be incomplete in between
  hours: string;
  isOvertime: boolean;
  note: string;
  count: string;
};

/** Why a booking cannot simply be saved, and what the user can agree to. */
type TObstacle =
  /** None of the days is worked. The booking can become overtime. */
  | { type: "days_off"; daysOff: { date: TPlainDate; name: string }[] }
  /** Too many hours, or too many only because the person is away, which everybody may accept. */
  | { type: "limit" | "absence"; conflicts: TBookingConflictDay[]; conflict_count: number };

export type TBookingAnswer = "overtime" | "absence" | "force";

const MAX_DAYS_OFF = 31;

const getInitialDraft = (target: TBookingTarget): TDraft => {
  if (target.mode === "create")
    return {
      projectId: target.projectId,
      memberId: target.memberId,
      title: "",
      startDate: target.range.from,
      endDate: target.range.to,
      weekdays: getDefaultWeekdays(target.range, target.calendar),
      // a whole day, in the steps that can be planned
      hours: String(Math.floor(target.calendar.daily_hours * 4) / 4),
      isOvertime: false,
      note: "",
      count: "1",
    };
  const { booking } = target;
  return {
    projectId: booking.project_id,
    memberId: booking.member_id,
    title: booking.title,
    startDate: booking.start_date,
    endDate: booking.end_date,
    weekdays: booking.weekdays,
    hours: String(booking.hours_per_day),
    isOvertime: booking.is_overtime,
    note: booking.note,
    count: "1",
  };
};

const parseNumber = (value: string) => (value.trim() ? Number(value) : Number.NaN);

type Params = {
  workspaceSlug: string;
  target: TBookingTarget;
  onClose: () => void;
};

/** State of the dialog that plans hours, with a live answer to who has time for them. */
export const useBookingForm = (params: Params) => {
  const { workspaceSlug, target, onClose } = params;
  const booking = target.mode === "create" ? null : target.booking;
  // states
  const [draft, setDraft] = useState<TDraft>(() => getInitialDraft(target));
  const [refused, setRefused] = useState<{ key: string; obstacle: TObstacle } | null>(null);
  const [isAttempted, setIsAttempted] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { hasRight } = useUserPermissions();
  // hooks
  const refreshPlanning = useRefreshPlanning(workspaceSlug);
  const announce = useBookingUndo(workspaceSlug);
  // derived values
  const schedule: TBookingSchedule = {
    start_date: draft.startDate,
    end_date: draft.endDate,
    weekdays: draft.weekdays,
    hours_per_day: parseNumber(draft.hours),
  };
  const payload: TResourceBookingPayload = {
    ...schedule,
    is_overtime: draft.isOvertime,
    member_id: draft.memberId,
    title: draft.title.trim(),
    note: draft.note.trim(),
  };
  const problems = getBookingProblems({ ...payload, count: parseNumber(draft.count) });
  const isScheduleValid = getScheduleProblems(schedule).length === 0;
  const changes = booking ? getBookingChanges(booking, payload) : null;
  // a new title or note never takes more time, so it can be saved whatever else is planned
  const isTimeChecked = !changes || isScheduleChanged(changes);

  // who has time, asked for once the user stops typing
  const scheduleKey = JSON.stringify([draft.projectId, schedule]);
  const debouncedKey = useDebounce(scheduleKey, 300);
  const isSettled = scheduleKey === debouncedKey;
  const [askedProjectId, askedSchedule] = JSON.parse(debouncedKey) as [string | null, TBookingSchedule];
  const isAskable = getScheduleProblems(askedSchedule).length === 0;
  const {
    data: people,
    error: peopleError,
    isLoading,
  } = useBookingAvailability(workspaceSlug, askedProjectId, isAskable ? askedSchedule : null, booking?.id);
  const isChecking = isScheduleValid && Boolean(draft.projectId) && (!isSettled || isLoading);
  const isKnown = isSettled && !isLoading && people !== undefined;
  const selected = people?.find((person) => person.member_id === draft.memberId);
  const answerKey = `${scheduleKey}${draft.memberId}${draft.isOvertime}`;

  // an open position is for a system engineer when it is called so, or without a title when such work waits then
  const { data: openWork } = usePlannedWork(
    workspaceSlug,
    target.mode === "assign" && !target.booking.title ? target.booking.project_id : null,
    { from: schedule.start_date, to: schedule.end_date }
  );
  const isForSystemEngineer =
    target.mode === "assign" &&
    (isTitleOfRole(target.booking.title, t("project_role_details.system_engineer.title")) ||
      (openWork?.items ?? []).some((item) => !item.member_id && item.wanted_role === "system_engineer"));

  // which of the days are worked
  const { data: loadedCalendar, isLoading: isCalendarLoading } = useWorkCalendar(
    isAskable ? workspaceSlug : undefined,
    { from: askedSchedule.start_date, to: askedSchedule.end_date }
  );
  const calendar = isSettled && isAskable && !isCalendarLoading ? loadedCalendar : undefined;

  const getObstacle = (): TObstacle | null => {
    if (!isTimeChecked || draft.isOvertime) return null;
    if (refused?.key === answerKey) return refused.obstacle;
    if (calendar && isWithoutWorkingDay(payload, calendar)) {
      const names = new Map(calendar.days.map(({ date, name }) => [date, name]));
      const dates = getDatesInRange(schedule.start_date, schedule.end_date).filter((date) =>
        isBookedOn(schedule, date)
      );
      return {
        type: "days_off",
        daysOff: dates.slice(0, MAX_DAYS_OFF).map((date) => ({ date, name: names.get(date) ?? "" })),
      };
    }
    if (draft.memberId === null || !isKnown || !selected || selected.is_available) return null;
    const { conflicts, conflict_count } = selected;
    return { type: isOnlyAbsence(conflicts) ? "absence" : "limit", conflicts, conflict_count };
  };
  const obstacle = getObstacle();
  /** Whether the list of people already explains the conflict, day by day. */
  const isConflictListed = isKnown && selected !== undefined && !selected.is_available;
  /** Not (or no longer) in the project, so nothing can be planned for the person there. */
  const isStranger = draft.memberId !== null && isTimeChecked && isKnown && !selected;
  const isComplete = Boolean(draft.projectId) && problems.length === 0;
  const hasChanges = !changes || Object.keys(changes).length > 0;

  const update = (data: Partial<TDraft>) => setDraft((current) => ({ ...current, ...data }));

  /** Saves and tells what was done, in the words that taking it back needs. */
  const save = async (values: TResourceBookingPayload, confirmation: TBookingConfirmation) => {
    if (booking) {
      const saved = getBookingChanges(booking, values);
      await planningService.updateBooking(workspaceSlug, booking.project_id, booking.id, { ...saved, ...confirmation });
      announce({ type: "changed", booking, changes: saved });
      return;
    }
    if (!draft.projectId) return;
    const bookings = await planningService.createBookings(workspaceSlug, draft.projectId, {
      ...values,
      ...(draft.memberId === null && { count: parseNumber(draft.count) }),
      ...confirmation,
    });
    announce({ type: "created", bookings });
  };

  /** Without an answer, nothing is saved that the user would have to agree to. */
  const submit = async (answer?: TBookingAnswer) => {
    setIsAttempted(true);
    if (!isComplete || !hasChanges || isStranger || isSubmitting || (obstacle && !answer)) return;
    // what was agreed to stays in the form, also when saving fails
    if (answer === "overtime") update({ isOvertime: true });
    setIsSubmitting(true);
    try {
      await save(answer === "overtime" ? { ...payload, is_overtime: true } : payload, {
        ...(answer === "force" && { force: true }),
        // whoever books over the limit has also seen the days on which the person is away
        ...((answer === "force" || answer === "absence") && { accept_absence: true }),
      });
      void refreshPlanning();
      onClose();
    } catch (error) {
      const conflict = getBookingConflict(error);
      const daysOff = getDaysOff(error);
      if (conflict || daysOff) {
        // somebody else was faster than the list of people, or changed the calendar
        setRefused({
          key: answerKey,
          obstacle: conflict
            ? {
                type: conflict.code === "BOOKING_ABSENCE" ? "absence" : "limit",
                conflicts: conflict.conflicts,
                conflict_count: conflict.conflict_count,
              }
            : { type: "days_off", daysOff: daysOff ?? [] },
        });
        void refreshPlanning();
      } else
        setToast({
          type: "error",
          title: t("planning.toast.save_error"),
          message: isTooManyHours(error)
            ? t("planning.form.too_many_hours")
            : (getPlanningErrorMessage(error) ?? t("something_went_wrong_please_try_again")),
        });
    } finally {
      setIsSubmitting(false);
    }
  };

  return {
    workspaceSlug,
    mode: target.mode,
    booking,
    draft,
    payload,
    changes,
    update,
    problems,
    /** Whether to point out what is missing, which would be rude before the first attempt to save. */
    isAttempted,
    isScheduleValid,
    people,
    /** Then those who can be one come first. */
    isForSystemEngineer,
    peopleError,
    isChecking,
    calendar,
    /** Days that the schedule seems to have, but that do not count. */
    skipped: isScheduleValid && calendar ? getSkippedDays(payload, calendar) : null,
    obstacle,
    /** Whether the hours of the people matter: neither overtime nor days off take any of them. */
    isTimeCompared: !draft.isOvertime && obstacle?.type !== "days_off",
    isConflictListed,
    isStranger,
    isSubmitting,
    canSubmit: hasChanges && !obstacle && !isStranger && !(target.mode === "assign" && draft.memberId === null),
    canForce: obstacle?.type === "limit" && hasRight(workspaceSlug, "bookings.manage"),
    submit,
  };
};

export type TBookingForm = ReturnType<typeof useBookingForm>;
