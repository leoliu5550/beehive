/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getCsvFileName, toCsv } from "./csv";

const lines = (rows: Parameters<typeof toCsv>[0]) => toCsv(rows).slice(1).split("\r\n");

describe("toCsv", () => {
  it("starts with the byte order mark and ends every row", () => {
    expect(
      toCsv([
        ["人員", "剩餘"],
        ["王小明", 12],
      ])
    ).toBe("\uFEFF人員,剩餘\r\n王小明,12\r\n");
  });

  it("quotes what would break a row", () => {
    expect(lines([["a,b", 'say "hi"', "plain"]])[0]).toBe('"a,b","say ""hi""",plain');
    expect(toCsv([["two\nlines", " space"]])).toBe('\uFEFF"two\nlines"," space"\r\n');
  });

  it("keeps spreadsheets from running a text as a formula", () => {
    const cells = ["=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx", '=HYPERLINK("a","b")', "a=b"];
    expect(cells.map((cell) => toCsv([[cell]]).slice(1, -2))).toEqual([
      "'=1+1",
      "'+1",
      "'-1",
      "'@SUM(A1)",
      '"\'\tx"',
      '"\'\rx"',
      '"\'=HYPERLINK(""a"",""b"")"',
      "a=b",
    ]);
  });

  it("writes numbers without rounding errors and nothing for what is missing", () => {
    expect(lines([[0.1 + 0.2, -2, null, Number.NaN, 0]])[0]).toBe("0.3,-2,,,0");
  });
});

describe("getCsvFileName", () => {
  it("has the title and the period", () => {
    expect(getCsvFileName("人力總覽", "2027-01-04", "2027-01-31")).toBe("人力總覽_2027-01-04_2027-01-31.csv");
    expect(getCsvFileName("../Team / overview?", "2027-01-04", "2027-01-31")).toBe(
      "Team-overview_2027-01-04_2027-01-31.csv"
    );
  });

  it("has no repeated dashes and none at the ends", () => {
    expect(getCsvFileName("--Team -- overview--", "2027-01-04", "2027-01-31")).toBe(
      "Team-overview_2027-01-04_2027-01-31.csv"
    );
    expect(getCsvFileName(`a${"-".repeat(100_000)}b`, "2027-01-04", "2027-01-31")).toBe(
      "a-b_2027-01-04_2027-01-31.csv"
    );
  });
});
