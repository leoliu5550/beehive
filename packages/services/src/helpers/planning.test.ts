/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, describe, expect, it, vi } from "vitest";
import type {
  TBookingConflictDay,
  TBookingSchedule,
  TPlannedWorkItem,
  TPlanningCalendar,
  TPlanningDay,
  TPlanningTime,
  TResourceBooking,
} from "@plane/types";
import {
  addDays,
  addMonths,
  assignLanes,
  clipToRange,
  countBookedDays,
  getBookedHours,
  getBookedRuns,
  getBookingChanges,
  getBookingProblems,
  getDatesInRange,
  getDayDifference,
  getDefaultRange,
  getDefaultWeekdays,
  getIsoWeekday,
  getLoad,
  getLongestRun,
  getOverviewColumns,
  getPlannedHours,
  getPosition,
  getProjectShares,
  getScheduleProblems,
  getSkippedDays,
  getSpecialDays,
  getStartOfWeek,
  getTimelineColumns,
  getUndoValues,
  getWeekdayRuns,
  hasMonthLabel,
  isBookedOn,
  isOnlyAbsence,
  isScheduleChanged,
  isTitleOfRole,
  isWithoutWorkingDay,
  isWorkingDay,
  mergeConflictDays,
  mergeNamedDays,
  shiftOverview,
  shiftTimeline,
  sortByFreeHours,
  sumDays,
  toLocalDate,
  toPlainDate,
  withExactHours,
} from "./planning";

const schedule = (data: Partial<TBookingSchedule> = {}): TBookingSchedule => ({
  start_date: "2027-01-04",
  end_date: "2027-01-08",
  weekdays: [1, 2, 3, 4, 5],
  hours_per_day: 8,
  ...data,
});

const day = (byProject: Record<string, number>, overtime: Record<string, number> = {}): TPlanningDay => ({
  hours: Object.values(byProject).reduce((sum, hours) => sum + hours, 0),
  by_project: byProject,
  overtime_by_project: overtime,
});

// 1 January 2027 is a Friday
const CALENDAR: TPlanningCalendar = {
  daily_hours: 8,
  weekdays: [1, 2, 3, 4, 5],
  days: [
    { date: "2027-01-16", kind: "working", name: "Make-up day" },
    { date: "2027-01-01", kind: "off", name: "New Year" },
  ],
};

describe("dates", () => {
  afterEach(() => vi.unstubAllEnvs());

  it.each(["UTC", "Asia/Taipei", "America/Los_Angeles", "Pacific/Kiritimati", "America/Sao_Paulo"])(
    "are not moved by the time zone %s",
    (zone) => {
      vi.stubEnv("TZ", zone);
      for (const date of getDatesInRange("2026-12-25", "2028-01-05")) expect(toPlainDate(toLocalDate(date))).toBe(date);
      expect(toPlainDate(new Date(2027, 2, 14, 0, 0))).toBe("2027-03-14");
      expect(toPlainDate(new Date(2027, 2, 14, 23, 59))).toBe("2027-03-14");
    }
  );

  it("run over the ends of months and years, and leap days", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2028-03-01", -1)).toBe("2028-02-29");
    expect(getDayDifference("2026-12-24", "2027-12-24")).toBe(365);
    expect(getDatesInRange("2027-02-27", "2027-03-02")).toEqual([
      "2027-02-27",
      "2027-02-28",
      "2027-03-01",
      "2027-03-02",
    ]);
    expect(getDatesInRange("2027-01-02", "2027-01-01")).toEqual([]);
  });

  it("know their weekday", () => {
    expect(getIsoWeekday("2027-01-04")).toBe(1);
    expect(getIsoWeekday("2027-01-10")).toBe(7);
  });

  it("have weeks that start on Monday", () => {
    expect(getStartOfWeek("2027-01-01")).toBe("2026-12-28");
    expect(getStartOfWeek("2027-01-03")).toBe("2026-12-28");
    expect(getStartOfWeek("2027-01-04")).toBe("2027-01-04");
  });

  it("add months without skipping short ones", () => {
    expect(addMonths("2027-01-31", 1)).toBe("2027-02-01");
    expect(addMonths("2027-01-15", -1)).toBe("2026-12-01");
  });
});

