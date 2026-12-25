/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TAbsence, TAbsenceTime, TWorkCalendar } from "@plane/types";
import type { TAbsenceDraft } from "./absence";
import {
  getAbsenceHours,
  getAbsenceKind,
  getAbsencePayload,
  getAbsenceProblems,
  getAbsenceTime,
  getHalfDays,
  getUpcomingAbsences,
  isSameAbsenceTime,
  setAbsenceDate,
  sortAbsences,
} from "./absence";
import { DEFAULT_WORKING_TIME } from "./work-calendar";

const WITHOUT_LUNCH = { ...DEFAULT_WORKING_TIME, lunch_start: null, lunch_end: null };

const draft = (changes: Partial<TAbsenceDraft> = {}): TAbsenceDraft => ({
  kind: "whole_day",
  startDate: "2027-01-04",
  endDate: "2027-01-04",
  startTime: "09:00",
  endTime: "18:00",
  ...changes,
});

const time = (changes: Partial<TAbsenceTime> = {}): TAbsenceTime => ({
  start_date: "2027-01-04",
  end_date: "2027-01-04",
  start_time: null,
  end_time: null,
  ...changes,
});

const absence = (id: string, changes: Partial<TAbsenceTime>): TAbsence => ({
  ...time(changes),
  id,
  member_id: "m",
  hours: 8,
  may_change: true,
});

describe("shortcuts", () => {
  it("are the times before and after lunch", () => {
    expect(getHalfDays(DEFAULT_WORKING_TIME)).toEqual({
      morning: { start: "09:00", end: "12:00" },
      afternoon: { start: "13:00", end: "18:00" },
    });
  });

  it("do not exist without lunch, or when lunch is at the edge", () => {
    expect(getHalfDays(WITHOUT_LUNCH)).toEqual({ morning: null, afternoon: null });
    expect(getHalfDays({ ...DEFAULT_WORKING_TIME, day_start: "12:00" }).morning).toBeNull();
  });

  it("are recognized in a saved absence", () => {
    const kind = (start_time: string | null, end_time: string | null, week = DEFAULT_WORKING_TIME) =>
      getAbsenceKind({ start_time, end_time }, week);
    expect(kind(null, null)).toBe("whole_day");
    expect(kind("09:00", "12:00")).toBe("morning");
    expect(kind("13:00", "18:00")).toBe("afternoon");
    expect(kind("09:00", "12:30")).toBe("custom");
    expect(kind("09:00", "12:00", WITHOUT_LUNCH)).toBe("custom");
  });
});

describe("payload", () => {
  it("has the times of the chosen kind", () => {
    const times = (changes: Partial<TAbsenceDraft>) => {
      const { start_time, end_time } = getAbsenceTime(draft(changes), DEFAULT_WORKING_TIME);
      return [start_time, end_time];
    };
    expect(times({})).toEqual([null, null]);
    expect(times({ kind: "morning" })).toEqual(["09:00", "12:00"]);
    expect(times({ kind: "afternoon" })).toEqual(["13:00", "18:00"]);
    expect(times({ kind: "custom", startTime: "10:00", endTime: "11:30" })).toEqual(["10:00", "11:30"]);
  });

  it("falls back to the times of the form when the halves are gone", () => {
    expect(getAbsenceTime(draft({ kind: "morning" }), WITHOUT_LUNCH)).toMatchObject({
      start_time: "09:00",
      end_time: "18:00",
    });
  });

  it("names the person only when given", () => {
    expect(getAbsencePayload(draft(), DEFAULT_WORKING_TIME, "m")).toEqual({ ...time(), member_id: "m" });
    expect(getAbsencePayload(draft(), DEFAULT_WORKING_TIME)).toEqual(time());
  });

  it("is compared field by field", () => {
    expect(isSameAbsenceTime(absence("a", {}), time())).toBe(true);
    expect(isSameAbsenceTime(time(), time({ end_date: "2027-01-05" }))).toBe(false);
    expect(isSameAbsenceTime(time(), time({ start_time: "09:00", end_time: "12:00" }))).toBe(false);
  });
});

