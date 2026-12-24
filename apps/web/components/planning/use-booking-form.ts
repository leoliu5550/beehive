/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import {
  getBookingChanges,
  getBookingProblems,
  getDefaultWeekdays,
  getScheduleProblems,
  isScheduleChanged,
} from "@plane/services";
import type {
  TBookingConflictDay,
  TBookingSchedule,
  TIsoWeekday,
  TPlainDate,
  TPlanningColumn,
  TResourceBooking,
} from "@plane/types";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import useDebounce from "@/hooks/use-debounce";
import {
  getBookingConflict,
  getPlanningErrorMessage,
  planningService,
  useBookingAvailability,
  useRefreshPlanning,
} from "@/hooks/use-planning";

/** What the booking dialog is opened for. */
export type TBookingTarget =
  | { mode: "create"; projectId: string | null; memberId: string | null; range: TPlanningColumn }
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
  note: string;
  count: string;
};

type TConflict = { conflicts: TBookingConflictDay[]; conflict_count: number };

const getInitialDraft = (target: TBookingTarget): TDraft => {
  if (target.mode === "create")
    return {
      projectId: target.projectId,
      memberId: target.memberId,
      title: "",
      startDate: target.range.from,
      endDate: target.range.to,
      weekdays: getDefaultWeekdays(target.range),
      hours: "8",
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
  const [refused, setRefused] = useState<(TConflict & { key: string }) | null>(null);
  const [isAttempted, setIsAttempted] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  // hooks
  const refreshPlanning = useRefreshPlanning(workspaceSlug);
  // derived values
  const isWorkspaceAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  const schedule: TBookingSchedule = {
    start_date: draft.startDate,
    end_date: draft.endDate,
    weekdays: draft.weekdays,
    hours_per_day: parseNumber(draft.hours),
  };
  const payload = { ...schedule, member_id: draft.memberId, title: draft.title.trim(), note: draft.note.trim() };
  const problems = getBookingProblems({ ...payload, count: parseNumber(draft.count) });
  const isScheduleValid = getScheduleProblems(schedule).length === 0;
  const changes = booking ? getBookingChanges(booking, payload) : null;
  // a new title or note never takes more time, so it can be saved whatever else is planned
  const isTimeChecked = draft.memberId !== null && (!changes || isScheduleChanged(changes));

  // who has time, asked for once the user stops typing
  const scheduleKey = JSON.stringify([draft.projectId, schedule]);
  const debouncedKey = useDebounce(scheduleKey, 300);
  const isSettled = scheduleKey === debouncedKey;
  const [askedProjectId, askedSchedule] = JSON.parse(debouncedKey) as [string | null, TBookingSchedule];
  const {
    data: people,
    error: peopleError,
    isLoading,
  } = useBookingAvailability(
    workspaceSlug,
    askedProjectId,
    getScheduleProblems(askedSchedule).length === 0 ? askedSchedule : null,
    booking?.id
  );
  const isChecking = isScheduleValid && Boolean(draft.projectId) && (!isSettled || isLoading);
  const isKnown = isSettled && !isLoading && people !== undefined;
  const selected = people?.find((person) => person.member_id === draft.memberId);
  const refusedKey = `${scheduleKey}${draft.memberId}`;

  const getConflict = (): TConflict | null => {
    if (!isTimeChecked) return null;
    if (refused?.key === refusedKey) return refused;
    return isKnown && selected && !selected.is_available ? selected : null;
  };
  const conflict = getConflict();
  /** Whether the list of people already explains the conflict, day by day. */
  const isConflictListed = isKnown && selected !== undefined && !selected.is_available;
  /** Not (or no longer) in the project, so nothing can be planned for the person there. */
  const isStranger = isTimeChecked && isKnown && !selected;
  const isComplete = Boolean(draft.projectId) && problems.length === 0;
  const hasChanges = !changes || Object.keys(changes).length > 0;

  const update = (data: Partial<TDraft>) => setDraft((current) => ({ ...current, ...data }));

  const save = async (force: boolean) => {
    if (!draft.projectId) return;
    if (booking) {
      await planningService.updateBooking(workspaceSlug, booking.project_id, booking.id, {
        ...changes,
        ...(force && { force }),
      });
      return;
    }
    await planningService.createBookings(workspaceSlug, draft.projectId, {
      ...payload,
      ...(draft.memberId === null && { count: parseNumber(draft.count) }),
      ...(force && { force }),
    });
  };

  const submit = async (force = false) => {
    setIsAttempted(true);
    if (!isComplete || !hasChanges || isStranger || isSubmitting || (conflict && !force)) return;
    setIsSubmitting(true);
    try {
      await save(force);
      setToast({ type: "success", title: t("planning.toast.saved") });
      void refreshPlanning();
      onClose();
    } catch (error) {
      const found = getBookingConflict(error);
      if (found) {
        // somebody else was faster than the list of people
        setRefused({ key: refusedKey, conflicts: found.conflicts, conflict_count: found.conflict_count });
        void refreshPlanning();
      } else
        setToast({
          type: "error",
          title: t("planning.toast.save_error"),
          message: getPlanningErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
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
    update,
    problems,
    /** Whether to point out what is missing, which would be rude before the first attempt to save. */
    isAttempted,
    isScheduleValid,
    people,
    peopleError,
    isChecking,
    conflict,
    isConflictListed,
    isStranger,
    isWorkspaceAdmin,
    isSubmitting,
    canSubmit: hasChanges && !conflict && !isStranger && !(target.mode === "assign" && draft.memberId === null),
    canForce: Boolean(conflict) && isWorkspaceAdmin,
    submit,
  };
};

export type TBookingForm = ReturnType<typeof useBookingForm>;