describe("columns", () => {
  it("of the timeline", () => {
    const days = getTimelineColumns("day", "2027-01-01");
    expect(days).toHaveLength(14);
    expect(days[0]).toEqual({ from: "2026-12-28", to: "2026-12-28" });

    const weeks = getTimelineColumns("week", "2027-01-01");
    expect(weeks).toHaveLength(12);
    expect(weeks[0]).toEqual({ from: "2026-12-28", to: "2027-01-03" });

    const months = getTimelineColumns("month", "2026-12-24");
    expect(months).toHaveLength(6);
    expect(months[0]).toEqual({ from: "2026-12-01", to: "2026-12-31" });
    expect(months[2]).toEqual({ from: "2027-02-01", to: "2027-02-28" });
  });

  it("of a week", () => {
    expect(getOverviewColumns("week", "2027-01-06").map((column) => column.from)).toEqual(
      getDatesInRange("2027-01-04", "2027-01-10")
    );
  });

  it("of a month are whole weeks, also at both ends", () => {
    const january = getOverviewColumns("month", "2027-01-31");
    expect(january).toHaveLength(5);
    expect(january[0]).toEqual({ from: "2026-12-28", to: "2027-01-03" });
    expect(january[4]).toEqual({ from: "2027-01-25", to: "2027-01-31" });
    // begins on a Monday and has 28 days
    expect(getOverviewColumns("month", "2027-02-10")).toEqual([
      { from: "2027-02-01", to: "2027-02-07" },
      { from: "2027-02-08", to: "2027-02-14" },
      { from: "2027-02-15", to: "2027-02-21" },
      { from: "2027-02-22", to: "2027-02-28" },
    ]);
    // begins on a Saturday and has 31 days
    expect(getOverviewColumns("month", "2027-05-01")).toHaveLength(6);
  });

  it("of four and eight weeks", () => {
    expect(getOverviewColumns("four_weeks", "2027-01-06")).toHaveLength(4);
    const columns = getOverviewColumns("eight_weeks", "2027-01-06");
    expect(columns).toHaveLength(8);
    expect(columns[0]).toEqual({ from: "2027-01-04", to: "2027-01-10" });
    expect(columns[7]).toEqual({ from: "2027-02-22", to: "2027-02-28" });
  });

  it("move back and forward", () => {
    expect(shiftTimeline("day", "2027-01-01", -1)).toBe("2026-12-25");
    expect(shiftTimeline("week", "2027-01-01", 1)).toBe("2027-01-29");
    expect(shiftTimeline("month", "2026-12-24", 1)).toBe("2027-03-01");
    expect(shiftOverview("week", "2027-01-01", 1)).toBe("2027-01-08");
    expect(shiftOverview("month", "2027-01-31", 1)).toBe("2027-02-01");
    expect(shiftOverview("eight_weeks", "2027-01-04", 1)).toBe("2027-02-01");
    expect(shiftOverview("four_weeks", "2027-01-04", -1)).toBe("2026-12-07");
  });
});

