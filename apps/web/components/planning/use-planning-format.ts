/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { TPlannedHours } from "@plane/services";
import { addDays, getWeekdayRuns, mergeNamedDays, toUtcDate } from "@plane/services";
import type {
  TAbsenceTime,
  TBookingSchedule,
  TBookingTaken,
  TIsoWeekday,
  TPlainDate,
  TPlannedWorkItem,
  TPlanningColumn,
  TResourceBooking,
} from "@plane/types";

const A_MONDAY = "2027-01-04";

/** A full-width bracket already brings its own space. */
const trimBrackets = (text: string) => text.replaceAll("） ", "）");

const createFormatters = (currentLocale: string) => {
  // the app calls Ukrainian by its country code
  const locale = currentLocale === "ua" ? "uk" : currentLocale;
  // dates have no time zone, so they are formatted in the one they are converted to
  const dates = (options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(locale, { ...options, timeZone: "UTC" });
  return {
    day: dates({ day: "numeric" }),
    shortDate: dates({ month: "short", day: "numeric" }),
    // "12月21日" is wider than a narrow column, "12/21" is not
    compactDate: dates({ month: /^(zh|ja|ko)/.test(locale) ? "numeric" : "short", day: "numeric" }),
    weekdayDate: dates({ weekday: "short", month: "short", day: "numeric" }),
    fullDate: dates({ month: "short", day: "numeric", year: "numeric" }),
    month: dates({ month: "long", year: "numeric" }),
    shortWeekday: dates({ weekday: "short" }),
    longWeekday: dates({ weekday: "long" }),
    number: new Intl.NumberFormat(locale, { maximumFractionDigits: 2 }),
    percent: new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 0 }),
    // lists of the type "unit" have no separator in several languages, Chinese and Japanese among them
    list: new Intl.ListFormat(locale, { type: "conjunction", style: "long" }),
    collator: new Intl.Collator(locale, { numeric: true, sensitivity: "base" }),
  };
};

/** Dates, weekdays and hours as text in the user's language. */
export const usePlanningFormat = () => {
  // plane hooks
  const { t, currentLocale } = useTranslation();
  const formatters = useMemo(() => createFormatters(currentLocale), [currentLocale]);

  const weekday = (day: TIsoWeekday, style: "short" | "long" = "short") =>
    formatters[style === "long" ? "longWeekday" : "shortWeekday"].format(toUtcDate(addDays(A_MONDAY, day - 1)));
  const number = (value: number) => formatters.number.format(value);
  const list = (items: string[]) => formatters.list.format(items);
  const hours = (value: number) => t("planning.hours", { hours: number(value) });
  const range = ({ from, to }: TPlanningColumn) => formatters.fullDate.formatRange(toUtcDate(from), toUtcDate(to));
  const weekdays = (days: TIsoWeekday[]) =>
    list(
      getWeekdayRuns(days).flatMap(([first, last]) => {
        if (first === last) return [weekday(first)];
        return last - first === 1 ? [weekday(first), weekday(last)] : [`${weekday(first)}–${weekday(last)}`];
      })
    );
  const project = (item: { project_name: string; managers: string[]; is_this_project: boolean }) => {
    if (item.is_this_project) return t("planning.this_project");
    if (item.managers.length === 0) return item.project_name;
    return t("planning.managed_by", { project: item.project_name, managers: list(item.managers) });
  };
  const takenBy = (item: TBookingTaken) => trimBrackets(t("planning.taken_by", { project: project(item) }));
  const overtime = (value: number) => `${t("planning.overtime")} ${hours(value)}`;
  /** A day, or the first and the last one, without the year. */
  const shortRange = ({ from, to }: TPlanningColumn) =>
    from === to
      ? formatters.weekdayDate.format(toUtcDate(from))
      : formatters.shortDate.formatRange(toUtcDate(from), toUtcDate(to));
  const schedule = (booking: TBookingSchedule & { is_overtime: boolean }) =>
    [
      range({ from: booking.start_date, to: booking.end_date }),
      weekdays(booking.weekdays),
      t("planning.hours_per_day", { hours: number(booking.hours_per_day) }),
      ...(booking.is_overtime ? [t("planning.overtime")] : []),
    ].join(" · ");

  /** The days of a work item, with the hours of one person. */
  const workItemSchedule = (item: TPlannedWorkItem) =>
    [
      range({ from: item.start_date, to: item.end_date }),
      t("planning.hours_per_day", { hours: number(item.hours_per_day) }),
      t("planning.work_items.in_total", { hours: number(item.hours) }),
      item.is_overtime && t("planning.overtime"),
    ]
      .filter(Boolean)
      .join(" · ");

  return {
    number,
    list,
    workItemSchedule,
    hours,
    weekday,
    weekdays,
    range,
    project,
    takenBy,
    schedule,
    /** A label and what it says, with the colon of the language. */
    labelled: (label: string, text: string) => t("planning.labelled", { label, text }),
    overtime,
    shortRange,
    /** Ordinary hours, with the overtime named apart: "40 + Overtime 4 h". */
    planned: (planned: TPlannedHours) => {
      if (planned.overtime === 0) return hours(planned.hours);
      if (planned.hours === 0) return overtime(planned.overtime);
      return `${number(planned.hours)} + ${overtime(planned.overtime)}`;
    },
    /** That somebody is not there, with the hours unless it is for the whole time. */
    away: (value: number, isWholeTime: boolean) =>
      isWholeTime ? t("absence.title") : `${t("absence.title")} ${hours(value)}`,
    /** When somebody is not there: the days, and the times when it is not for whole days. */
    absence: ({ start_date: from, end_date: to, start_time: start, end_time: end }: TAbsenceTime) =>
      [shortRange({ from, to }), start && end && `${start}–${end}`].filter(Boolean).join(" "),
    /** Days off with their names, such as "Jan 1 New Year". */
    namedDays: (days: { date: TPlainDate; name: string }[]) =>
      mergeNamedDays(days).map((item) => [shortRange(item), item.name].filter(Boolean).join(" ")),
    /** The order of two names. */
    compareNames: formatters.collator.compare,
    percent: (value: number) => formatters.percent.format(value / 100),
    day: (date: TPlainDate) => formatters.day.format(toUtcDate(date)),
    compactDate: (date: TPlainDate) => formatters.compactDate.format(toUtcDate(date)),
    shortDate: (date: TPlainDate) => formatters.shortDate.format(toUtcDate(date)),
    weekdayOf: (date: TPlainDate) => formatters.shortWeekday.format(toUtcDate(date)),
    month: (date: TPlainDate) => formatters.month.format(toUtcDate(date)),
    weekdayDate: (date: TPlainDate) => formatters.weekdayDate.format(toUtcDate(date)),
    /** A day with its weekday, or with the year when it is not in the year of `today`. */
    dueDate: (date: TPlainDate, today: TPlainDate) =>
      formatters[date.slice(0, 4) === today.slice(0, 4) ? "weekdayDate" : "fullDate"].format(toUtcDate(date)),
    /** What a booking is called where its person is already named. */
    title: (booking: TResourceBooking) => booking.title || hours(booking.hours_per_day),
  };
};

export type TPlanningFormat = ReturnType<typeof usePlanningFormat>;
