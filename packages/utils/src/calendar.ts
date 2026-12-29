/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { differenceInCalendarDays } from "date-fns/differenceInCalendarDays";
// plane imports
import type { ICalendarDate, ICalendarPayload } from "@plane/types";
import { EStartOfTheWeek } from "@plane/types";
// local imports
import { getWeekNumberOfDate, renderFormattedPayloadDate } from "./datetime";

/**
 * @returns {ICalendarPayload} calendar payload to render the calendar
 * @param {ICalendarPayload | null} currentStructure current calendar payload
 * @param {Date} startDate date of the month to render
 * @param {EStartOfTheWeek} startOfWeek the day to start the week on
 * @description Returns calendar payload to render the calendar, if currentStructure is null, it will generate the payload for the month of startDate, else it will construct the payload for the month of startDate and append it to the currentStructure
 */
export const generateCalendarData = (
  currentStructure: ICalendarPayload | null,
  startDate: Date,
  startOfWeek: EStartOfTheWeek = EStartOfTheWeek.SUNDAY
): ICalendarPayload => {
  const calendarData: ICalendarPayload = currentStructure ?? {};

  const startMonth = startDate.getMonth();
  const startYear = startDate.getFullYear();

  const currentDate = new Date(startYear, startMonth, 1);
  const year = currentDate.getFullYear();
  const month = currentDate.getMonth();
  const totalDaysInMonth = new Date(year, month + 1, 0).getDate();
  const firstDayOfMonthRaw = new Date(year, month, 1).getDay(); // Sunday is 0, Monday is 1, ..., Saturday is 6

  // Adjust firstDayOfMonth based on startOfWeek preference
  // This calculates how many empty cells we need at the start of the calendar
  const firstDayOfMonth = (firstDayOfMonthRaw - startOfWeek + 7) % 7;

  calendarData[`y-${year}`] ||= {};
  // Always reset the month data to ensure clean regeneration with correct startOfWeek
  calendarData[`y-${year}`][`m-${month}`] = {};

  const numWeeks = Math.ceil((totalDaysInMonth + firstDayOfMonth) / 7);

  for (let week = 0; week < numWeeks; week++) {
    const currentWeekObject: { [date: string]: ICalendarDate } = {};

    const weekNumber = getWeekNumberOfDate(new Date(year, month, week * 7 - firstDayOfMonth + 1));

    for (let i = 0; i < 7; i++) {
      const dayNumber = week * 7 + i - firstDayOfMonth;

      const date = new Date(year, month, dayNumber + 1);

      const formattedDatePayload = renderFormattedPayloadDate(date);
      if (formattedDatePayload)
        currentWeekObject[formattedDatePayload] = {
          date,
          year,
          month,
          day: dayNumber + 1,
          week: weekNumber,
          is_current_month: date.getMonth() === month,
          is_current_week: getWeekNumberOfDate(date) === getWeekNumberOfDate(new Date()),
          is_today: date.toDateString() === new Date().toDateString(),
        };
    }

    // Use sequential week index instead of calculated week number for the key
    // This ensures weeks are grouped correctly regardless of startOfWeek preference
    calendarData[`y-${year}`][`m-${month}`][`w-${week}`] = currentWeekObject;
  }

  return calendarData;
};

/**
 * Returns a new array sorted by the startOfWeek.
 * @param items Array of items to sort.
 * @param getDayIndex Function to get the day index (0-6) from an item.
 * @param startOfWeek The day to start the week on.
 */
export const getOrderedDays = <T>(
  items: T[],
  getDayIndex: (item: T) => number,
  startOfWeek: EStartOfTheWeek = EStartOfTheWeek.SUNDAY
): T[] =>
  items.toSorted((a, b) => {
    const dayA = (7 + getDayIndex(a) - startOfWeek) % 7;
    const dayB = (7 + getDayIndex(b) - startOfWeek) % 7;
    return dayA - dayB;
  });

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

const parseIsoDateLocal = (iso: string): Date | null => {
  if (!ISO_DATE_RE.test(iso)) return null;
  const [y, m, d] = iso.split("-").map(Number);
  const parsed = new Date(y, m - 1, d);
  if (parsed.getFullYear() !== y || parsed.getMonth() !== m - 1 || parsed.getDate() !== d) return null;
  return parsed;
};

export interface ICalendarIssueDateSpan {
  start: string;
  end: string;
  totalDays: number;
}

/**
 * Returns the inclusive YYYY-MM-DD span of a work item for calendar range rendering.
 * Single-dated items (only start_date or only target_date) are treated as one-day spans.
 */
