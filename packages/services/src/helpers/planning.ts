/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type {
  TBookingSchedule,
  TIsoWeekday,
  TPlainDate,
  TPlanningColumn,
  TPlanningDay,
  TResourceBooking,
  TResourceBookingPayload,
  TResourceBookingUpdatePayload,
} from "@plane/types";

// Dates are calendar dates, kept as `YYYY-MM-DD`. Calculations run in UTC, where every day has 24 hours, so
// neither a time zone nor daylight saving time can move a date. Such strings also sort by date.

const DAY_IN_MS = 24 * 60 * 60 * 1000;

export const ISO_WEEKDAYS: TIsoWeekday[] = [1, 2, 3, 4, 5, 6, 7];
export const WORKING_WEEKDAYS: TIsoWeekday[] = [1, 2, 3, 4, 5];
export const MAX_BOOKING_DAYS = 731;
export const MAX_BOOKING_COUNT = 20;

const toTime = (date: TPlainDate): number => {
  const [year, month, day] = date.split("-").map(Number);
  return Date.UTC(year, month - 1, day);
};

const fromTime = (time: number): TPlainDate => new Date(time).toISOString().slice(0, 10);

/** The calendar date that a clock on the wall shows at this moment. */
export const toPlainDate = (date: Date): TPlainDate =>
  fromTime(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));

/** Midnight of the date where the user is, for components that take a `Date`, such as a calendar. */
export const toLocalDate = (date: TPlainDate): Date => {
  const [year, month, day] = date.split("-").map(Number);
  return new Date(year, month - 1, day);
};

/** Midnight of the date in UTC, for formatting with `timeZone: "UTC"`. */
export const toUtcDate = (date: TPlainDate): Date => new Date(toTime(date));

export const addDays = (date: TPlainDate, count: number): TPlainDate => fromTime(toTime(date) + count * DAY_IN_MS);

/** Days from the first date to the second, negative when the second is earlier. */
export const getDayDifference = (from: TPlainDate, to: TPlainDate): number =>
  Math.round((toTime(to) - toTime(from)) / DAY_IN_MS);

export const getIsoWeekday = (date: TPlainDate): TIsoWeekday => (toUtcDate(date).getUTCDay() || 7) as TIsoWeekday;

/** All dates between both, which are included. */
export const getDatesInRange = (from: TPlainDate, to: TPlainDate): TPlainDate[] =>
  Array.from({ length: Math.max(0, getDayDifference(from, to) + 1) }, (_, index) => addDays(from, index));

/** `weekStartsOn` as in the user's profile: 0 is Sunday. */
export const getStartOfWeek = (date: TPlainDate, weekStartsOn: number): TPlainDate =>
  addDays(date, -((toUtcDate(date).getUTCDay() - weekStartsOn + 7) % 7));

export const getStartOfMonth = (date: TPlainDate): TPlainDate => `${date.slice(0, 7)}-01`;

/** The first day of the month that is `count` months away. */
export const addMonths = (date: TPlainDate, count: number): TPlainDate => {
  const [year, month] = date.split("-").map(Number);
  return fromTime(Date.UTC(year, month - 1 + count, 1));
};

export const getDayColumns = (from: TPlainDate, count: number): TPlanningColumn[] =>
  getDatesInRange(from, addDays(from, count - 1)).map((date) => ({ from: date, to: date }));

/** One column per calendar week. The first and the last are cut off at the ends of the range. */
export const getWeekColumns = (from: TPlainDate, to: TPlainDate, weekStartsOn: number): TPlanningColumn[] => {
  const columns: TPlanningColumn[] = [];
  let start = from;
  while (start <= to) {
    const next = addDays(getStartOfWeek(start, weekStartsOn), 7);
    const end = addDays(next, -1);
    columns.push({ from: start, to: end < to ? end : to });
    start = next;
  }
  return columns;
};

export const getMonthColumns = (from: TPlainDate, count: number): TPlanningColumn[] =>
  Array.from({ length: count }, (_, index) => ({
    from: addMonths(from, index),
    to: addDays(addMonths(from, index + 1), -1),
  }));

