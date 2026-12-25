/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TCsvCell = string | number | null;

/** Spreadsheets read a text that starts like this as a formula, which could do anything. */
const FORMULA_START = /^[=+\-@\t\r]/;

const toCsvCell = (cell: TCsvCell): string => {
  if (cell === null) return "";
  // numbers are written by us, so a minus is a minus
  if (typeof cell === "number") return Number.isFinite(cell) ? String(Math.round(cell * 100) / 100) : "";
  const text = FORMULA_START.test(cell) ? `'${cell}` : cell;
  return /[",;\t\r\n]/.test(text) || text !== text.trim() ? `"${text.replaceAll('"', '""')}"` : text;
};

/** A table as text that spreadsheets open with all characters intact, for which Excel needs the byte order mark. */
export const toCsv = (rows: TCsvCell[][]): string =>
  `\uFEFF${rows.map((row) => row.map(toCsvCell).join(",")).join("\r\n")}\r\n`;

/** A file name with the period, without characters that a file system refuses. */
export const getCsvFileName = (title: string, from: string, to: string): string => {
  // every run becomes one dash, so a single one can be left at the end
  const name = title.replaceAll(/[-\\/:*?"<>|\s]+/g, "-").replaceAll(/^[-.]+|-$/g, "");
  return `${[name, from, to].filter(Boolean).join("_")}.csv`;
};
