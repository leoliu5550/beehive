/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { buildCalendarWeekSpanLanes, getCalendarIssueDateSpan, shiftCalendarIsoDate } from "./calendar";

describe("getCalendarIssueDateSpan", () => {
  it("computes inclusive total days for start_date and target_date", () => {
    expect(getCalendarIssueDateSpan({ start_date: "2026-12-29", target_date: "2027-01-02" })).toEqual({
      start: "2026-12-29",
      end: "2027-01-02",
      totalDays: 5,
    });
  });

  it("treats single-dated work items as one-day spans", () => {
    expect(getCalendarIssueDateSpan({ start_date: "2026-12-29", target_date: null })).toEqual({
      start: "2026-12-29",
      end: "2026-12-29",
      totalDays: 1,
    });
    expect(getCalendarIssueDateSpan({ start_date: null, target_date: "2027-01-02" })).toEqual({
      start: "2027-01-02",
      end: "2027-01-02",
      totalDays: 1,
    });
  });

  it("returns null when neither date is set", () => {
    expect(getCalendarIssueDateSpan({ start_date: null, target_date: null })).toBeNull();
  });

  it("normalizes inverted dates defensively", () => {
    expect(getCalendarIssueDateSpan({ start_date: "2026-12-31", target_date: "2026-12-29" })).toEqual({
      start: "2026-12-29",
      end: "2026-12-31",
      totalDays: 3,
    });
  });
});

describe("shiftCalendarIsoDate", () => {
  it("shifts dates across month and year boundaries without timezone drift", () => {
    expect(shiftCalendarIsoDate("2026-12-29", 4)).toBe("2027-01-02");
    expect(shiftCalendarIsoDate("2027-01-02", -4)).toBe("2026-12-29");
    expect(shiftCalendarIsoDate("2026-03-01", -1)).toBe("2026-02-28");
  });
});

describe("buildCalendarWeekSpanLanes", () => {
  const weekdaysOnly = ["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01"];
  const fullWeek = [...weekdaysOnly, "2027-01-02", "2027-01-03"];

  it("clips a work item ending on Saturday cleanly when weekends are hidden", () => {
    const lanes = buildCalendarWeekSpanLanes(weekdaysOnly, [
      { id: "a", sequence_id: 1, start_date: "2026-12-29", target_date: "2027-01-02" },
    ]);

    expect(lanes).toHaveLength(1);
    expect(lanes[0]).toHaveLength(1);
    expect(lanes[0][0]).toMatchObject({
      startCol: 1,
      spanCols: 4,
      segmentStartDate: "2026-12-29",
      segmentEndDate: "2027-01-01",
      totalDays: 5,
      continuesBefore: false,
      continuesAfter: true,
    });
  });

  it("spans through Saturday when weekends are shown", () => {
    const lanes = buildCalendarWeekSpanLanes(fullWeek, [
      { id: "a", sequence_id: 1, start_date: "2026-12-29", target_date: "2027-01-02" },
    ]);

    expect(lanes).toHaveLength(1);
    expect(lanes[0][0]).toMatchObject({
      startCol: 1,
      spanCols: 5,
      segmentStartDate: "2026-12-29",
      segmentEndDate: "2027-01-02",
      totalDays: 5,
      continuesBefore: false,
      continuesAfter: false,
    });
  });

  it("packs non-overlapping items into the same lane and overlapping items into separate lanes", () => {
    const lanes = buildCalendarWeekSpanLanes(fullWeek, [
      { id: "long", sequence_id: 1, start_date: "2026-12-28", target_date: "2026-12-31" },
      { id: "after-long", sequence_id: 2, start_date: "2027-01-01", target_date: "2027-01-02" },
      { id: "overlap", sequence_id: 3, start_date: "2026-12-29", target_date: "2026-12-30" },
    ]);

    expect(lanes).toHaveLength(2);
    expect(lanes[0].map((s) => s.item.id)).toEqual(["long", "after-long"]);
    expect(lanes[1].map((s) => s.item.id)).toEqual(["overlap"]);
  });

  it("marks continuesBefore and continuesAfter for items spanning across the entire week", () => {
    const lanes = buildCalendarWeekSpanLanes(fullWeek, [
      { id: "whole", sequence_id: 1, start_date: "2026-12-20", target_date: "2027-01-10" },
    ]);

    expect(lanes[0][0]).toMatchObject({
      startCol: 0,
      spanCols: 7,
      continuesBefore: true,
      continuesAfter: true,
    });
  });
});