describe("bookings", () => {
  it("take place on their weekdays only", () => {
    const booking = schedule({ end_date: "2027-01-31", weekdays: [1, 2, 3] });
    expect(isBookedOn(booking, "2027-01-06")).toBe(true);
    expect(isBookedOn(booking, "2027-01-07")).toBe(false);
    expect(isBookedOn(booking, "2027-02-01")).toBe(false);
  });

  it("count the same days as going through them one by one", () => {
    const booking = schedule({ start_date: "2026-11-18", end_date: "2028-03-02", weekdays: [2, 5, 7] });
    const expected = getDatesInRange(booking.start_date, booking.end_date).filter((date) => isBookedOn(booking, date));
    expect(countBookedDays(booking)).toBe(expected.length);
    expect(countBookedDays(booking, "2027-01-01", "2027-01-31")).toBe(
      expected.filter((date) => date.startsWith("2027-01")).length
    );
    expect(countBookedDays(booking, "2029-01-01", "2029-02-01")).toBe(0);
  });

  it("sum up their hours in a range", () => {
    const bookings = [
      { ...schedule({ end_date: "2027-01-31", weekdays: [1, 2, 3] }), is_overtime: false },
      { ...schedule({ hours_per_day: 0.25 }), is_overtime: false },
      { ...schedule({ end_date: "2027-01-10", weekdays: [6], hours_per_day: 4 }), is_overtime: true },
    ];
    expect(getBookedHours(bookings, "2027-01-04", "2027-01-10", CALENDAR)).toEqual({
      hours: 3 * 8 + 5 * 0.25,
      overtime: 4,
    });
  });

  it("skip days off and take place on special working days, unless they are overtime", () => {
    const booking = schedule({ start_date: "2026-12-28", end_date: "2027-01-31", weekdays: [5, 6] });
    const dates = getDatesInRange(booking.start_date, booking.end_date);
    const ordinary = dates.filter((date) => isBookedOn(booking, date, CALENDAR));
    expect(ordinary).toEqual(["2027-01-08", "2027-01-15", "2027-01-16", "2027-01-22", "2027-01-29"]);
    expect(countBookedDays(booking, "2027-01-01", "2027-01-16", CALENDAR)).toBe(3);
    expect(getBookedRuns(booking, "2027-01-01", "2027-01-16", CALENDAR)).toEqual([
      { from: "2027-01-08", to: "2027-01-08" },
      { from: "2027-01-15", to: "2027-01-16" },
    ]);
    const overtime = { ...booking, is_overtime: true };
    expect(dates.filter((date) => isBookedOn(overtime, date, CALENDAR))).toHaveLength(10);
    expect(countBookedDays(overtime, undefined, undefined, CALENDAR)).toBe(10);
  });

  it("are cut into runs without the days off", () => {
    expect(getBookedRuns(schedule({ end_date: "2027-01-31" }), "2027-01-07", "2027-01-12")).toEqual([
      { from: "2027-01-07", to: "2027-01-08" },
      { from: "2027-01-11", to: "2027-01-12" },
    ]);
  });

  it("carry their text in the longest run, which is always a booked one", () => {
    // Thursday and Friday, then a whole week
    const runs = getBookedRuns(schedule({ end_date: "2027-01-31" }), "2027-01-07", "2027-01-24");
    expect(getLongestRun(runs)).toEqual({ from: "2027-01-11", to: "2027-01-15" });
    // Fridays only, seen from a Monday on
    const fridays = getBookedRuns(schedule({ end_date: "2027-01-31", weekdays: [5] }), "2027-01-04", "2027-01-17");
    expect(getLongestRun(fridays)).toEqual({ from: "2027-01-08", to: "2027-01-08" });
    expect(getLongestRun([])).toBeUndefined();
  });

  it("are placed within the visible range", () => {
    const range = { from: "2027-01-04", to: "2027-01-13" };
    expect(clipToRange(schedule({ start_date: "2026-12-01" }), range.from, range.to)).toEqual({
      from: "2027-01-04",
      to: "2027-01-08",
    });
    expect(clipToRange(schedule(), "2027-01-09", "2027-01-13")).toBeNull();
    expect(getPosition({ from: "2027-01-05", to: "2027-01-06" }, range)).toEqual({ left: 10, width: 20 });
  });

  it("get their own line when they overlap", () => {
    const first = schedule();
    const overlapping = schedule({ start_date: "2027-01-08", end_date: "2027-01-12" });
    const later = schedule({ start_date: "2027-01-09", end_date: "2027-01-10" });
    const { items, laneCount } = assignLanes([later, overlapping, first]);
    expect(laneCount).toBe(2);
    expect(items).toEqual([
      { booking: first, lane: 0 },
      { booking: overlapping, lane: 1 },
      { booking: later, lane: 0 },
    ]);
  });

  it("group neighbouring weekdays", () => {
    expect(getWeekdayRuns([5, 1, 2, 3])).toEqual([
      [1, 3],
      [5, 5],
    ]);
    expect(getWeekdayRuns([])).toEqual([]);
  });
});

