/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TTargetDateSuggestionCalendar, TWorkItemPlan } from "./work-item-hours";
import {
  getHoursInSteps,
  getHoursOfAssignees,
  getMissingDates,
  getPlanGap,
  getTargetDateChange,
  getWorkItemPlan,
  isPlanningChange,
  isSplitEqually,
  isSuggestedTargetDate,
  parseEstimatedHours,
  parseHourShares,
  suggestTargetDate,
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

describe("suggestTargetDate", () => {
  const calendar: TTargetDateSuggestionCalendar = {
    weekdays: [1, 2, 3, 4, 5],
    daily_hours: 8,
    days: [],
  };

  it("returns null when hours, start date, or calendar working time are missing", () => {
    expect(suggestTargetDate(createPlan({ estimated_hours: null }), calendar)).toBeNull();
    expect(suggestTargetDate(createPlan({ start_date: null }), calendar)).toBeNull();
    expect(suggestTargetDate(createPlan(), undefined)).toBeNull();
    expect(suggestTargetDate(createPlan(), { ...calendar, daily_hours: 0 })).toBeNull();
    expect(suggestTargetDate(createPlan(), { ...calendar, weekdays: [] })).toBeNull();
  });

  it("computes single-day and multi-day working spans", () => {
    // 2027-01-04 is Monday
    expect(suggestTargetDate(createPlan({ estimated_hours: 4, start_date: "2027-01-04" }), calendar)).toBe(
      "2027-01-04"
    );
    expect(suggestTargetDate(createPlan({ estimated_hours: 8, start_date: "2027-01-04" }), calendar)).toBe(
      "2027-01-04"
    );
    expect(suggestTargetDate(createPlan({ estimated_hours: 10, start_date: "2027-01-04" }), calendar)).toBe(
      "2027-01-05"
    );
    expect(suggestTargetDate(createPlan({ estimated_hours: 16, start_date: "2027-01-04" }), calendar)).toBe(
      "2027-01-05"
    );
  });

  it("skips weekends and holidays and counts make-up working days", () => {
    // 2027-01-08 is Friday; 16h = 2 working days -> skips Sat/Sun -> Monday 2027-01-11
    expect(suggestTargetDate(createPlan({ estimated_hours: 16, start_date: "2027-01-08" }), calendar)).toBe(
      "2027-01-11"
    );

    // Holiday on Tuesday 2027-01-05 pushes 16h starting Monday to Wednesday 2027-01-06
    const withHoliday: TTargetDateSuggestionCalendar = {
      ...calendar,
      days: [{ date: "2027-01-05", kind: "off" }],
    };
    expect(suggestTargetDate(createPlan({ estimated_hours: 16, start_date: "2027-01-04" }), withHoliday)).toBe(
      "2027-01-06"
    );

    // Make-up Saturday 2027-01-09 lets 16h starting Friday finish on Saturday
    const withMakeup: TTargetDateSuggestionCalendar = {
      ...calendar,
      days: [{ date: "2027-01-09", kind: "working" }],
    };
    expect(suggestTargetDate(createPlan({ estimated_hours: 16, start_date: "2027-01-08" }), withMakeup)).toBe(
      "2027-01-09"
    );

    // Starting on a Saturday moves day 1 to Monday
    expect(suggestTargetDate(createPlan({ estimated_hours: 8, start_date: "2027-01-09" }), calendar)).toBe(
      "2027-01-11"
    );
  });

  it("counts calendar days in overtime mode", () => {
    expect(
      suggestTargetDate(createPlan({ estimated_hours: 16, start_date: "2027-01-08", is_overtime: true }), calendar)
    ).toBe("2027-01-09");
  });

  it("accounts for multiple assignees, custom hour shares, and per-member daily hours", () => {
    // 2 assignees split 16h equally (8h each) -> 1 working day
    expect(
      suggestTargetDate(
        createPlan({ estimated_hours: 16, start_date: "2027-01-04", assignee_ids: ["ana", "ben"] }),
        calendar
      )
    ).toBe("2027-01-04");

    // Custom shares: ana gets 12h (2 days), ben gets 4h (1 day) -> 2 working days
    expect(
      suggestTargetDate(
        createPlan({
          estimated_hours: 16,
          start_date: "2027-01-04",
          assignee_ids: ["ana", "ben"],
          hour_shares: { ana: 12, ben: 4 },
        }),
        calendar
      )
    ).toBe("2027-01-05");

    // Equal split (8h each), but ana has a 4h/day limit -> ana needs 2 working days
    expect(
      suggestTargetDate(
        createPlan({ estimated_hours: 16, start_date: "2027-01-04", assignee_ids: ["ana", "ben"] }),
        calendar,
        { ana: 4, ben: null }
      )
    ).toBe("2027-01-05");

    // Open position (no assignees) uses total estimated_hours and workspace daily_hours
    expect(
      suggestTargetDate(createPlan({ estimated_hours: 16, start_date: "2027-01-04", assignee_ids: [] }), calendar)
    ).toBe("2027-01-05");
  });
});

describe("getWorkItemPlan", () => {
  it("fills what the work item lacks", () => {
    expect(getWorkItemPlan({ name: "Cabling", estimated_hours: 8 })).toEqual({
      estimated_hours: 8,
      is_overtime: false,
      wanted_role: "",
      hour_shares: {},
      start_date: null,
      target_date: null,
      assignee_ids: [],
    });
  });
});

describe("getTargetDateChange", () => {
  const calendar: TTargetDateSuggestionCalendar = { weekdays: [1, 2, 3, 4, 5], daily_hours: 8, days: [] };
  const suggest = (plan: TWorkItemPlan) => suggestTargetDate(plan, calendar);

  // 8 hours from Monday 2027-01-04, which are suggested to end on that day
  const SUGGESTED = "2027-01-04";
  const CHOSEN = "2027-01-20";
  const plan = (values: Partial<TWorkItemPlan> = {}) =>
    createPlan({ estimated_hours: 8, target_date: SUGGESTED, ...values });

  /** In the dialog, where it is known what was filled in. */
  const inDialog = (before: TWorkItemPlan, changes: Partial<TWorkItemPlan>, autoFilled: string | null) =>
    getTargetDateChange({ before, changes, suggest, autoFilled });
  /** Of a saved work item. */
  const inDetail = (before: TWorkItemPlan, changes: Partial<TWorkItemPlan>) =>
    getTargetDateChange({ before, changes, suggest });
  /** Of a due date that is a suggestion, in both views. */
  const ofSuggestion = (before: TWorkItemPlan, changes: Partial<TWorkItemPlan>) => [
    inDialog(before, changes, before.target_date),
    inDetail(before, changes),
  ];

  it("fills an empty due date when the edit completes hours and start date", () => {
    const noHours = plan({ estimated_hours: null, target_date: null });
    const noStart = plan({ start_date: null, target_date: null });
    for (const edit of [inDetail, (...args: Parameters<typeof inDetail>) => inDialog(...args, null)]) {
      expect(edit(noHours, { estimated_hours: 16 })).toBe("2027-01-05");
      expect(edit(noStart, { start_date: "2027-01-05" })).toBe("2027-01-05");
      expect(edit(plan({ estimated_hours: null, start_date: null, target_date: null }), { estimated_hours: 8 })).toBe(
        undefined
      );
    }
  });

  it("leaves a due date empty that was cleared", () => {
    const cleared = plan({ target_date: null, assignee_ids: ["ana", "ben"] });
    for (const changes of [
      { estimated_hours: 10 },
      { start_date: "2027-01-06" },
      { assignee_ids: ["ana"] },
      { hour_shares: { ana: 6, ben: 2 } },
      { is_overtime: true },
      { estimated_hours: null },
    ]) {
      expect(inDialog(cleared, changes, null)).toBeUndefined();
      expect(inDetail(cleared, changes)).toBeUndefined();
    }
  });

  it("lets a suggestion follow the hours", () => {
    // 80 hours are 10 working days
    expect(ofSuggestion(plan({ estimated_hours: 80, target_date: "2027-01-15" }), { estimated_hours: 8 })).toEqual([
      SUGGESTED,
      SUGGESTED,
    ]);
    expect(ofSuggestion(plan(), { estimated_hours: 7 })).toEqual([undefined, undefined]);
  });

  it("lets a suggestion follow a start date after it", () => {
    expect(ofSuggestion(plan(), { start_date: "2027-01-12" })).toEqual(["2027-01-12", "2027-01-12"]);
  });

  it("lets a suggestion follow assignees, shares and overtime", () => {
    const shared = plan({ estimated_hours: 16, assignee_ids: ["ana", "ben"] });
    expect(ofSuggestion(shared, { hour_shares: { ana: 12, ben: 4 } })).toEqual(["2027-01-05", "2027-01-05"]);

    const split = { ...shared, hour_shares: { ana: 15, ben: 1 }, target_date: "2027-01-05" };
    // the shares of other people than the assignees do not count
    expect(ofSuggestion(split, { assignee_ids: ["ana", "cem"] })).toEqual([SUGGESTED, SUGGESTED]);
    expect(ofSuggestion(split, { assignee_ids: [], hour_shares: {} })).toEqual([undefined, undefined]);

    const weekend = plan({ estimated_hours: 16, start_date: "2027-01-08", target_date: "2027-01-11" });
    expect(ofSuggestion(weekend, { is_overtime: true })).toEqual(["2027-01-09", "2027-01-09"]);
  });

  it("removes a suggestion with the hours or the start date in the dialog, but never a saved one", () => {
    for (const changes of [{ estimated_hours: null }, { start_date: null }])
      expect(ofSuggestion(plan(), changes)).toEqual([null, undefined]);
  });

  it("never touches a due date that was chosen", () => {
    const chosen = plan({ target_date: CHOSEN });
    for (const changes of [
      { estimated_hours: 80 },
      { estimated_hours: null },
      { start_date: "2027-01-06" },
      { start_date: null },
      { assignee_ids: [] },
      { is_overtime: true },
    ]) {
      expect(inDialog(chosen, changes, null)).toBeUndefined();
      // it was filled in once, and changed since
      expect(inDialog(chosen, changes, SUGGESTED)).toBeUndefined();
      expect(inDetail(chosen, changes)).toBeUndefined();
    }
    // the same day as the suggestion, but chosen by hand
    expect(inDialog(plan(), { estimated_hours: 80 }, null)).toBeUndefined();
  });

  it("gives way to a due date in the same edit", () => {
    expect(ofSuggestion(plan(), { estimated_hours: 80, target_date: CHOSEN })).toEqual([undefined, undefined]);
    expect(ofSuggestion(plan(), { estimated_hours: 80, target_date: null })).toEqual([undefined, undefined]);
  });

  it("leaves the due date alone when nothing can be suggested, unless the start date is after it", () => {
    const edit = { before: plan(), suggest: () => null };
    const noDate = { ...edit, before: plan({ estimated_hours: null, target_date: null }), autoFilled: null };
    expect(getTargetDateChange({ ...noDate, changes: { estimated_hours: 8 } })).toBeUndefined();
    expect(getTargetDateChange({ ...edit, changes: { estimated_hours: 80 } })).toBeUndefined();
    expect(getTargetDateChange({ ...edit, changes: { estimated_hours: 80 }, autoFilled: SUGGESTED })).toBeUndefined();
    expect(getTargetDateChange({ ...edit, changes: { start_date: "2027-01-12" }, autoFilled: SUGGESTED })).toBeNull();
  });

  it("tells a suggestion from a due date that was chosen", () => {
    expect(isSuggestedTargetDate({ before: plan(), suggest })).toBe(true);
    expect(isSuggestedTargetDate({ before: plan({ target_date: CHOSEN }), suggest })).toBe(false);
    expect(isSuggestedTargetDate({ before: plan({ target_date: null }), suggest: () => null })).toBe(false);
    expect(isSuggestedTargetDate({ before: plan(), suggest, autoFilled: SUGGESTED })).toBe(true);
    expect(isSuggestedTargetDate({ before: plan(), suggest, autoFilled: null })).toBe(false);
    expect(isSuggestedTargetDate({ before: plan({ target_date: null }), suggest, autoFilled: null })).toBe(false);
  });
});
