/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { formatGitlabDuration, parseGitlabDuration } from "./gitlab-duration";

const HOUR = 3600;
const DAY = 8 * HOUR;
const WEEK = 5 * DAY;
const MONTH = 4 * WEEK;

describe("formatGitlabDuration", () => {
  it.each([
    [0, "0m"],
    [60, "1m"],
    [90 * 60, "1h 30m"],
    [DAY, "1d"],
    [WEEK + 2 * DAY + 3 * HOUR + 30 * 60, "1w 2d 3h 30m"],
    [MONTH, "1mo"],
    [14 * MONTH + 3 * WEEK, "14mo 3w"],
    [-(DAY + 60), "-1d 1m"],
    [90, "1m 30s"],
  ])("formats %d as %j", (seconds, expected) => {
    expect(formatGitlabDuration(seconds)).toBe(expected);
  });
});

describe("parseGitlabDuration", () => {
  it.each([
    ["1w 2d 3h 30m", WEEK + 2 * DAY + 3 * HOUR + 30 * 60],
    ["1mo", MONTH],
    ["1mo1m", MONTH + 60],
    ["1h30m", 90 * 60],
    ["  2 H  15 M ", 135 * 60],
    ["30m 1h", 90 * 60],
    ["90m", 90 * 60],
    ["-1h 30m", -90 * 60],
    ["- 30m", -30 * 60],
    ["0h", 0],
    ["-0h", 0],
  ])("parses %j", (text, expected) => {
    expect(parseGitlabDuration(text)).toBe(expected);
  });

  it.each([
    "",
    " ",
    "-",
    "30",
    "h",
    "1x",
    "1.5h",
    "30s",
    "1h 30",
    "1h -30m",
    "--1h",
    "+1h",
    "1h, 30m",
    "99999999999999999mo",
  ])("rejects %j", (text) => {
    expect(parseGitlabDuration(text)).toBeNull();
  });

  it.each([
    ["digits without a unit", "0".repeat(100_000)],
    ["digits before a bad character", `${"0".repeat(100_000)}x`],
    ["spaces between a count and a bad character", `1${" ".repeat(100_000)}x`],
    ["spaces after a minus", `-${" ".repeat(100_000)}x`],
    ["valid parts before a bad character", `${"1h ".repeat(30_000)}x`],
  ])("rejects a long run of %s", (_, text) => {
    expect(parseGitlabDuration(text)).toBeNull();
  });

  it("reads back what the formatter writes", () => {
    for (const seconds of [60, 59 * 60, 7 * HOUR + 60, 4 * DAY, 3 * WEEK + 60, 25 * MONTH + DAY, -90 * 60]) {
      expect(parseGitlabDuration(formatGitlabDuration(seconds))).toBe(seconds);
    }
  });
});
