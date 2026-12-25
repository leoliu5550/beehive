/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getDateLanguage, setDateLanguage } from "./date-language";
import {
  calculateTimeAgo,
  calculateTimeAgoShort,
  formatDateRange,
  renderFormattedDate,
  renderFormattedDateWithoutYear,
  renderFormattedPayloadDate,
  renderFormattedTime,
} from "./datetime";

const NOW = new Date(2026, 11, 25, 12, 0, 0);
const ago = (minutes: number) => new Date(NOW.getTime() - minutes * 60 * 1000);

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
});

afterEach(() => {
  setDateLanguage("en");
  vi.useRealTimers();
});

describe("dates in English", () => {
  it("stay as they were", () => {
    expect(renderFormattedDate("2027-01-05")).toBe("Jan 05, 2027");
    expect(renderFormattedDate("2027-01-05", "MMM, yyyy")).toBe("Jan, 2027");
    expect(renderFormattedDateWithoutYear("2027-01-05")).toBe("Jan 05");
    expect(renderFormattedTime(new Date(2026, 11, 25, 13, 5), "12-hour")).toBe("01:05 PM");
    expect(calculateTimeAgo(ago(7))).toBe("7 minutes ago");
    expect(calculateTimeAgo(ago(0))).toBe("less than a minute ago");
    expect(calculateTimeAgo(ago(120))).toBe("about 2 hours ago");
    expect(calculateTimeAgoShort(ago(7))).toBe("7m ago");
    expect(calculateTimeAgoShort(ago(60 * 24 * 45))).toBe("1mo ago");
    expect(formatDateRange(new Date(2026, 11, 7), new Date(2026, 11, 28))).toBe("Dec 07 - 28, 2026");
  });
});

describe("dates in Traditional Chinese", () => {
  beforeEach(() => setDateLanguage("zh-TW"));

  it("are written the way of the language", () => {
    expect(renderFormattedDate("2026-12-27")).toBe("2026年12月27日");
    expect(renderFormattedDate("2027-01-05", "MMM")).toBe("1月");
    expect(renderFormattedDateWithoutYear("2026-12-27")).toBe("12月27日");
    expect(renderFormattedDate(new Date(2026, 11, 25, 12, 1), "MMM d, yyyy h:mma")).toBe("2026年12月25日 下午12:01");
  });

  it("keep tokens that consist of numbers", () => {
    expect(renderFormattedDate("2026-12-27", "yyyy/MM/dd")).toBe("2026/12/27");
    expect(renderFormattedTime(new Date(2026, 11, 25, 13, 5))).toBe("13:05");
  });

  it("say how long ago something was", () => {
    expect(calculateTimeAgo(ago(7))).toBe("7 分鐘前");
    expect(calculateTimeAgo(ago(0))).toBe("現在");
    expect(calculateTimeAgo(ago(120))).toBe("2 小時前");
    expect(calculateTimeAgo(ago(60 * 24 * 3))).toBe("3 天前");
    expect(calculateTimeAgo(ago(-60 * 24 * 3))).toBe("3 天後");
    expect(calculateTimeAgo(ago(60 * 24 * 800))).toBe("2 年前");
    expect(calculateTimeAgoShort(ago(7))).toBe("7 分鐘前");
  });

  it("say the year of a range once", () => {
    expect(formatDateRange(new Date(2026, 11, 7), new Date(2026, 11, 28))).toBe("2026年12月7日 – 12月28日");
    expect(formatDateRange(new Date(2026, 11, 7), new Date(2027, 0, 3))).toBe("2026年12月7日 – 2027年1月3日");
    expect(formatDateRange(new Date(2026, 11, 7), null)).toBe("2026年12月7日");
  });

  it("never change what is sent to the API", () => {
    expect(renderFormattedPayloadDate("2026-12-27")).toBe("2026-12-27");
    expect(renderFormattedPayloadDate(new Date(2026, 11, 27))).toBe("2026-12-27");
  });

  it("are empty for a missing or broken date", () => {
    expect(renderFormattedDate(null)).toBeUndefined();
    expect(renderFormattedDate("no date")).toBeUndefined();
    expect(renderFormattedDateWithoutYear("")).toBe("");
    expect(calculateTimeAgo(null)).toBe("");
  });
});

describe("setDateLanguage", () => {
  it("knows the codes of the app and falls back to English", () => {
    setDateLanguage("ua");
    expect(getDateLanguage()).toBe("uk");
    expect(calculateTimeAgo(ago(7))).toBe("7 хвилин тому");
    setDateLanguage("de");
    expect(formatDateRange(new Date(2026, 11, 7), new Date(2026, 11, 28))).toBe("7. Dez. – 28. Dez. 2026");
    setDateLanguage("xx");
    expect(renderFormattedDate("2026-12-27")).toBe("Dec 27, 2026");
  });
});
