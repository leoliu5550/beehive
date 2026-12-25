/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getRelationActivityParts, isRelationActivity } from "./relation-activity";

const t = (key: string, values?: Record<string, string>) => `${key}: ${values?.other} before ${values?.issue}.`;

describe("isRelationActivity", () => {
  it("knows the four relations", () => {
    for (const field of ["blocked_by", "blocking", "relates_to", "duplicate"])
      expect(isRelationActivity({ field })).toBe(true);
    expect(isRelationActivity({ field: "state" })).toBe(false);
    expect(isRelationActivity({ field: null })).toBe(false);
  });
});

describe("getRelationActivityParts", () => {
  it("splits the text at the work items, in the order of the language", () => {
    expect(getRelationActivityParts({ field: "blocked_by", old_value: "" }, t)).toEqual([
      { type: "text", text: "issue.activity.relation.blocked_by.added: " },
      { type: "other" },
      { type: "text", text: " before " },
      { type: "issue" },
      { type: "text", text: "." },
    ]);
  });

  it("tells a removed relation from an added one, whatever the relation is", () => {
    const getText = (field: string, old_value: string | null) => getRelationActivityParts({ field, old_value }, t)[0];
    expect(getText("duplicate", null)).toEqual({ type: "text", text: "issue.activity.relation.duplicate.added: " });
    expect(getText("blocking", "WMS-1")).toEqual({ type: "text", text: "issue.activity.relation.blocking.removed: " });
  });

  it("says nothing about other activities", () => {
    expect(getRelationActivityParts({ field: "state", old_value: "" }, t)).toEqual([]);
  });
});