describe("isTitleOfRole", () => {
  it("finds the role within the title", () => {
    expect(isTitleOfRole("Second System Engineer", "System engineer")).toBe(true);
    expect(isTitleOfRole("系統工程師（夜間）", "系統工程師")).toBe(true);
    expect(isTitleOfRole("", "System engineer")).toBe(false);
  });
});

describe("work items", () => {
  const workItem = (data: Partial<TPlannedWorkItem> = {}): TPlannedWorkItem => ({
    ...schedule({ weekdays: [1, 2, 3, 4, 5, 6, 7], hours_per_day: 4 }),
    id: "item",
    project_id: "project",
    sequence_id: 17,
    name: "Test the printers",
    member_id: "ana",
    wanted_role: "",
    hours: 20,
    is_overtime: false,
    is_completed: false,
    is_member_active: true,
    ...data,
  });
  const booking = (data: Partial<TBookingSchedule> = {}) => ({ ...schedule(data), is_overtime: false });
  const getHours = (bookings: ReturnType<typeof booking>[], items: TPlannedWorkItem[]) =>
    getPlannedHours(bookings, items, "2027-01-04", "2027-01-10", CALENDAR);

  it("count with their hours when nothing is booked", () => {
    expect(getHours([], [workItem()])).toEqual({ hours: 20, overtime: 0 });
    expect(getHours([booking()], [])).toEqual({ hours: 40, overtime: 0 });
  });

  it("are covered by a booking of the same project, and the larger one counts on each day", () => {
    expect(getHours([booking()], [workItem()])).toEqual({ hours: 40, overtime: 0 });
    // Monday and Tuesday have 2 booked hours, less than the 4 of the work item
    expect(getHours([booking({ weekdays: [1, 2], hours_per_day: 2 })], [workItem()]).hours).toBe(20);
    // Monday has 6 booked hours, and the other four days have the 4 of the work item
    expect(getHours([booking({ weekdays: [1], hours_per_day: 6 })], [workItem()]).hours).toBe(6 + 4 * 4);
    // together the two work items have more than the booking
    expect(getHours([booking({ hours_per_day: 6 })], [workItem(), workItem({ id: "other" })]).hours).toBe(40);
  });

  it("compare overtime with overtime only", () => {
    const overtime = workItem({ is_overtime: true, end_date: "2027-01-10", hours: 28 });
    expect(getHours([booking()], [overtime])).toEqual({ hours: 40, overtime: 28 });
    expect(getHours([{ ...booking(), is_overtime: true }], [overtime]).overtime).toBe(5 * 8 + 2 * 4);
  });

  it("have all of their hours, although a third of 10 cannot be written", () => {
    const range = { from: "2027-01-04", to: "2027-01-10" };
    const third = workItem({ end_date: "2027-01-06", hours: 10, hours_per_day: 3.33 });
    expect(getHours([], withExactHours([third], range, CALENDAR)).hours).toBeCloseTo(10, 10);
    // completed on the second day: the hours of a day stay as they were
    const completed = workItem({ end_date: "2027-01-05", hours: 10, hours_per_day: 3.33, is_completed: true });
    expect(withExactHours([completed], range, CALENDAR)).toEqual([completed]);
    // the days before the range are not known
    const early = workItem({ start_date: "2027-01-01" });
    expect(withExactHours([early], range, CALENDAR)).toEqual([early]);
  });
});