export type TTimelineScale = "day" | "week" | "month";

/** The columns of a project's timeline around a date: two weeks, twelve weeks or six months. */
export const getTimelineColumns = (
  scale: TTimelineScale,
  anchor: TPlainDate,
  weekStartsOn: number
): TPlanningColumn[] => {
  if (scale === "month") return getMonthColumns(anchor, 6);
  const start = getStartOfWeek(anchor, weekStartsOn);
  if (scale === "day") return getDayColumns(start, 14);
  return getWeekColumns(start, addDays(start, 12 * 7 - 1), weekStartsOn);
};

/** The date to show the timeline around after going one step back (-1) or forward (1). */
export const shiftTimeline = (scale: TTimelineScale, anchor: TPlainDate, direction: 1 | -1): TPlainDate => {
  if (scale === "month") return addMonths(anchor, 3 * direction);
  return addDays(anchor, (scale === "day" ? 7 : 28) * direction);
};

export type TOverviewScale = "week" | "month";

/** The columns of the overview around a date: the days of its week, or the weeks of its month. */
export const getOverviewColumns = (
  scale: TOverviewScale,
  anchor: TPlainDate,
  weekStartsOn: number
): TPlanningColumn[] =>
  scale === "week"
    ? getDayColumns(getStartOfWeek(anchor, weekStartsOn), 7)
    : getWeekColumns(getStartOfMonth(anchor), addDays(addMonths(anchor, 1), -1), weekStartsOn);

export const shiftOverview = (scale: TOverviewScale, anchor: TPlainDate, direction: 1 | -1): TPlainDate =>
  scale === "week" ? addDays(anchor, 7 * direction) : addMonths(anchor, direction);

type TBookingDays = Pick<TBookingSchedule, "start_date" | "end_date" | "weekdays">;

export const isBookedOn = (booking: TBookingDays, date: TPlainDate): boolean =>
  booking.start_date <= date && date <= booking.end_date && booking.weekdays.includes(getIsoWeekday(date));

/** The part of a booking that lies in a range, `null` when it has none. */
export const clipToRange = (booking: TBookingDays, from: TPlainDate, to: TPlainDate): TPlanningColumn | null => {
  const start = booking.start_date > from ? booking.start_date : from;
  const end = booking.end_date < to ? booking.end_date : to;
  return start <= end ? { from: start, to: end } : null;
};

/** On how many days a booking takes place, optionally within a range only. */
export const countBookedDays = (booking: TBookingDays, from?: TPlainDate, to?: TPlainDate): number => {
  const range = clipToRange(booking, from ?? booking.start_date, to ?? booking.end_date);
  if (!range) return 0;
  const days = getDayDifference(range.from, range.to) + 1;
  // whole weeks have every weekday once, so only the rest is counted day by day
  const rest = getDatesInRange(addDays(range.from, days - (days % 7)), range.to);
  return Math.floor(days / 7) * booking.weekdays.length + rest.filter((date) => isBookedOn(booking, date)).length;
};

export const getBookedHours = (bookings: TBookingSchedule[], from: TPlainDate, to: TPlainDate): number =>
  bookings.reduce((sum, booking) => sum + countBookedDays(booking, from, to) * booking.hours_per_day, 0);

/** Runs of booked days within a range, so that a gap such as a weekend can be shown as one. */
export const getBookedRuns = (booking: TBookingDays, from: TPlainDate, to: TPlainDate): TPlanningColumn[] => {
  const range = clipToRange(booking, from, to);
  if (!range) return [];
  const runs: TPlanningColumn[] = [];
  for (const date of getDatesInRange(range.from, range.to)) {
    if (!isBookedOn(booking, date)) continue;
    const last = runs.at(-1);
    if (last && addDays(last.to, 1) === date) last.to = date;
    else runs.push({ from: date, to: date });
  }
  return runs;
};

/** The run with the most days, the first of them when there are several. It has the most room for text. */
export const getLongestRun = (runs: TPlanningColumn[]): TPlanningColumn | undefined =>
  runs.toSorted((a, b) => getDayDifference(b.from, b.to) - getDayDifference(a.from, a.to))[0];

