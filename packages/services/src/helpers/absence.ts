/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type {
  TAbsence,
  TAbsencePayload,
  TAbsenceTime,
  TClockTime,
  TPlainDate,
  TWorkCalendar,
  TWorkingTime,
} from "@plane/types";
// local imports
import { getDatesInRange, getDayDifference } from "./planning";
import { getDailyWorkingHours, getWorkingHoursBetween, isWorkedDate } from "./work-calendar";

export const MAX_ABSENCE_DAYS = 366;

/** `morning` and `afternoon` are only shortcuts for the times before and after lunch. */
export type TAbsenceKind = "whole_day" | "morning" | "afternoon" | "custom";

export type TAbsenceTimeSpan = { start: TClockTime; end: TClockTime };

/** What the form of an absence holds. */
export type TAbsenceDraft = {
  kind: TAbsenceKind;
  startDate: TPlainDate;
  endDate: TPlainDate;
  /** Only used by the kind `custom`. */
  startTime: TClockTime;
  endTime: TClockTime;
};

/** The times before and after lunch. Without lunch, a day has no halves. */
export const getHalfDays = (
  workingTime: TWorkingTime
): { morning: TAbsenceTimeSpan | null; afternoon: TAbsenceTimeSpan | null } => {
  const { day_start, day_end, lunch_start, lunch_end } = workingTime;
  if (!lunch_start || !lunch_end) return { morning: null, afternoon: null };
  return {
    morning: day_start < lunch_start ? { start: day_start, end: lunch_start } : null,
    afternoon: lunch_end < day_end ? { start: lunch_end, end: day_end } : null,
  };
};

export const getAbsenceKind = (
  absence: Pick<TAbsenceTime, "start_time" | "end_time">,
  workingTime: TWorkingTime
): TAbsenceKind => {
  const { start_time: start, end_time: end } = absence;
  if (!start || !end) return "whole_day";
  const { morning, afternoon } = getHalfDays(workingTime);
  if (morning?.start === start && morning.end === end) return "morning";
  if (afternoon?.start === start && afternoon.end === end) return "afternoon";
  return "custom";
};

/** The dates and times that a draft stands for. */
export const getAbsenceTime = (draft: TAbsenceDraft, workingTime: TWorkingTime): TAbsenceTime => {
  const dates = { start_date: draft.startDate, end_date: draft.endDate };
  if (draft.kind === "whole_day") return { ...dates, start_time: null, end_time: null };
  if (draft.kind === "custom") return { ...dates, start_time: draft.startTime, end_time: draft.endTime };
  const half = getHalfDays(workingTime)[draft.kind];
  // the halves are gone when somebody removed the lunch break meanwhile
  return { ...dates, start_time: half?.start ?? draft.startTime, end_time: half?.end ?? draft.endTime };
};

/** What the server gets. The person is only named for a new absence, since it never changes. */
export const getAbsencePayload = (
  draft: TAbsenceDraft,
  workingTime: TWorkingTime,
  memberId?: string
): TAbsencePayload => ({ ...getAbsenceTime(draft, workingTime), ...(memberId && { member_id: memberId }) });

export const isSameAbsenceTime = (a: TAbsenceTime, b: TAbsenceTime): boolean =>
  a.start_date === b.start_date &&
  a.end_date === b.end_date &&
  a.start_time === b.start_time &&
  a.end_time === b.end_time;

export type TAbsenceProblem = "range_missing" | "range_too_long" | "time_invalid";

/** What keeps an absence from being saved. */
export const getAbsenceProblems = (absence: TAbsenceTime): TAbsenceProblem[] => {
  const { start_date, end_date, start_time, end_time } = absence;
  const problems: TAbsenceProblem[] = [];
  if (!start_date || !end_date || start_date > end_date) problems.push("range_missing");
  else if (getDayDifference(start_date, end_date) + 1 > MAX_ABSENCE_DAYS) problems.push("range_too_long");
  if (start_time && end_time && start_time >= end_time) problems.push("time_invalid");
  return problems;
};

/** The working hours that an absence takes: only working days and working time, without lunch. */
export const getAbsenceHours = (absence: TAbsenceTime, calendar: TWorkCalendar): number => {
  const { start_date, end_date, start_time, end_time } = absence;
  const perDay =
    start_time && end_time ? getWorkingHoursBetween(calendar, start_time, end_time) : getDailyWorkingHours(calendar);
  return getDatesInRange(start_date, end_date).filter((date) => isWorkedDate(calendar, date)).length * perDay;
};

/** Moves the other end along, so that the first day is never after the last one. */
export const setAbsenceDate = (
  draft: TAbsenceDraft,
  end: "startDate" | "endDate",
  date: TPlainDate
): Pick<TAbsenceDraft, "startDate" | "endDate"> => {
  if (end === "endDate") return { startDate: date < draft.startDate ? date : draft.startDate, endDate: date };
  // a single day stays a single day
  const isOneDay = draft.startDate === draft.endDate;
  return { startDate: date, endDate: isOneDay || draft.endDate < date ? date : draft.endDate };
};

/** By time, whole days before parts of the same day. */
export const sortAbsences = <T extends TAbsenceTime>(absences: T[]): T[] =>
  absences.toSorted(
    (a, b) =>
      a.start_date.localeCompare(b.start_date) ||
      (a.start_time ?? "").localeCompare(b.start_time ?? "") ||
      a.end_date.localeCompare(b.end_date)
  );

/** Those that are not over yet, the next one first. */
export const getUpcomingAbsences = (absences: TAbsence[], today: TPlainDate): TAbsence[] =>
  sortAbsences(absences.filter((absence) => absence.end_date >= today));