describe("column headings", () => {
  it("name the month first and where it changes", () => {
    const columns = getTimelineColumns("day", "2026-12-24");
    const named = columns.filter((column, index) => hasMonthLabel(column.from, index)).map((column) => column.from);
    expect(named).toEqual(["2026-12-21", "2027-01-01"]);
  });
});

describe("load", () => {
  const FROM = "2027-01-04";
  const TO = "2027-01-10";
  const week = (hours: number) =>
    Object.fromEntries(getDatesInRange(FROM, "2027-01-08").map((date) => [date, day({ a: hours })]));

  const load = (days: Record<string, TPlanningDay>, time: Record<string, TPlanningTime> = {}) =>
    getLoad({ days, time }, CALENDAR, FROM, TO);

  it("sums days per project within the range, overtime apart", () => {
    const days = {
      "2027-01-03": day({ a: 8 }),
      "2027-01-04": day({ a: 4, b: 4 }, { b: 2 }),
      "2027-01-05": day({ b: 2.5 }, { b: 1 }),
    };
    expect(sumDays(days, FROM, TO)).toEqual({
      hours: 10.5,
      by_project: { a: 4, b: 6.5 },
      overtime_by_project: { b: 3 },
    });
  });

  it("tells who is free, partly free and full", () => {
    expect(load({})).toEqual({
      status: "free",
      hours: 0,
      availableHours: 40,
      freeHours: 40,
      absentHours: 0,
      overtimeHours: 0,
      overbookedDates: [],
      excessHours: 0,
    });
    expect(load(week(6))).toMatchObject({ status: "partial", hours: 30, freeHours: 10 });
    expect(load(week(8))).toMatchObject({ status: "full", hours: 40, freeHours: 0 });
  });

  it("reports one overbooked day even when the week has time left", () => {
    expect(load({ "2027-01-05": day({ a: 8, b: 1 }) })).toMatchObject({
      status: "over",
      freeHours: 32,
      overbookedDates: ["2027-01-05"],
      excessHours: 1,
    });
  });

  it("uses the member's own daily_hours when it differs from the workspace calendar", () => {
    expect(getLoad({ days: week(10), time: {}, daily_hours: 10 }, CALENDAR, FROM, TO)).toMatchObject({
      status: "full",
      hours: 50,
      availableHours: 50,
      freeHours: 0,
      overbookedDates: [],
    });
    expect(getLoad({ days: week(8), time: {}, daily_hours: 10 }, CALENDAR, FROM, TO)).toMatchObject({
      status: "partial",
      hours: 40,
      availableHours: 50,
      freeHours: 10,
    });
    expect(
      getLoad({ days: { "2027-01-05": day({ a: 7 }) }, time: {}, daily_hours: 6 }, CALENDAR, FROM, TO)
    ).toMatchObject({
      status: "over",
      availableHours: 30,
      overbookedDates: ["2027-01-05"],
      excessHours: 1,
    });
  });

  it("takes the hours of a day off from the calendar", () => {
    const newYear = getLoad({ days: {}, time: {} }, CALENDAR, "2026-12-28", "2027-01-03");
    expect(newYear).toMatchObject({ status: "free", freeHours: 32 });
    const makeUp = getLoad({ days: {}, time: {} }, CALENDAR, "2027-01-11", "2027-01-17");
    expect(makeUp.freeHours).toBe(48);
    expect(getLoad({ days: {}, time: {} }, CALENDAR, "2027-01-01", "2027-01-03").status).toBe("none");
  });

  it("takes the hours of an absence from the answer", () => {
    const halfDay = { "2027-01-04": { available_hours: 4, absent_hours: 4, overtime_hours: 0 } };
    expect(load({}, halfDay)).toMatchObject({ status: "free", freeHours: 36, absentHours: 4 });
    expect(load({ ...week(8), "2027-01-04": day({ a: 4 }) }, halfDay)).toMatchObject({ status: "full", freeHours: 0 });
    // planned before the person was away
    expect(load(week(8), halfDay)).toMatchObject({
      status: "over",
      overbookedDates: ["2027-01-04"],
      excessHours: 4,
    });

    const away = Object.fromEntries(
      getDatesInRange(FROM, "2027-01-08").map((date) => [
        date,
        { available_hours: 0, absent_hours: 8, overtime_hours: 0 },
      ])
    );
    expect(load({}, away)).toMatchObject({ status: "none", freeHours: 0, absentHours: 40 });
  });

  it("keeps overtime out of the hours that are left", () => {
    const time = { "2027-01-09": { available_hours: 0, absent_hours: 0, overtime_hours: 4 } };
    expect(load({ ...week(8), "2027-01-09": day({}, { a: 4 }) }, time)).toMatchObject({
      status: "full",
      hours: 40,
      overtimeHours: 4,
      overbookedDates: [],
    });
  });

  it("can put those with the most time first", () => {
    const people = [
      { name: "away", load: { ...load({}), status: "none" as const, freeHours: 0 } },
      { name: "full", load: load(week(8)) },
      { name: "partial", load: load(week(6)) },
      { name: "free", load: load({}) },
      { name: "also free", load: load({}) },
    ];
    expect(sortByFreeHours(people).map(({ name }) => name)).toEqual(["free", "also free", "partial", "full", "away"]);
  });

  it("splits into shares that add up to 100 percent", () => {
    expect(getProjectShares({ a: 1, b: 1, c: 1 }).map(({ percent }) => percent)).toEqual([34, 33, 33]);
    expect(getProjectShares({ a: 10, b: 30, c: 0 })).toEqual([
      { projectId: "b", hours: 30, percent: 75 },
      { projectId: "a", hours: 10, percent: 25 },
    ]);
    expect(getProjectShares({})).toEqual([]);
  });
});

