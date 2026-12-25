/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TCalendarImportDay, TWorkCalendar, TWorkingTime } from "@plane/types";
import {
  DEFAULT_WORKING_TIME,
  MAX_CALENDAR_FILE_BYTES,
  getCalendarFileProblem,
  getCalendarImportProblem,
  getClockTimeOptions,
  getDailyWorkingHours,
  getFirstImportedDate,
  getWorkingHoursBetween,
  getWorkingTime,
  getWorkingTimeProblems,
  getYearRange,
  groupImportDays,
  isSameWorkingTime,
  isWorkedDate,
  sortCalendarDays,
} from "./work-calendar";

const week = (changes: Partial<TWorkingTime> = {}): TWorkingTime => ({ ...DEFAULT_WORKING_TIME, ...changes });

const day = (date: string, change: TCalendarImportDay["change"]): TCalendarImportDay => ({
  date,
  change,
  kind: "off",
  name: "",
});

describe("getClockTimeOptions", () => {
  it("has every half hour, and other times that are in use", () => {
    const options = getClockTimeOptions("08:15", "09:00", null);
    expect(options).toHaveLength(49);
    expect(options.slice(0, 2)).toEqual(["00:00", "00:30"]);
    expect(options.at(-1)).toBe("23:30");
    expect(options.indexOf("08:15")).toBe(options.indexOf("08:00") + 1);
  });
});

describe("working hours", () => {
  it("leaves out lunch", () => {
    expect(getDailyWorkingHours(week())).toBe(8);
    expect(getDailyWorkingHours(week({ lunch_start: null, lunch_end: null }))).toBe(9);
  });

  it("counts only what lies in the working time", () => {
    expect(getWorkingHoursBetween(week(), "06:00", "10:30")).toBe(1.5);
    expect(getWorkingHoursBetween(week(), "11:00", "14:00")).toBe(2);
    expect(getWorkingHoursBetween(week(), "12:00", "13:00")).toBe(0);
    expect(getWorkingHoursBetween(week(), "19:00", "20:00")).toBe(0);
  });
});

describe("getWorkingTimeProblems", () => {
  it("accepts the defaults, a week without lunch and lunch at the edge", () => {
    expect(getWorkingTimeProblems(week())).toEqual([]);
    expect(getWorkingTimeProblems(week({ lunch_start: null, lunch_end: null }))).toEqual([]);
    expect(getWorkingTimeProblems(week({ lunch_start: "09:00", lunch_end: "10:00" }))).toEqual([]);
  });

  it("says what is wrong", () => {
    expect(getWorkingTimeProblems(week({ weekdays: [] }))).toEqual(["weekdays_missing"]);
    expect(getWorkingTimeProblems(week({ day_end: "09:00" }))).toEqual(["end_before_start"]);
    expect(getWorkingTimeProblems(week({ lunch_end: "12:00" }))).toEqual(["lunch_invalid"]);
    expect(getWorkingTimeProblems(week({ lunch_start: "08:30" }))).toEqual(["lunch_invalid"]);
    expect(getWorkingTimeProblems(week({ lunch_start: "09:00", lunch_end: "18:00" }))).toEqual(["no_hours"]);
  });
});

describe("getWorkingTime", () => {
  it("keeps only what can be saved", () => {
    const calendar: TWorkCalendar = { ...week(), daily_hours: 8, days: [] };
    expect(getWorkingTime(calendar)).toEqual(DEFAULT_WORKING_TIME);
    expect(isSameWorkingTime(getWorkingTime(calendar), week())).toBe(true);
    expect(isSameWorkingTime(week({ weekdays: [1] }), week())).toBe(false);
    expect(isSameWorkingTime(week({ lunch_start: null, lunch_end: null }), week())).toBe(false);
  });
});

describe("isWorkedDate", () => {
  it("lets a special day win over the week", () => {
    const calendar = {
      weekdays: week().weekdays,
      days: [
        { date: "2027-01-01", kind: "off" as const },
        { date: "2027-01-02", kind: "working" as const },
      ],
    };
    // Friday, Saturday, Sunday, Monday
    expect(
      ["2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04"].map((date) => isWorkedDate(calendar, date))
    ).toEqual([false, true, false, true]);
  });
});

describe("days of an import", () => {
  const days = [
    day("2027-03-01", "new"),
    day("2027-01-01", "same"),
    day("2027-02-01", "changed"),
    day("2027-02-28", "new"),
  ];

  it("groups them by what happens, by date", () => {
    const groups = groupImportDays(days);
    expect(groups.new.map(({ date }) => date)).toEqual(["2027-02-28", "2027-03-01"]);
    expect(groups.changed).toHaveLength(1);
    expect(groups.same).toHaveLength(1);
    expect(sortCalendarDays(days)[0].date).toBe("2027-01-01");
  });

  it("finds the first one that is not there yet", () => {
    expect(getFirstImportedDate(days)).toBe("2027-02-01");
    expect(getFirstImportedDate([day("2027-01-01", "same")])).toBeUndefined();
  });
});

describe("files", () => {
  it("are checked before they are sent", () => {
    expect(getCalendarFileProblem({ name: "holidays.ICS", size: 10 })).toBeNull();
    expect(getCalendarFileProblem({ name: "days.csv", size: MAX_CALENDAR_FILE_BYTES })).toBeNull();
    expect(getCalendarFileProblem({ name: "days.csv", size: MAX_CALENDAR_FILE_BYTES + 1 })).toBe("size");
    expect(getCalendarFileProblem({ name: "days.csv.xlsx", size: 10 })).toBe("type");
  });

  it("have a reason when the server refuses them", () => {
    expect(getCalendarImportProblem({ code: "FILE_TOO_LARGE" })).toBe("size");
    expect(getCalendarImportProblem({ code: "TOO_MANY_DAYS" })).toBe("too_many_days");
    expect(getCalendarImportProblem({ code: "UNREADABLE_FILE" })).toBe("unreadable");
    expect(getCalendarImportProblem(undefined)).toBeNull();
  });
});

it("getYearRange has the whole year", () => {
  expect(getYearRange(2027)).toEqual({ from: "2027-01-01", to: "2027-12-31" });
});
