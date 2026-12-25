/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type {
  TCalendarDay,
  TCalendarImport,
  TCalendarImportDay,
  TClockTime,
  TPlainDate,
  TWorkCalendar,
  TWorkingTime,
} from "@plane/types";
// local imports
import { getIsoWeekday } from "./planning";

const MINUTES_PER_STEP = 30;

export const MAX_CALENDAR_FILE_BYTES = 1024 * 1024;
export const MAX_CALENDAR_DAY_NAME_LENGTH = 255;

/** What the server uses for a workspace that never changed it. */
export const DEFAULT_WORKING_TIME: TWorkingTime = {
  weekdays: [1, 2, 3, 4, 5],
  day_start: "09:00",
  day_end: "18:00",
  lunch_start: "12:00",
  lunch_end: "13:00",
};

/** Minutes since midnight. */
export const getClockMinutes = (time: TClockTime): number => {
  const [hours, minutes] = time.split(":").map(Number);
  return hours * 60 + minutes;
};

/** Every half hour of a day, together with other times that are already in use. */
export const getClockTimeOptions = (...used: (TClockTime | null)[]): TClockTime[] => {
  const steps = Array.from({ length: (24 * 60) / MINUTES_PER_STEP }, (_, index) => {
    const minutes = index * MINUTES_PER_STEP;
    return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
  });
  return [...new Set([...steps, ...used.filter((time) => time !== null)])].toSorted();
};

/** The minutes that two stretches of time have in common. */
const getOverlap = (fromA: TClockTime, toA: TClockTime, fromB: TClockTime, toB: TClockTime): number =>
  Math.max(
    0,
    Math.min(getClockMinutes(toA), getClockMinutes(toB)) - Math.max(getClockMinutes(fromA), getClockMinutes(fromB))
  );

/** The working hours between two times of a day: only what lies in the working time, without lunch. */
export const getWorkingHoursBetween = (workingTime: TWorkingTime, from: TClockTime, to: TClockTime): number => {
  const { day_start, day_end, lunch_start, lunch_end } = workingTime;
  const minutes = getOverlap(from, to, day_start, day_end);
  const lunch = lunch_start && lunch_end ? getOverlap(from, to, lunch_start, lunch_end) : 0;
  return Math.max(0, minutes - lunch) / 60;
};

export const getDailyWorkingHours = (workingTime: TWorkingTime): number =>
  getWorkingHoursBetween(workingTime, workingTime.day_start, workingTime.day_end);

export type TWorkingTimeProblem = "weekdays_missing" | "end_before_start" | "lunch_invalid" | "no_hours";

/** What keeps the working time from being saved. */
export const getWorkingTimeProblems = (workingTime: TWorkingTime): TWorkingTimeProblem[] => {
  const { weekdays, day_start, day_end, lunch_start, lunch_end } = workingTime;
  const problems: TWorkingTimeProblem[] = [];
  if (weekdays.length === 0) problems.push("weekdays_missing");
  // times of this form also sort by time
  if (day_start >= day_end) return [...problems, "end_before_start"];
  if (lunch_start && lunch_end && !(day_start <= lunch_start && lunch_start < lunch_end && lunch_end <= day_end))
    return [...problems, "lunch_invalid"];
  if (getDailyWorkingHours(workingTime) === 0) problems.push("no_hours");
  return problems;
};

export const isSameWorkingTime = (a: TWorkingTime, b: TWorkingTime): boolean =>
  a.weekdays.join() === b.weekdays.join() &&
  a.day_start === b.day_start &&
  a.day_end === b.day_end &&
  a.lunch_start === b.lunch_start &&
  a.lunch_end === b.lunch_end;

/** Only what the server stores, without the special days. */
export const getWorkingTime = (calendar: TWorkingTime): TWorkingTime => ({
  weekdays: calendar.weekdays,
  day_start: calendar.day_start,
  day_end: calendar.day_end,
  lunch_start: calendar.lunch_start,
  lunch_end: calendar.lunch_end,
});

/** Whether a date is worked. A special day wins over the weekly working days. */
export const isWorkedDate = (
  calendar: Pick<TWorkCalendar, "weekdays"> & { days: Pick<TCalendarDay, "date" | "kind">[] },
  date: TPlainDate
): boolean => {
  const special = calendar.days.find((day) => day.date === date);
  return special ? special.kind === "working" : calendar.weekdays.includes(getIsoWeekday(date));
};

export const sortCalendarDays = <T extends Pick<TCalendarDay, "date">>(days: T[]): T[] =>
  days.toSorted((a, b) => a.date.localeCompare(b.date));

export const getYearRange = (year: number): { from: TPlainDate; to: TPlainDate } => ({
  from: `${year}-01-01`,
  to: `${year}-12-31`,
});

/** The days of an import by what happens to them, each group by date. */
export const groupImportDays = (
  days: TCalendarImport["days"]
): Record<TCalendarImportDay["change"], TCalendarImportDay[]> => {
  const sorted = sortCalendarDays(days);
  return {
    new: sorted.filter(({ change }) => change === "new"),
    changed: sorted.filter(({ change }) => change === "changed"),
    same: sorted.filter(({ change }) => change === "same"),
  };
};

/** The first day that an import adds or changes. */
export const getFirstImportedDate = (days: TCalendarImport["days"]): TPlainDate | undefined =>
  sortCalendarDays(days.filter(({ change }) => change !== "same"))[0]?.date;

export type TCalendarFileProblem = "type" | "size" | "unreadable";

/** What the server says about a file as a whole, `null` when it is something else. */
export const getCalendarImportProblem = (error: unknown): TCalendarFileProblem | "too_many_days" | null => {
  const code = (error as { code?: unknown } | undefined | null)?.code;
  if (code === "FILE_TOO_LARGE") return "size";
  if (code === "TOO_MANY_DAYS") return "too_many_days";
  return code === "UNREADABLE_FILE" ? "unreadable" : null;
};

/** Why a chosen file cannot be read, before it is sent. */
export const getCalendarFileProblem = (file: { name: string; size: number }): TCalendarFileProblem | null => {
  if (!/\.(ics|csv)$/i.test(file.name)) return "type";
  return file.size > MAX_CALENDAR_FILE_BYTES ? "size" : null;
};