describe("drafts", () => {
  it("start with the rest of the working week", () => {
    expect(getDefaultRange("2027-01-06", CALENDAR)).toEqual({ from: "2027-01-06", to: "2027-01-08" });
    expect(getDefaultRange("2027-01-02", CALENDAR)).toEqual({ from: "2027-01-04", to: "2027-01-08" });
    // not on a holiday, and up to a Saturday that is worked
    expect(getDefaultRange("2027-01-01", CALENDAR)).toEqual({ from: "2027-01-04", to: "2027-01-08" });
    expect(getDefaultRange("2026-12-30", CALENDAR)).toEqual({ from: "2026-12-30", to: "2026-12-31" });
    expect(getDefaultRange("2027-01-13", CALENDAR)).toEqual({ from: "2027-01-13", to: "2027-01-16" });
    expect(getDefaultRange("2027-01-13", { ...CALENDAR, weekdays: [], days: [] })).toEqual({
      from: "2027-01-13",
      to: "2027-01-13",
    });
  });

  it("start on weekdays that the range has", () => {
    expect(getDefaultWeekdays({ from: "2027-01-04", to: "2027-01-10" }, CALENDAR)).toEqual([1, 2, 3, 4, 5]);
    expect(getDefaultWeekdays({ from: "2027-01-09", to: "2027-01-09" }, CALENDAR)).toEqual([6]);
    expect(getDefaultWeekdays({ from: "2027-01-09", to: "2027-01-10" }, CALENDAR)).toEqual([6, 7]);
    const tuesdays = { ...CALENDAR, weekdays: [2, 3, 4, 5, 6] as TPlanningCalendar["weekdays"] };
    expect(getDefaultWeekdays({ from: "2027-01-04", to: "2027-01-10" }, tuesdays)).toEqual([2, 3, 4, 5, 6]);
  });

  const draft = { ...schedule(), is_overtime: false, member_id: "wang", title: "", note: "", count: 1 };

  it("need dates, matching weekdays and hours in quarters", () => {
    expect(getScheduleProblems(schedule())).toEqual([]);
    expect(getScheduleProblems(schedule({ start_date: "" }))).toEqual(["range_missing"]);
    expect(getScheduleProblems(schedule({ end_date: "2027-01-03" }))).toEqual(["range_missing"]);
    expect(getScheduleProblems(schedule({ weekdays: [] }))).toEqual(["weekdays_missing"]);
    expect(getScheduleProblems(schedule({ weekdays: [6] }))).toEqual(["weekdays_outside_range"]);
    expect(getScheduleProblems(schedule({ end_date: addDays("2027-01-04", 730) }))).toEqual([]);
    expect(getScheduleProblems(schedule({ end_date: addDays("2027-01-04", 731) }))).toEqual(["range_too_long"]);
    for (const hours of [0, -1, 0.1, 24.25, Number.NaN])
      expect(getScheduleProblems(schedule({ hours_per_day: hours }))).toEqual(["hours_invalid"]);
    for (const hours of [0.25, 7.5, 24]) expect(getScheduleProblems(schedule({ hours_per_day: hours }))).toEqual([]);
  });

  it("need a title and a number of people while nobody is assigned", () => {
    expect(getBookingProblems(draft)).toEqual([]);
    expect(getBookingProblems({ ...draft, member_id: null, title: " " })).toEqual(["title_missing"]);
    expect(getBookingProblems({ ...draft, member_id: null, title: "Designer", count: 21 })).toEqual(["count_invalid"]);
  });

  it("send only what changed", () => {
    const booking = {
      ...schedule(),
      id: "1",
      is_overtime: false,
      member_id: "wang",
      title: "Backend",
      note: "",
    } as TResourceBooking;
    const unchanged = { ...schedule(), is_overtime: false, member_id: "wang", title: "Backend ", note: "" };
    expect(getBookingChanges(booking, unchanged)).toEqual({});
    expect(isScheduleChanged(getBookingChanges(booking, { ...unchanged, note: "Remote" }))).toBe(false);
    const moved = getBookingChanges(booking, { ...unchanged, member_id: null, weekdays: [1] });
    expect(moved).toEqual({ member_id: null, weekdays: [1] });
    expect(isScheduleChanged(moved)).toBe(true);
    expect(isScheduleChanged(getBookingChanges(booking, { ...unchanged, is_overtime: true }))).toBe(true);
  });

  it("are taken back with the old values of what changed, and nothing else", () => {
    const booking = {
      ...schedule(),
      id: "1",
      project_id: "a",
      is_overtime: false,
      is_forced: false,
      member_id: null,
      title: "Backend",
      note: "",
    } as TResourceBooking;
    expect(getUndoValues(booking, { hours_per_day: 4, member_id: "wang", force: true })).toEqual({
      hours_per_day: 8,
      member_id: null,
    });
    expect(getUndoValues(booking, { note: "x", is_overtime: true })).toEqual({ note: "", is_overtime: false });
  });
});

