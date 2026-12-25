/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TIsoWeekday, TPlainDate } from "./planning";

/** A time on the clock as `HH:mm`, without a time zone. */
export type TClockTime = string;

/** `off` is a holiday, `working` a day that is worked although it is, for example, a Saturday. */
export type TCalendarDayKind = "off" | "working";

/** A date that differs from the weekly working days. */
export type TCalendarDay = {
  id: string;
  date: TPlainDate;
  kind: TCalendarDayKind;
  name: string;
};

export type TCalendarDayPayload = Omit<TCalendarDay, "id">;

/** When a workspace works in an ordinary week. */
export type TWorkingTime = {
  weekdays: TIsoWeekday[];
  day_start: TClockTime;
  day_end: TClockTime;
  /** Both are `null` without a lunch break. */
  lunch_start: TClockTime | null;
  lunch_end: TClockTime | null;
};

export type TWorkCalendar = TWorkingTime & {
  /** From start to end, without lunch. */
  daily_hours: number;
  /** In the requested range, or all. */
  days: TCalendarDay[];
};

export type TCalendarImportDay = TCalendarDayPayload & { change: "new" | "changed" | "same" };

export type TCalendarImportSkipReason = "repeating" | "not_all_day" | "bad_date" | "bad_kind";

export type TCalendarImport = {
  days: TCalendarImportDay[];
  skipped: { line: number; reason: TCalendarImportSkipReason }[];
};