describe("getAbsenceProblems", () => {
  it("allows a year, but not more", () => {
    expect(getAbsenceProblems(time({ start_date: "2027-01-01", end_date: "2028-01-01" }))).toEqual([]);
    expect(getAbsenceProblems(time({ start_date: "2027-01-01", end_date: "2028-01-02" }))).toEqual(["range_too_long"]);
  });

  it("needs dates and times in order", () => {
    expect(getAbsenceProblems(time({ start_date: "" }))).toEqual(["range_missing"]);
    expect(getAbsenceProblems(time({ end_date: "2027-01-03" }))).toEqual(["range_missing"]);
    expect(getAbsenceProblems(time({ start_time: "12:00", end_time: "12:00" }))).toEqual(["time_invalid"]);
  });
});

describe("getAbsenceHours", () => {
  const calendar: TWorkCalendar = {
    ...DEFAULT_WORKING_TIME,
    daily_hours: 8,
    days: [
      { id: "1", date: "2027-01-01", kind: "off", name: "New Year" },
      { id: "2", date: "2027-01-09", kind: "working", name: "" },
    ],
  };

  it("skips weekends and holidays, and counts extra working days", () => {
    // Friday (holiday) to the Saturday after (worked): Monday to Friday and that Saturday
    expect(getAbsenceHours(time({ start_date: "2027-01-01", end_date: "2027-01-09" }), calendar)).toBe(48);
    expect(getAbsenceHours(time({ start_date: "2027-01-01", end_date: "2027-01-03" }), calendar)).toBe(0);
  });

  it("has none outside the working time, which is still a valid absence", () => {
    const evening = time({ start_time: "19:00", end_time: "21:00" });
    expect(getAbsenceProblems(evening)).toEqual([]);
    expect(getAbsenceHours(evening, calendar)).toBe(0);
    // only the part from 09:00 on
    expect(getAbsenceHours(time({ start_time: "07:00", end_time: "10:30" }), calendar)).toBe(1.5);
  });

  it("takes the times on each day, without lunch", () => {
    const days = { start_date: "2027-01-04", end_date: "2027-01-05" };
    expect(getAbsenceHours(time({ ...days, start_time: "11:00", end_time: "14:30" }), calendar)).toBe(5);
  });
});

describe("setAbsenceDate", () => {
  it("keeps a single day a single day", () => {
    expect(setAbsenceDate(draft(), "startDate", "2027-01-02")).toEqual({
      startDate: "2027-01-02",
      endDate: "2027-01-02",
    });
  });

  it("never lets the first day be after the last", () => {
    const week = draft({ endDate: "2027-01-08" });
    expect(setAbsenceDate(week, "startDate", "2027-01-05").endDate).toBe("2027-01-08");
    expect(setAbsenceDate(week, "startDate", "2027-01-10").endDate).toBe("2027-01-10");
    expect(setAbsenceDate(week, "endDate", "2027-01-01").startDate).toBe("2027-01-01");
    expect(setAbsenceDate(week, "endDate", "2027-01-06").startDate).toBe("2027-01-04");
  });
});

describe("order", () => {
  const morning = absence("morning", { start_time: "09:00", end_time: "12:00" });
  const whole = absence("whole", {});
  const earlier = absence("earlier", { start_date: "2027-01-01", end_date: "2027-01-02" });
  const running = absence("running", { start_date: "2026-12-30", end_date: "2027-01-03" });

  it("is by time, whole days first", () => {
    expect(sortAbsences([morning, whole, earlier]).map(({ id }) => id)).toEqual(["earlier", "whole", "morning"]);
  });

  it("has only what is not over, including what already began", () => {
    expect(getUpcomingAbsences([morning, earlier, running], "2027-01-03").map(({ id }) => id)).toEqual([
      "running",
      "morning",
    ]);
  });
});