describe("days off", () => {
  it("are those of the calendar", () => {
    expect(isWorkingDay(CALENDAR, "2027-01-01")).toBe(false);
    expect(isWorkingDay(CALENDAR, "2027-01-04")).toBe(true);
    expect(isWorkingDay(CALENDAR, "2027-01-09")).toBe(false);
    expect(isWorkingDay(CALENDAR, "2027-01-16")).toBe(true);
    expect(getSpecialDays(CALENDAR, { from: "2027-01-01", to: "2027-01-31" }).map(({ name }) => name)).toEqual([
      "New Year",
      "Make-up day",
    ]);
    expect(getSpecialDays(CALENDAR, { from: "2027-01-02", to: "2027-01-15" })).toEqual([]);
  });

  it("with one name are one stretch", () => {
    const days = ["2027-02-07", "2027-02-05", "2027-02-06", "2027-02-10"].map((date) => ({ date, name: "Spring" }));
    expect(mergeNamedDays([...days, { date: "2027-02-08", name: "Other" }])).toEqual([
      { from: "2027-02-05", to: "2027-02-07", name: "Spring" },
      { from: "2027-02-08", to: "2027-02-08", name: "Other" },
      { from: "2027-02-10", to: "2027-02-10", name: "Spring" },
    ]);
  });

  it("are named when a schedule leaves them out", () => {
    const booking = { ...schedule({ start_date: "2026-12-28", weekdays: [4, 5, 6] }), is_overtime: false };
    const skipped = getSkippedDays(booking, CALENDAR);
    expect(skipped.daysOff.map(({ date }) => date)).toEqual(["2027-01-01"]);
    expect(skipped.weekdays).toEqual([6]);
    expect(getSkippedDays({ ...booking, is_overtime: true }, CALENDAR)).toEqual({ daysOff: [], weekdays: [] });
  });

  it("alone cannot carry an ordinary booking", () => {
    const newYear = { ...schedule({ start_date: "2027-01-01", end_date: "2027-01-03" }), is_overtime: false };
    expect(isWithoutWorkingDay(newYear, CALENDAR)).toBe(true);
    expect(isWithoutWorkingDay({ ...newYear, is_overtime: true }, CALENDAR)).toBe(false);
    expect(isWithoutWorkingDay({ ...newYear, end_date: "2027-01-04" }, CALENDAR)).toBe(false);
    // another problem, which is named elsewhere
    expect(isWithoutWorkingDay({ ...newYear, weekdays: [3] }, CALENDAR)).toBe(false);
  });
});

