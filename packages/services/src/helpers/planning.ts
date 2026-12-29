/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type {
  TBookingConflictDay,
  TBookingSchedule,
  TCalendarDay,
  TCalendarDayPayload,
  TIsoWeekday,
  TPlainDate,
  TPlannedWorkItem,
  TPlanningCalendar,
  TPlanningColumn,
  TPlanningDay,
  TPlanningMember,
  TResourceBooking,
  TResourceBookingPayload,
  TResourceBookingUpdatePayload,
} from "@plane/types";
// local imports
import { isWorkedDate } from "./work-calendar";

// Dates are calendar dates, kept as `YYYY-MM-DD`. Calculations run in UTC, where every day has 24 hours, so
// neither a time zone nor daylight saving time can move a date. Such strings also sort by date.

const DAY_IN_MS = 24 * 60 * 60 * 1000;

// Hours can have thirds, when the working time starts at 9:20. This is far less than the smallest step.
const ROUNDING = 0.001;

export const ISO_WEEKDAYS: TIsoWeekday[] = [1, 2, 3, 4, 5, 6, 7];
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

/** The Monday of the week. Planning always starts on Monday, whatever calendars of the user start with. */
export const getStartOfWeek = (date: TPlainDate): TPlainDate => addDays(date, 1 - getIsoWeekday(date));

export const getStartOfMonth = (date: TPlainDate): TPlainDate => `${date.slice(0, 7)}-01`;

/** The first day of the month that is `count` months away. */
export const addMonths = (date: TPlainDate, count: number): TPlainDate => {
  const [year, month] = date.split("-").map(Number);
  return fromTime(Date.UTC(year, month - 1 + count, 1));
};

export const getDayColumns = (from: TPlainDate, count: number): TPlanningColumn[] =>
  getDatesInRange(from, addDays(from, count - 1)).map((date) => ({ from: date, to: date }));

/** One column per week, from Monday to Sunday. */
export const getWeekColumns = (monday: TPlainDate, count: number): TPlanningColumn[] =>
  Array.from({ length: count }, (_, index) => ({
    from: addDays(monday, index * 7),
    to: addDays(monday, index * 7 + 6),
  }));

export const getMonthColumns = (from: TPlainDate, count: number): TPlanningColumn[] =>
  Array.from({ length: count }, (_, index) => ({
    from: addMonths(from, index),
    to: addDays(addMonths(from, index + 1), -1),
  }));

export type TTimelineScale = "day" | "week" | "month";

/** The columns of a project's timeline around a date: two weeks, twelve weeks or six months. */
export const getTimelineColumns = (scale: TTimelineScale, anchor: TPlainDate): TPlanningColumn[] => {
  if (scale === "month") return getMonthColumns(anchor, 6);
  const start = getStartOfWeek(anchor);
  return scale === "day" ? getDayColumns(start, 14) : getWeekColumns(start, 12);
};

/** The date to show the timeline around after going one step back (-1) or forward (1). */
export const shiftTimeline = (scale: TTimelineScale, anchor: TPlainDate, direction: 1 | -1): TPlainDate => {
  if (scale === "month") return addMonths(anchor, 3 * direction);
  return addDays(anchor, (scale === "day" ? 7 : 28) * direction);
};

/** The last two show how much time people have left, week by week. */
export type TOverviewScale = "week" | "month" | "four_weeks" | "eight_weeks";

/** Whether the overview shows the hours left instead of the projects. */
export const isHoursLeftScale = (scale: TOverviewScale): boolean => scale === "four_weeks" || scale === "eight_weeks";

/**
 * The columns of the overview around a date: the days of its week, or whole weeks. A month has all weeks that it is
 * part of, so that the hours of its first and last week are those of a whole week.
 */
export const getOverviewColumns = (scale: TOverviewScale, anchor: TPlainDate): TPlanningColumn[] => {
  const monday = getStartOfWeek(anchor);
  switch (scale) {
    case "week":
      return getDayColumns(monday, 7);
    case "four_weeks":
      return getWeekColumns(monday, 4);
    case "eight_weeks":
      return getWeekColumns(monday, 8);
    case "month": {
      const first = getStartOfWeek(getStartOfMonth(anchor));
      const lastDay = addDays(addMonths(anchor, 1), -1);
      return getWeekColumns(first, Math.floor(getDayDifference(first, lastDay) / 7) + 1);
    }
  }
};

export const shiftOverview = (scale: TOverviewScale, anchor: TPlainDate, direction: 1 | -1): TPlainDate => {
  if (scale === "month") return addMonths(anchor, direction);
  return addDays(anchor, (scale === "week" ? 7 : 28) * direction);
};