/** Whether the heading of a day names its month: in the first column, and where a month begins. */
export const hasMonthLabel = (date: TPlainDate, columnIndex: number): boolean =>
  columnIndex === 0 || date === getStartOfMonth(date);

/** Where a stretch of days lies within a range, in percent of its width. */
export const getPosition = (days: TPlanningColumn, range: TPlanningColumn): { left: number; width: number } => {
  const total = getDayDifference(range.from, range.to) + 1;
  return {
    left: (getDayDifference(range.from, days.from) / total) * 100,
    width: ((getDayDifference(days.from, days.to) + 1) / total) * 100,
  };
};

/** Puts bookings that overlap below each other: the line of each booking, and the number of lines. */
export const assignLanes = <T extends TBookingDays>(
  bookings: T[]
): { items: { booking: T; lane: number }[]; laneCount: number } => {
  const laneEnds: TPlainDate[] = [];
  const items = bookings
    .toSorted((a, b) => a.start_date.localeCompare(b.start_date) || b.end_date.localeCompare(a.end_date))
    .map((booking) => {
      const free = laneEnds.findIndex((end) => end < booking.start_date);
      const lane = free === -1 ? laneEnds.length : free;
      laneEnds[lane] = booking.end_date;
      return { booking, lane };
    });
  return { items, laneCount: laneEnds.length };
};

/** Neighbouring weekdays as first and last: Monday to Wednesday and Friday are `[[1, 3], [5, 5]]`. */
export const getWeekdayRuns = (weekdays: TIsoWeekday[]): [first: TIsoWeekday, last: TIsoWeekday][] => {
  const runs: [TIsoWeekday, TIsoWeekday][] = [];
  for (const day of weekdays.toSorted((a, b) => a - b)) {
    const last = runs.at(-1);
    if (last && last[1] + 1 === day) last[1] = day;
    else runs.push([day, day]);
  }
  return runs;
};

/** The hours of several days together, in total and per project. */
export const sumDays = (days: Record<TPlainDate, TPlanningDay>, from: TPlainDate, to: TPlainDate): TPlanningDay => {
  const sum: TPlanningDay = { hours: 0, by_project: {} };
  for (const [date, day] of Object.entries(days)) {
    if (date < from || date > to) continue;
    sum.hours += day.hours;
    for (const [projectId, hours] of Object.entries(day.by_project))
      sum.by_project[projectId] = (sum.by_project[projectId] ?? 0) + hours;
  }
  return sum;
};

export type TLoadStatus = "over" | "full" | "partial" | "free";

export type TLoad = {
  status: TLoadStatus;
  /** Hours that can still be planned from Monday to Friday. */
  freeHours: number;
  /** Days with more hours than a person has. */
  overbookedDates: TPlainDate[];
};

/** How busy a person is. Weekends offer no free hours, but hours planned there count. */
export const getLoad = (
  days: Record<TPlainDate, TPlanningDay>,
  from: TPlainDate,
  to: TPlainDate,
  dailyLimit: number
): TLoad => {
  let hours = 0;
  let freeHours = 0;
  const overbookedDates: TPlainDate[] = [];
  for (const date of getDatesInRange(from, to)) {
    const taken = days[date]?.hours ?? 0;
    hours += taken;
    if (taken > dailyLimit) overbookedDates.push(date);
    if (getIsoWeekday(date) <= 5) freeHours += Math.max(0, dailyLimit - taken);
  }
  const getStatus = (): TLoadStatus => {
    if (overbookedDates.length > 0) return "over";
    if (hours === 0) return "free";
    return freeHours === 0 ? "full" : "partial";
  };
  return { status: getStatus(), freeHours, overbookedDates };
};