const conflict = (date: string, data: Partial<TBookingConflictDay> = {}): TBookingConflictDay => ({
  date,
  taken_hours: 8,
  free_hours: 0,
  requested_hours: 4,
  available_hours: 8,
  absent_hours: 0,
  taken_by: [
    { project_name: "A", managers: ["Chen"], hours: 5, is_this_project: false },
    { project_name: "B", managers: [], hours: 3, is_this_project: true },
  ],
  ...data,
});

describe("conflicts", () => {
  const booking = schedule({ end_date: "2027-01-22" });

  it("that are equal become one stretch, over weekends", () => {
    const dates = getDatesInRange("2027-01-04", "2027-01-15").filter((date) => getIsoWeekday(date) < 6);
    // the server may name the projects in any order
    const { taken_by } = conflict("2027-01-11");
    const [first, ...others] = mergeConflictDays(
      dates.map((date) => conflict(date, date > "2027-01-08" ? { taken_by: taken_by.toReversed() } : {})),
      booking
    );
    expect(others).toEqual([]);
    expect(first).toMatchObject({ from: "2027-01-04", to: "2027-01-15" });
    expect(first.day.taken_by).toHaveLength(2);
  });

  it("are not joined over a day with enough time, or with other numbers", () => {
    const ranges = mergeConflictDays(
      [
        conflict("2027-01-07"),
        conflict("2027-01-04"),
        conflict("2027-01-05"),
        conflict("2027-01-08", { absent_hours: 4, available_hours: 4 }),
      ],
      booking
    );
    expect(ranges.map(({ from, to }) => [from, to])).toEqual([
      ["2027-01-04", "2027-01-05"],
      ["2027-01-07", "2027-01-07"],
      ["2027-01-08", "2027-01-08"],
    ]);
  });

  it("run over holidays when the calendar is known", () => {
    const days = [conflict("2026-12-31"), conflict("2027-01-04")];
    const overNewYear = schedule({ start_date: "2026-12-28" });
    expect(mergeConflictDays(days, overNewYear)).toHaveLength(2);
    expect(mergeConflictDays(days, overNewYear, CALENDAR)).toHaveLength(1);
  });

  it("can be there only because the person is away", () => {
    const away = conflict("2027-01-04", { taken_hours: 0, available_hours: 0, absent_hours: 8, requested_hours: 8 });
    expect(isOnlyAbsence([away])).toBe(true);
    expect(isOnlyAbsence([away, conflict("2027-01-05")])).toBe(false);
    expect(isOnlyAbsence([{ ...away, taken_hours: 1 }])).toBe(false);
    expect(isOnlyAbsence([])).toBe(false);
  });
});