export const getCalendarIssueDateSpan = (issue: {
  start_date?: string | null;
  target_date?: string | null;
}): ICalendarIssueDateSpan | null => {
  const rawStart = issue.start_date ? issue.start_date.slice(0, 10) : null;
  const rawEnd = issue.target_date ? issue.target_date.slice(0, 10) : null;

  const startValid = rawStart && parseIsoDateLocal(rawStart) ? rawStart : null;
  const endValid = rawEnd && parseIsoDateLocal(rawEnd) ? rawEnd : null;

  if (!startValid && !endValid) return null;

  let start = startValid ?? endValid!;
  let end = endValid ?? startValid!;
  if (start > end) {
    [start, end] = [end, start];
  }

  const startDate = parseIsoDateLocal(start)!;
  const endDate = parseIsoDateLocal(end)!;
  const totalDays = differenceInCalendarDays(endDate, startDate) + 1;

  return { start, end, totalDays };
};

/**
 * Shifts a YYYY-MM-DD date string by `deltaDays` using local calendar arithmetic (no UTC drift).
 */
export const shiftCalendarIsoDate = (isoDate: string, deltaDays: number): string => {
  const parsed = parseIsoDateLocal(isoDate.slice(0, 10));
  if (!parsed) return isoDate;
  const shifted = new Date(parsed.getFullYear(), parsed.getMonth(), parsed.getDate() + deltaDays);
  return renderFormattedPayloadDate(shifted) ?? isoDate;
};

export interface ICalendarWeekSpanSegment<T> {
  item: T;
  startCol: number;
  spanCols: number;
  segmentStartDate: string;
  segmentEndDate: string;
  spanStart: string;
  spanEnd: string;
  totalDays: number;
  continuesBefore: boolean;
  continuesAfter: boolean;
}

/**
 * Computes non-overlapping horizontal lanes of spanning segments for a single calendar week row.
 * `visibleDateKeys` are the YYYY-MM-DD strings of the displayed columns in visual left-to-right order.
 */
export const buildCalendarWeekSpanLanes = <
  T extends { id: string; sequence_id?: number | null; start_date?: string | null; target_date?: string | null },
>(
  visibleDateKeys: string[],
  items: T[]
): ICalendarWeekSpanSegment<T>[][] => {
  if (visibleDateKeys.length === 0 || items.length === 0) return [];

  const segments: ICalendarWeekSpanSegment<T>[] = [];

  for (const item of items) {
    const span = getCalendarIssueDateSpan(item);
    if (!span) continue;

    // Collect contiguous runs of visible columns covered by [span.start, span.end]
    let runStart = -1;
    for (let col = 0; col <= visibleDateKeys.length; col++) {
      const dateKey = col < visibleDateKeys.length ? visibleDateKeys[col] : null;
      const inSpan = dateKey !== null && dateKey >= span.start && dateKey <= span.end;

      if (inSpan && runStart === -1) {
        runStart = col;
      } else if (!inSpan && runStart !== -1) {
        const runEnd = col - 1;
        const segmentStartDate = visibleDateKeys[runStart];
        const segmentEndDate = visibleDateKeys[runEnd];
        segments.push({
          item,
          startCol: runStart,
          spanCols: runEnd - runStart + 1,
          segmentStartDate,
          segmentEndDate,
          spanStart: span.start,
          spanEnd: span.end,
          totalDays: span.totalDays,
          continuesBefore: span.start < segmentStartDate,
          continuesAfter: span.end > segmentEndDate,
        });
        runStart = -1;
      }
    }
  }

  // Place earlier starts first, then wider bars first so long bars sit cleanly near the top
  segments.sort((a, b) => {
    if (a.startCol !== b.startCol) return a.startCol - b.startCol;
    if (a.spanCols !== b.spanCols) return b.spanCols - a.spanCols;
    const seqA = a.item.sequence_id ?? Number.MAX_SAFE_INTEGER;
    const seqB = b.item.sequence_id ?? Number.MAX_SAFE_INTEGER;
    if (seqA !== seqB) return seqA - seqB;
    return a.item.id.localeCompare(b.item.id);
  });

  const lanes: ICalendarWeekSpanSegment<T>[][] = [];
  const laneEndCol: number[] = [];

  for (const seg of segments) {
    const segEnd = seg.startCol + seg.spanCols - 1;
    let placed = false;
    for (let i = 0; i < lanes.length; i++) {
      if (seg.startCol > laneEndCol[i]) {
        lanes[i].push(seg);
        laneEndCol[i] = segEnd;
        placed = true;
        break;
      }
    }
    if (!placed) {
      lanes.push([seg]);
      laneEndCol.push(segEnd);
    }
  }

  return lanes;
};
