/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getWorkItemActivityText } from "./activity";

describe("getWorkItemActivityText", () => {
  it("tells a value that was set from one that was taken away", () => {
    expect(getWorkItemActivityText({ field: "assignees", old_value: "", new_value: "Ana" })).toEqual({
      key: "text.assignee_set",
      value: "Ana",
      valueType: "user",
    });
    expect(getWorkItemActivityText({ field: "assignees", old_value: "Ana", new_value: "" })).toEqual({
      key: "text.assignee_removed",
      value: "Ana",
      valueType: "user",
    });
    expect(getWorkItemActivityText({ field: "target_date", old_value: "2026-01-02", new_value: null })).toEqual({
      key: "text.due_date_removed",
      value: undefined,
      valueType: "date",
    });
  });

  it("tells about the estimated hours, overtime and who is wanted", () => {
    expect(getWorkItemActivityText({ field: "estimated_hours", old_value: "8", new_value: "16.5" })).toEqual({
      key: "text.hours_set",
      value: "16.5",
      valueType: "hours",
    });
    expect(getWorkItemActivityText({ field: "estimated_hours", old_value: "8", new_value: "" })).toEqual({
      key: "text.hours_removed",
      value: undefined,
      valueType: "hours",
    });
    const getKey = (field: string, new_value: string) => getWorkItemActivityText({ field, new_value }).key;
    for (const value of ["true", "True"]) expect(getKey("is_overtime", value)).toBe("text.overtime_on");
    for (const value of ["false", "False", ""]) expect(getKey("is_overtime", value)).toBe("text.overtime_off");
    expect(getKey("wanted_role", "system_engineer")).toBe("text.wanted_engineer_set");
    expect(getKey("wanted_role", "")).toBe("text.wanted_role_removed");
  });

  it("names the cycle that a work item was taken out of", () => {
    const activity = { field: "cycles", verb: "deleted", old_value: "Sprint 1", new_value: "" };
    expect(getWorkItemActivityText(activity)).toEqual({
      key: "text.cycle_removed",
      value: "Sprint 1",
      valueType: "cycle",
    });
  });

  it("knows a new work item with and without a field", () => {
    for (const field of [null, "None", "issue"])
      expect(getWorkItemActivityText({ field, verb: "created" }).key).toBe("text.created");
    expect(getWorkItemActivityText({ field: null, verb: "deleted" }).key).toBe("text.deleted");
  });

  it("has a text for what it does not know", () => {
    expect(getWorkItemActivityText({ field: "something_new", verb: "updated" }).key).toBe("text.updated");
    expect(getWorkItemActivityText({ field: "inbox", verb: "9" }).key).toBe("text.intake_updated");
  });
});
