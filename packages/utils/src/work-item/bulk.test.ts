/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import {
  getBulkProblemItems,
  getBulkProblemKey,
  getBulkUpdatePayload,
  getBulkUpdateProblem,
  getDescendantIds,
} from "./bulk";

describe("getBulkUpdatePayload", () => {
  it("sends only what was chosen", () => {
    expect(getBulkUpdatePayload(["a", "b"], { priority: "high", state_id: undefined })).toEqual({
      issue_ids: ["a", "b"],
      properties: { priority: "high" },
    });
  });

  it("keeps an emptied date and an emptied list of assignees", () => {
    expect(getBulkUpdatePayload(["a"], { target_date: null, assignee_ids: [] })?.properties).toEqual({
      target_date: null,
      assignee_ids: [],
    });
  });

  it("has nothing to send without a change or without work items", () => {
    expect(getBulkUpdatePayload(["a"], {})).toBeUndefined();
    expect(getBulkUpdatePayload(["a"], { add_label_ids: [] })).toBeUndefined();
    expect(getBulkUpdatePayload([], { priority: "high" })).toBeUndefined();
  });
});

describe("getBulkUpdateProblem", () => {
  it("reads the answer of the server", () => {
    expect(getBulkUpdateProblem({ code: "start_after_due_date", error: "…", issue_ids: ["a"] })).toEqual({
      reason: "start_after_due_date",
      issueIds: ["a"],
    });
  });

  it("does not know anything else", () => {
    for (const error of [undefined, "Bad gateway", { code: "other" }, new Error("Network Error")]) {
      expect(getBulkUpdateProblem(error)).toEqual({ reason: "unknown", issueIds: [] });
    }
  });
});

describe("getBulkProblemKey", () => {
  it("explains the two answers that deleting can get", () => {
    const getKey = (code: string) => getBulkProblemKey(getBulkUpdateProblem({ code, error: "…" }).reason);
    expect(getKey("invalid_issue_ids")).toBe("issue.bulk.limit");
    expect(getKey("issues_not_found")).toBe("issue.bulk.problem.issues_not_found");
    expect(getKey("blocked_by_incomplete_issues")).toBe("issue.bulk.problem.blocked_by_incomplete_issues");
  });
});

describe("getBulkProblemItems", () => {
  it("names five and counts the others", () => {
    const ids = ["1", "2", "3", "4", "5", "6", "7"];
    expect(getBulkProblemItems(ids, (id) => `KEY-${id}`)).toEqual({
      names: ["KEY-1", "KEY-2", "KEY-3", "KEY-4", "KEY-5"],
      moreCount: 2,
    });
  });

  it("counts those it cannot name", () => {
    expect(getBulkProblemItems(["1", "2"], (id) => (id === "1" ? "KEY-1" : undefined))).toEqual({
      names: ["KEY-1"],
      moreCount: 1,
    });
  });
});

const issue = (id: string, parentId: string | null, createdBy = "me") => ({
  id,
  parent_id: parentId,
  created_by: createdBy,
});

describe("getDescendantIds", () => {
  it("finds every level, in whatever order the work items are", () => {
    const issues = [issue("a11", "a1"), issue("a1", "a"), issue("a", null), issue("b", null), issue("b1", "b")];
    expect(getDescendantIds(["a"], issues)).toEqual(["a1", "a11"]);
    expect(getDescendantIds(["a11"], issues)).toEqual([]);
  });

  it("leaves out those that were given, and takes none twice", () => {
    const issues = [issue("a", null), issue("a1", "a"), issue("a11", "a1")];
    expect(getDescendantIds(["a", "a1", "a"], issues)).toEqual(["a11"]);
  });

  it("does not need the parent, and ends in a circle", () => {
    expect(getDescendantIds(["gone"], [issue("x", "gone")])).toEqual(["x"]);
    expect(getDescendantIds(["a"], [issue("a", "b"), issue("b", "a")])).toEqual(["b"]);
  });

  it("keeps what others created, with everything under it", () => {
    const issues = [issue("a1", "a"), issue("a2", "a", "other"), issue("a21", "a2"), issue("a11", "a1")];
    expect(getDescendantIds(["a"], issues, "me")).toEqual(["a1", "a11"]);
    expect(getDescendantIds(["a"], issues)).toEqual(["a1", "a2", "a11", "a21"]);
  });
});
