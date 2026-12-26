/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TWorkItemPlan } from "./work-item-hours";
import {
  getHoursInSteps,
  getHoursOfAssignees,
  getMissingDates,
  getPlanGap,
  isPlanningChange,
  isSplitEqually,
  parseEstimatedHours,
  parseHourShares,
  sumTypedHours,
} from "./work-item-hours";

const createPlan = (values: Partial<TWorkItemPlan> = {}): TWorkItemPlan => ({
  estimated_hours: 10,
  is_overtime: false,
  wanted_role: "",
  hour_shares: {},
  start_date: "2027-01-04",
  target_date: "2027-01-08",
  assignee_ids: ["ana"],
  ...values,
});

describe("parseEstimatedHours", () => {
  it("takes quarters of an hour, with a point or a comma", () => {
    expect(parseEstimatedHours("16")).toBe(16);
    expect(parseEstimatedHours(" 0.25 ")).toBe(0.25);
    expect(parseEstimatedHours("1,5")).toBe(1.5);
    expect(parseEstimatedHours(".5")).toBe(0.5);
    expect(parseEstimatedHours("1.")).toBe(1);
    expect(parseEstimatedHours("9999")).toBe(9999);
  });

  it("tells an empty field from one that is not valid", () => {
    expect(parseEstimatedHours("  ")).toBeNull();
    for (const text of ["0", "-1", "1.1", "9999.25", "two", "1e3", ".", "1.2.3"])
      expect(parseEstimatedHours(text)).toBeUndefined();
  });
});

describe("parseEstimatedHours with a very long text", () => {
  it("is not valid when a letter follows many zeros", () => {
    expect(parseEstimatedHours(`${"0".repeat(80_000)}x`)).toBeUndefined();
  });
});

describe("getHoursOfAssignees", () => {
  const getHours = (values: Partial<TWorkItemPlan>) =>
    getHoursOfAssignees(createPlan(values)).map(({ hours }) => hours);

  it("gives everybody the same part", () => {
    expect(getHours({ assignee_ids: ["ana", "ben"] })).toEqual([5, 5]);
  });

  it("takes the shares as weights, so that they follow the total", () => {
    const shares = { assignee_ids: ["ana", "ben"], hour_shares: { ana: 6, ben: 2 } };
    expect(getHours({ ...shares, estimated_hours: 8 })).toEqual([6, 2]);
    expect(getHours({ ...shares, estimated_hours: 16 })).toEqual([12, 4]);
  });

  it("ignores shares of other people than the assignees", () => {
    const hour_shares = { ana: 6, ben: 2 };
    expect(getHours({ assignee_ids: ["ana"], hour_shares })).toEqual([10]);
    expect(getHours({ assignee_ids: ["ana", "cem"], hour_shares })).toEqual([5, 5]);
    expect(isSplitEqually(createPlan({ assignee_ids: ["ana", "cem"], hour_shares }))).toBe(true);
    expect(isSplitEqually(createPlan({ assignee_ids: ["ana", "ben"], hour_shares }))).toBe(false);
  });

  it("is nobody without assignees", () => {
    expect(getHours({ assignee_ids: [] })).toEqual([]);
  });
});

describe("getHoursInSteps", () => {
  it("adds up to the total", () => {
    expect(getHoursInSteps(createPlan({ assignee_ids: ["a", "b", "c"] }))).toEqual([3.5, 3.25, 3.25]);
    expect(getHoursInSteps(createPlan({ assignee_ids: ["a", "b"], hour_shares: { a: 7, b: 3 } }))).toEqual([7, 3]);
  });

  it("leaves nobody without hours", () => {
    const plan = createPlan({ estimated_hours: 1, assignee_ids: ["a", "b", "c"], hour_shares: { a: 98, b: 1, c: 1 } });
    expect(getHoursInSteps(plan)).toEqual([0.5, 0.25, 0.25]);
    expect(getHoursInSteps(createPlan({ estimated_hours: 0.5, assignee_ids: ["a", "b", "c"] }))).toBeNull();
  });
});

describe("sumTypedHours", () => {
  it("knows no sum while a field is empty or not valid", () => {
    expect(sumTypedHours(["1.5", "2"])).toBe(3.5);
    expect(sumTypedHours(["1.5", ""])).toBeNull();
    expect(sumTypedHours(["1.5", "0"])).toBeNull();
  });
});

describe("parseHourShares", () => {
  const ids = ["ana", "ben"];

  it("takes a split that adds up", () => {
    expect(parseHourShares(ids, ["6", "2"], 8)).toEqual({ ana: 6, ben: 2 });
    expect(parseHourShares(ids, ["4", "4"], 8)).toEqual({});
  });

  it("takes nothing while it does not, or while a field is empty or not valid", () => {
    expect(parseHourShares(ids, ["6", "3"], 8)).toBeUndefined();
    expect(parseHourShares(ids, ["8", ""], 8)).toBeUndefined();
    expect(parseHourShares(ids, ["7.9", "0.1"], 8)).toBeUndefined();
  });
});

describe("getPlanGap", () => {
  it("says what is missing once somebody has begun to plan", () => {
    expect(getPlanGap(createPlan())).toBeNull();
    expect(getPlanGap(createPlan({ start_date: null }))).toBe("no_dates");
    expect(getPlanGap(createPlan({ estimated_hours: null }))).toBe("no_hours");
    expect(getPlanGap(createPlan({ assignee_ids: [] }))).toBeNull();
  });

  it("does not ask for hours when nobody is assigned or a date is missing", () => {
    expect(getPlanGap(createPlan({ estimated_hours: null, assignee_ids: [] }))).toBeNull();
    expect(getPlanGap(createPlan({ estimated_hours: null, target_date: null }))).toBeNull();
  });

  it("names the dates", () => {
    expect(getMissingDates({ start_date: null, target_date: null })).toBe("both");
    expect(getMissingDates({ start_date: null, target_date: "2027-01-08" })).toBe("start");
    expect(getMissingDates({ start_date: "2027-01-08", target_date: null })).toBe("due");
    expect(getMissingDates({ start_date: "2027-01-08", target_date: "2027-01-08" })).toBeNull();
  });
});

describe("isPlanningChange", () => {
  it("knows what the planning shows", () => {
    expect(isPlanningChange({ estimated_hours: null })).toBe(true);
    expect(isPlanningChange({ priority: "high", assignee_ids: [] })).toBe(true);
    expect(isPlanningChange({ priority: "high", description_html: "" })).toBe(false);
  });
});
