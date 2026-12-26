/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getComputedDisplayProperties, getIssueDaysOverdue } from "./base";

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(2026, 11, 25, 23, 30));
});

afterEach(() => {
  vi.useRealTimers();
});

describe("getIssueDaysOverdue", () => {
  it("counts calendar days since the due date of open work", () => {
    expect(getIssueDaysOverdue("2026-12-24", "started")).toBe(1);
    expect(getIssueDaysOverdue("2026-11-25", "backlog")).toBe(30);
    expect(getIssueDaysOverdue("2026-12-25", "unstarted")).toBe(0);
  });

  it("is nothing for work that is not late", () => {
    expect(getIssueDaysOverdue("2026-12-26", "started")).toBeUndefined();
    expect(getIssueDaysOverdue(null, "started")).toBeUndefined();
    expect(getIssueDaysOverdue("2026-12-01", "completed")).toBeUndefined();
    expect(getIssueDaysOverdue("2026-12-01", "cancelled")).toBeUndefined();
  });
});

describe("getComputedDisplayProperties", () => {
  it("shows a property that is newer than the saved choice", () => {
    const saved = { key: true, due_date: false };
    expect(getComputedDisplayProperties(saved)).toMatchObject({ due_date: false, estimated_hours: true });
    expect(getComputedDisplayProperties({ ...saved, estimated_hours: false }).estimated_hours).toBe(false);
  });
});