/** Whether a date is worked, as the server says. */
export const isWorkingDay = (calendar: TPlanningCalendar, date: TPlainDate): boolean =>
  // the answers of the planning have the special days without their ids, which are not needed here
  isWorkedDate({ weekdays: calendar.weekdays, days: calendar.days as TCalendarDay[] }, date);

/** The holidays and the special working days in a range, by date. */
export const getSpecialDays = (calendar: TPlanningCalendar, range: TPlanningColumn): TCalendarDayPayload[] =>
  calendar.days
    .filter(({ date }) => range.from <= date && date <= range.to)
    .toSorted((a, b) => a.date.localeCompare(b.date));

/** Neighbouring days with the same name as one stretch. */
export const mergeNamedDays = (days: { date: TPlainDate; name: string }[]): (TPlanningColumn & { name: string })[] => {
  const ranges: (TPlanningColumn & { name: string })[] = [];
  for (const { date, name } of days.toSorted((a, b) => a.date.localeCompare(b.date))) {
    const last = ranges.at(-1);
    if (last && last.name === name && addDays(last.to, 1) === date) last.to = date;
    else ranges.push({ from: date, to: date, name });
  }
  return ranges;
};

type TBookingDays = Pick<TBookingSchedule, "start_date" | "end_date" | "weekdays"> & { is_overtime?: boolean };

/** Ordinary bookings skip days off, which are only known with a calendar. Overtime does not. */
export const isBookedOn = (booking: TBookingDays, date: TPlainDate, calendar?: TPlanningCalendar): boolean =>
  booking.start_date <= date &&
  date <= booking.end_date &&
  booking.weekdays.includes(getIsoWeekday(date)) &&
  (!calendar || Boolean(booking.is_overtime) || isWorkingDay(calendar, date));

/** The part of a booking that lies in a range, `null` when it has none. */
export const clipToRange = (
  booking: Pick<TBookingSchedule, "start_date" | "end_date">,
  from: TPlainDate,
  to: TPlainDate
): TPlanningColumn | null => {
  const start = booking.start_date > from ? booking.start_date : from;
  const end = booking.end_date < to ? booking.end_date : to;
  return start <= end ? { from: start, to: end } : null;
};

/** On how many days a booking takes place, optionally within a range only, and without days off. */
export const countBookedDays = (
  booking: TBookingDays,
  from?: TPlainDate,
  to?: TPlainDate,
  calendar?: TPlanningCalendar
): number => {
  const range = clipToRange(booking, from ?? booking.start_date, to ?? booking.end_date);
  if (!range) return 0;
  if (calendar && !booking.is_overtime)
    return getDatesInRange(range.from, range.to).filter((date) => isBookedOn(booking, date, calendar)).length;
  const days = getDayDifference(range.from, range.to) + 1;
  // whole weeks have every weekday once, so only the rest is counted day by day
  const rest = getDatesInRange(addDays(range.from, days - (days % 7)), range.to);
  return Math.floor(days / 7) * booking.weekdays.length + rest.filter((date) => isBookedOn(booking, date)).length;
};

/** Ordinary hours, and those on top of the working time. */
export type TPlannedHours = { hours: number; overtime: number };

export const getBookedHours = (
  bookings: (TBookingSchedule & { is_overtime: boolean })[],
  from: TPlainDate,
  to: TPlainDate,
  calendar: TPlanningCalendar
): TPlannedHours => {
  const sum: TPlannedHours = { hours: 0, overtime: 0 };
  for (const booking of bookings)
    sum[booking.is_overtime ? "overtime" : "hours"] +=
      countBookedDays(booking, from, to, calendar) * booking.hours_per_day;
  return sum;
};

/**
 * The hours of work items as they were before the server rounded them, where all of their days are in the range: 10 hours
 * over three days are 3.33 a day, but 10 together and not 9.99.
 */
export const withExactHours = (
  items: TPlannedWorkItem[],
  range: TPlanningColumn,
  calendar: TPlanningCalendar
): TPlannedWorkItem[] =>
  items.map((item) => {
    // outside of the range it is not known which days are worked
    if (item.start_date < range.from || item.end_date > range.to) return item;
    const exact = item.hours / countBookedDays(item, item.start_date, item.end_date, calendar);
    // one that was completed early has less days than its hours were spread over
    return Math.abs(exact - item.hours_per_day) < 0.01 ? { ...item, hours_per_day: exact } : item;
  });

/**
 * What is planned for one person in one project, or for its open positions. A booking reserves time for the work items
 * of the project, so on each day the larger of both counts, as on the server. Overtime is compared with overtime.
 */
