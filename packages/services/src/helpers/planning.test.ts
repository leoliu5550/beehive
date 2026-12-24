/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, describe, expect, it, vi } from "vitest";
import type { TBookingSchedule, TPlanningDay, TResourceBooking } from "@plane/types";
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
  getPosition,
  getProjectShares,
  getScheduleProblems,
  getStartOfWeek,
  getTimelineColumns,
  getWeekdayRuns,
  hasMonthLabel,
  isBookedOn,
  isScheduleChanged,
  shiftOverview,
  shiftTimeline,
  sumDays,
  toLocalDate,
  toPlainDate,
} from "./planning";

const schedule = (data: Partial<TBookingSchedule> = {}): TBookingSchedule => ({
  start_date: "2027-01-04",
  end_date: "2027-01-08",
  weekdays: [1, 2, 3, 4, 5],
  hours_per_day: 8,
  ...data,
});

const day = (byProject: Record<string, number>): TPlanningDay => ({
  hours: Object.values(byProject).reduce((sum, hours) => sum + hours, 0),
  by_project: byProject,
});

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

  it("find the start of the week for each first day", () => {
    expect(getStartOfWeek("2027-01-01", 1)).toBe("2026-12-28");
    expect(getStartOfWeek("2027-01-01", 0)).toBe("2026-12-27");
    expect(getStartOfWeek("2027-01-03", 0)).toBe("2027-01-03");
    expect(getStartOfWeek("2027-01-03", 1)).toBe("2026-12-28");
  });

  it("add months without skipping short ones", () => {
    expect(addMonths("2027-01-31", 1)).toBe("2027-02-01");
    expect(addMonths("2027-01-15", -1)).toBe("2026-12-01");
  });
});

describe("columns", () => {
  it("of the timeline", () => {
    const days = getTimelineColumns("day", "2027-01-01", 1);
    expect(days).toHaveLength(14);
    expect(days[0]).toEqual({ from: "2026-12-28", to: "2026-12-28" });

    const weeks = getTimelineColumns("week", "2027-01-01", 1);
    expect(weeks).toHaveLength(12);
    expect(weeks[0]).toEqual({ from: "2026-12-28", to: "2027-01-03" });

    const months = getTimelineColumns("month", "2026-12-24", 1);
    expect(months).toHaveLength(6);
    expect(months[0]).toEqual({ from: "2026-12-01", to: "2026-12-31" });
    expect(months[2]).toEqual({ from: "2027-02-01", to: "2027-02-28" });
  });

  it("of a week and of a month cut into weeks", () => {
    expect(getOverviewColumns("week", "2027-01-06", 1).map((column) => column.from)).toEqual(
      getDatesInRange("2027-01-04", "2027-01-10")
    );
    expect(getOverviewColumns("month", "2027-01-31", 1)).toEqual([
      { from: "2027-01-01", to: "2027-01-03" },
      { from: "2027-01-04", to: "2027-01-10" },
      { from: "2027-01-11", to: "2027-01-17" },
      { from: "2027-01-18", to: "2027-01-24" },
      { from: "2027-01-25", to: "2027-01-31" },
    ]);
  });

  it("move back and forward", () => {
    expect(shiftTimeline("day", "2027-01-01", -1)).toBe("2026-12-25");
    expect(shiftTimeline("week", "2027-01-01", 1)).toBe("2027-01-29");
    expect(shiftTimeline("month", "2026-12-24", 1)).toBe("2027-03-01");
    expect(shiftOverview("week", "2027-01-01", 1)).toBe("2027-01-08");
    expect(shiftOverview("month", "2027-01-31", 1)).toBe("2027-02-01");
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
    const bookings = [schedule({ end_date: "2027-01-31", weekdays: [1, 2, 3] }), schedule({ hours_per_day: 0.25 })];
    expect(getBookedHours(bookings, "2027-01-04", "2027-01-10")).toBe(3 * 8 + 5 * 0.25);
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

describe("column headings", () => {
  it("name the month first and where it changes", () => {
    const columns = getTimelineColumns("day", "2026-12-24", 0);
    const named = columns.filter((column, index) => hasMonthLabel(column.from, index)).map((column) => column.from);
    expect(named).toEqual(["2026-12-20", "2027-01-01"]);
  });
});

describe("load", () => {
  const FROM = "2027-01-04";
  const TO = "2027-01-10";
  const week = (hours: number) =>
    Object.fromEntries(getDatesInRange(FROM, "2027-01-08").map((date) => [date, day({ a: hours })]));

  it("sums days per project within the range", () => {
    const days = { "2027-01-03": day({ a: 8 }), "2027-01-04": day({ a: 4, b: 4 }), "2027-01-05": day({ b: 2.5 }) };
    expect(sumDays(days, FROM, TO)).toEqual({ hours: 10.5, by_project: { a: 4, b: 6.5 } });
  });

  it("tells who is free, partly free and full", () => {
    expect(getLoad({}, FROM, TO, 8)).toEqual({ status: "free", freeHours: 40, overbookedDates: [] });
    expect(getLoad(week(6), FROM, TO, 8)).toEqual({ status: "partial", freeHours: 10, overbookedDates: [] });
    expect(getLoad(week(8), FROM, TO, 8)).toEqual({ status: "full", freeHours: 0, overbookedDates: [] });
  });

  it("reports one overbooked day even when the week has time left", () => {
    expect(getLoad({ "2027-01-05": day({ a: 8, b: 1 }) }, FROM, TO, 8)).toEqual({
      status: "over",
      freeHours: 32,
      overbookedDates: ["2027-01-05"],
    });
  });

  it("does not make up for a weekday with hours on a weekend", () => {
    const days = { ...week(8), "2027-01-08": day({}), "2027-01-09": day({ a: 8 }) };
    expect(getLoad(days, FROM, TO, 8)).toMatchObject({ status: "partial", freeHours: 8 });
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
    expect(getDefaultRange("2027-01-06")).toEqual({ from: "2027-01-06", to: "2027-01-08" });
    expect(getDefaultRange("2027-01-02")).toEqual({ from: "2027-01-04", to: "2027-01-08" });
    expect(getDefaultRange("2027-01-03")).toEqual({ from: "2027-01-04", to: "2027-01-08" });
  });

  it("start on weekdays that the range has", () => {
    expect(getDefaultWeekdays({ from: "2027-01-04", to: "2027-01-10" })).toEqual([1, 2, 3, 4, 5]);
    expect(getDefaultWeekdays({ from: "2027-01-09", to: "2027-01-09" })).toEqual([6]);
    expect(getDefaultWeekdays({ from: "2027-01-09", to: "2027-01-10" })).toEqual([6, 7]);
  });

  const draft = { ...schedule(), member_id: "wang", title: "", note: "", count: 1 };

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
    const booking = { ...schedule(), id: "1", member_id: "wang", title: "Backend", note: "" } as TResourceBooking;
    const unchanged = { ...schedule(), member_id: "wang", title: "Backend ", note: "" };
    expect(getBookingChanges(booking, unchanged)).toEqual({});
    expect(isScheduleChanged(getBookingChanges(booking, { ...unchanged, note: "Remote" }))).toBe(false);
    const moved = getBookingChanges(booking, { ...unchanged, member_id: null, weekdays: [1] });
    expect(moved).toEqual({ member_id: null, weekdays: [1] });
    expect(isScheduleChanged(moved)).toBe(true);
  });
});