/** The share of each project in whole percent, largest first. They add up to 100. */
export const getProjectShares = (
  byProject: Record<string, number>
): { projectId: string; hours: number; percent: number }[] => {
  const entries = Object.entries(byProject).filter(([, hours]) => hours > 0);
  const total = entries.reduce((sum, [, hours]) => sum + hours, 0);
  const shares = entries.map(([projectId, hours]) => {
    const exact = (hours / total) * 100;
    return { projectId, hours, percent: Math.floor(exact), rest: exact - Math.floor(exact) };
  });
  // what rounding down left over goes to those that lost the most
  const missing = 100 - shares.reduce((sum, share) => sum + share.percent, 0);
  for (const share of shares.toSorted((a, b) => b.rest - a.rest).slice(0, missing)) share.percent += 1;
  return shares
    .toSorted((a, b) => b.hours - a.hours)
    .map(({ projectId, hours, percent }) => ({ projectId, hours, percent }));
};

/** The rest of the working week from a date, or the next one when the date is on a weekend. */
export const getDefaultRange = (date: TPlainDate): TPlanningColumn => {
  const weekday = getIsoWeekday(date);
  const from = weekday > 5 ? addDays(date, 8 - weekday) : date;
  return { from, to: addDays(from, 5 - getIsoWeekday(from)) };
};

/** Monday to Friday, unless a range has none of these days. */
export const getDefaultWeekdays = (range: TPlanningColumn): TIsoWeekday[] => {
  const weekdays = getDatesInRange(range.from, range.to).map(getIsoWeekday);
  if (weekdays.some((weekday) => weekday <= 5)) return WORKING_WEEKDAYS;
  return ISO_WEEKDAYS.filter((weekday) => weekdays.includes(weekday));
};

export type TBookingProblem =
  | "range_missing"
  | "range_too_long"
  | "weekdays_missing"
  | "weekdays_outside_range"
  | "hours_invalid"
  | "title_missing"
  | "count_invalid";

/** What keeps a schedule from being saved, or from being compared with the time people have. */
export const getScheduleProblems = (schedule: TBookingSchedule): TBookingProblem[] => {
  const { start_date: start, end_date: end, weekdays, hours_per_day: hours } = schedule;
  const problems: TBookingProblem[] = [];
  const hasRange = Boolean(start && end) && start <= end;
  if (!hasRange) problems.push("range_missing");
  else if (getDayDifference(start, end) + 1 > MAX_BOOKING_DAYS) problems.push("range_too_long");
  if (weekdays.length === 0) problems.push("weekdays_missing");
  else if (hasRange && countBookedDays(schedule) === 0) problems.push("weekdays_outside_range");
  if (!(hours > 0 && hours <= 24 && Number.isInteger(hours * 4))) problems.push("hours_invalid");
  return problems;
};

export const getBookingProblems = (draft: TResourceBookingPayload & { count: number }): TBookingProblem[] => {
  const problems = getScheduleProblems(draft);
  if (draft.member_id === null) {
    if (!draft.title.trim()) problems.push("title_missing");
    if (!Number.isInteger(draft.count) || draft.count < 1 || draft.count > MAX_BOOKING_COUNT)
      problems.push("count_invalid");
  }
  return problems;
};

/** The fields in which a draft differs from the saved booking. */
export const getBookingChanges = (
  booking: TResourceBooking,
  draft: TResourceBookingPayload
): TResourceBookingUpdatePayload => {
  const changes: TResourceBookingUpdatePayload = {};
  if (draft.member_id !== booking.member_id) changes.member_id = draft.member_id;
  if (draft.title.trim() !== booking.title) changes.title = draft.title.trim();
  if (draft.start_date !== booking.start_date) changes.start_date = draft.start_date;
  if (draft.end_date !== booking.end_date) changes.end_date = draft.end_date;
  if (draft.weekdays.join() !== booking.weekdays.join()) changes.weekdays = draft.weekdays;
  if (draft.hours_per_day !== booking.hours_per_day) changes.hours_per_day = draft.hours_per_day;
  if (draft.note.trim() !== booking.note) changes.note = draft.note.trim();
  return changes;
};

/** Whether changes can take time that somebody else already planned. A new title or note cannot. */
export const isScheduleChanged = (changes: TResourceBookingUpdatePayload): boolean =>
  ["member_id", "start_date", "end_date", "weekdays", "hours_per_day"].some((key) => key in changes);