export const getPlannedHours = (
  bookings: (TBookingSchedule & { is_overtime: boolean })[],
  workItems: (TBookingSchedule & { is_overtime: boolean })[],
  from: TPlainDate,
  to: TPlainDate,
  calendar: TPlanningCalendar
): TPlannedHours => {
  if (workItems.length === 0) return getBookedHours(bookings, from, to, calendar);
  const sum: TPlannedHours = { hours: 0, overtime: 0 };
  for (const date of getDatesInRange(from, to)) {
    const booked = getBookedHours(bookings, date, date, calendar);
    const worked = getBookedHours(workItems, date, date, calendar);
    sum.hours += Math.max(booked.hours, worked.hours);
    sum.overtime += Math.max(booked.overtime, worked.overtime);
  }
  return sum;
};

/** Runs of booked days within a range, so that a gap such as a weekend or a holiday can be shown as one. */
export const getBookedRuns = (
  booking: TBookingDays,
  from: TPlainDate,
  to: TPlainDate,
  calendar?: TPlanningCalendar
): TPlanningColumn[] => {
  const range = clipToRange(booking, from, to);
  if (!range) return [];
  const runs: TPlanningColumn[] = [];
  for (const date of getDatesInRange(range.from, range.to)) {
    if (!isBookedOn(booking, date, calendar)) continue;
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
export const assignLanes = <T extends Pick<TBookingSchedule, "start_date" | "end_date">>(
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
  const sum: TPlanningDay = { hours: 0, by_project: {}, overtime_by_project: {} };
  for (const [date, day] of Object.entries(days)) {
    if (date < from || date > to) continue;
    sum.hours += day.hours;
    for (const key of ["by_project", "overtime_by_project"] as const)
      for (const [projectId, hours] of Object.entries(day[key]))
        sum[key][projectId] = (sum[key][projectId] ?? 0) + hours;
  }
  return sum;
};

/** `none`: there is no working time at all, since the person is away or everybody has days off. */
export type TLoadStatus = "over" | "full" | "partial" | "free" | "none";

export type TLoad = {
  status: TLoadStatus;
  /** Ordinary hours that are planned. */
  hours: number;
  /** Working hours without those on which the person is away. */
  availableHours: number;
  /** Hours that can still be planned on working days. */
  freeHours: number;
  absentHours: number;
  overtimeHours: number;
  /** Days with more ordinary hours than the person has. */
  overbookedDates: TPlainDate[];
  /** By how much these days are over, together. */
  excessHours: number;
};

/**
 * How busy a person is. A day has the hours that the server says, or those of the calendar where it says nothing. Hours
 * left on one day do not make up for too many on another, and overtime takes none of them.
 */
export const getLoad = (
  member: Pick<TPlanningMember, "days" | "time"> & { daily_hours?: number },
  calendar: TPlanningCalendar,
  from: TPlainDate,
  to: TPlainDate
): TLoad => {
  const dailyHours = member.daily_hours ?? calendar.daily_hours;
  const load: TLoad = {
    status: "partial",
    hours: 0,
    availableHours: 0,
    freeHours: 0,
    absentHours: 0,
    overtimeHours: 0,
    overbookedDates: [],
    excessHours: 0,
  };
  for (const date of getDatesInRange(from, to)) {
    const time = member.time[date];
    const taken = member.days[date]?.hours ?? 0;
    const available = time ? time.available_hours : isWorkingDay(calendar, date) ? dailyHours : 0;
    load.availableHours += available;
    load.hours += taken;
    load.freeHours += Math.max(0, available - taken);
    load.absentHours += time?.absent_hours ?? 0;
    load.overtimeHours += time?.overtime_hours ?? 0;
    if (taken > available + ROUNDING) {
      load.overbookedDates.push(date);
      load.excessHours += taken - available;
    }
  }
  if (load.overbookedDates.length > 0) load.status = "over";
  else if (load.availableHours === 0) load.status = "none";
  else if (load.hours === 0) load.status = "free";
  else if (load.freeHours < ROUNDING) load.status = "full";
  return load;
};

/** Those with the most hours left first, and those without any working time last. Equal ones stay in their order. */
export const sortByFreeHours = <T extends { load: TLoad }>(people: T[]): T[] =>
  people.toSorted(
    (a, b) => Number(a.load.status === "none") - Number(b.load.status === "none") || b.load.freeHours - a.load.freeHours
  );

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

/** The rest of the working week from a date, or the next one when nobody works any more in this week. */
export const getDefaultRange = (date: TPlainDate, calendar: TPlanningCalendar): TPlanningColumn => {
  const isWorked = (day: TPlainDate) => isWorkingDay(calendar, day);
  const from = getDatesInRange(date, addDays(date, 13)).find(isWorked) ?? date;
  const sunday = addDays(getStartOfWeek(from), 6);
  return { from, to: getDatesInRange(from, sunday).findLast(isWorked) ?? from };
};

/** The weekly working days, unless a range has none of them. */
export const getDefaultWeekdays = (range: TPlanningColumn, calendar: TPlanningCalendar): TIsoWeekday[] => {
  const weekdays = getDatesInRange(range.from, range.to).map(getIsoWeekday);
  if (weekdays.some((weekday) => calendar.weekdays.includes(weekday))) return calendar.weekdays;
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
  if (draft.is_overtime !== booking.is_overtime) changes.is_overtime = draft.is_overtime;
  if (draft.note.trim() !== booking.note) changes.note = draft.note.trim();
  return changes;
};

/** Whether changes can take time that somebody else already planned. A new title or note cannot. */
export const isScheduleChanged = (changes: TResourceBookingUpdatePayload): boolean =>
  ["member_id", "start_date", "end_date", "weekdays", "hours_per_day", "is_overtime"].some((key) => key in changes);

/** What to send to take changes back: the values that the booking had in the changed fields, and nothing else. */
export const getUndoValues = (
  booking: TResourceBooking,
  changes: TResourceBookingUpdatePayload
): TResourceBookingUpdatePayload => {
  const { member_id, title, start_date, end_date, weekdays, hours_per_day, is_overtime, note } = booking;
  const values = { member_id, title, start_date, end_date, weekdays, hours_per_day, is_overtime, note };
  return Object.fromEntries(Object.entries(values).filter(([key]) => key in changes));
};

/** What an ordinary schedule leaves out: holidays on its weekdays, and weekdays that are never worked. */
export const getSkippedDays = (
  schedule: TBookingSchedule & { is_overtime: boolean },
  calendar: TPlanningCalendar
): { daysOff: TCalendarDayPayload[]; weekdays: TIsoWeekday[] } => {
  if (schedule.is_overtime) return { daysOff: [], weekdays: [] };
  const daysOff = getSpecialDays(calendar, { from: schedule.start_date, to: schedule.end_date }).filter(
    ({ date, kind }) => kind === "off" && isBookedOn(schedule, date) && calendar.weekdays.includes(getIsoWeekday(date))
  );
  return { daysOff, weekdays: schedule.weekdays.filter((weekday) => !calendar.weekdays.includes(weekday)) };
};

/** Whether an ordinary schedule has dates, but no working day among them. */
export const isWithoutWorkingDay = (
  schedule: TBookingSchedule & { is_overtime: boolean },
  calendar: TPlanningCalendar
): boolean =>
  !schedule.is_overtime &&
  countBookedDays(schedule) > 0 &&
  countBookedDays(schedule, schedule.start_date, schedule.end_date, calendar) === 0;

/** Whether an open position is named after a role, such as "2nd system engineer". */
export const isTitleOfRole = (title: string, role: string): boolean => title.toLowerCase().includes(role.toLowerCase());

/** Whether all days would have enough time if the person were not away on them. */
export const isOnlyAbsence = (conflicts: TBookingConflictDay[]): boolean =>
  conflicts.length > 0 &&
  conflicts.every((day) => day.requested_hours <= day.available_hours + day.absent_hours - day.taken_hours + ROUNDING);

/** Days that lack time for the same reasons. `day` has the numbers, which are the same on each of them. */
export type TConflictRange = TPlanningColumn & { day: TBookingConflictDay };

const getConflictKey = ({ date: _date, taken_by, ...hours }: TBookingConflictDay): string =>
  JSON.stringify([
    hours.taken_hours,
    hours.free_hours,
    hours.requested_hours,
    hours.available_hours,
    hours.absent_hours,
    taken_by
      .map((item) => JSON.stringify([item.project_name, item.managers, item.hours, item.is_this_project]))
      .toSorted(),
  ]);

/**
 * Conflicts of the same kind as one stretch of days. It runs over days that were not asked for, such as a weekend, but
 * never over one that has enough time.
 */
export const mergeConflictDays = (
  conflicts: TBookingConflictDay[],
  schedule: TBookingSchedule,
  calendar?: TPlanningCalendar
): TConflictRange[] => {
  const ranges: (TConflictRange & { key: string })[] = [];
  for (const day of conflicts.toSorted((a, b) => a.date.localeCompare(b.date))) {
    const key = getConflictKey(day);
    const last = ranges.at(-1);
    const isNext =
      last?.key === key &&
      !getDatesInRange(addDays(last.to, 1), addDays(day.date, -1)).some((date) => isBookedOn(schedule, date, calendar));
    if (last && isNext) last.to = day.date;
    else ranges.push({ from: day.date, to: day.date, day, key });
  }
  return ranges.map(({ from, to, day }) => ({ from, to, day }));
};
