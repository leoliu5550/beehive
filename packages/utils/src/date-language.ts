/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { FormatDistanceFn } from "date-fns";
import { format } from "date-fns";

const ENGLISH = "en";

let dateLanguage = ENGLISH;

/**
 * Sets the language of the dates and times people read. The app calls it when the language changes.
 * Text for the API (`renderFormattedPayloadDate`) never depends on it.
 */
export const setDateLanguage = (language: string): void => {
  // The app calls Ukrainian by its country code
  const locale = language === "ua" ? "uk" : language;
  dateLanguage = Intl.DateTimeFormat.supportedLocalesOf(locale).length > 0 ? locale : ENGLISH;
};

/** The language of dates, as a tag for `Intl`. */
export const getDateLanguage = (): string => dateLanguage;

export const isEnglishDateLanguage = (): boolean => dateLanguage.split("-")[0] === ENGLISH;

// Creating a formatter is slow and lists ask for the same few again and again
const formatters = new Map<string, Intl.DateTimeFormat>();

/** The text of a date in the language of the user, in the order and with the marks of that language. */
export const formatDateParts = (date: Date, options: Intl.DateTimeFormatOptions): string => {
  const key = `${dateLanguage}|${JSON.stringify(options)}`;
  let formatter = formatters.get(key);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat(dateLanguage, options);
    formatters.set(key, formatter);
  }
  return formatter.format(date);
};

/** What the letters of a date-fns token ask for: "MMM d, yyyy h:mma" is a year, a month, a day and a time. */
const getTokenOptions = (token: string): Intl.DateTimeFormatOptions => {
  const options: Intl.DateTimeFormatOptions = {};
  if (token.includes("y")) options.year = "numeric";
  if (token.includes("MMM")) options.month = token.includes("MMMM") ? "long" : "short";
  else if (token.includes("M")) options.month = "numeric";
  if (token.includes("d")) options.day = "numeric";
  if (token.includes("EEE")) options.weekday = token.includes("EEEE") ? "long" : "short";
  if (/h/i.test(token)) {
    options.hour = "numeric";
    options.minute = "2-digit";
    options.hour12 = token.includes("h");
  }
  return options;
};

/**
 * Formats a date with a date-fns token. Tokens without words, such as `yyyy/MM/dd`, are the same in
 * every language. For the others the token says what to show, and the language how.
 */
export const formatDateToken = (date: Date, token: string): string => {
  const hasWords = /MMM|EEE|a/.test(token);
  if (isEnglishDateLanguage() || !hasWords) return format(date, token);
  return formatDateParts(date, getTokenOptions(token));
};

/** Whether the language puts the year before the month and the day: "2026年12月27日". */
const isYearFirst = (): boolean => {
  const options: Intl.DateTimeFormatOptions = { year: "numeric", month: "short", day: "numeric" };
  const parts = new Intl.DateTimeFormat(dateLanguage, options).formatToParts(new Date()).map((part) => part.type);
  return parts.indexOf("year") < parts.indexOf("day");
};

/** The month or months from one day to another, with the year said once: "Nov - Dec 2026", "2026年11月 - 12月". */
export const formatMonthSpan = (from: Date, to: Date): string => {
  const whole = "MMM yyyy";
  if (from.getFullYear() !== to.getFullYear()) return `${formatDateToken(from, whole)} - ${formatDateToken(to, whole)}`;
  if (from.getMonth() === to.getMonth()) return formatDateToken(from, whole);
  return isYearFirst()
    ? `${formatDateToken(from, whole)} - ${formatDateToken(to, "MMM")}`
    : `${formatDateToken(from, "MMM")} - ${formatDateToken(to, whole)}`;
};

/** The name of a weekday as people read it, 0 is Sunday. */
export const formatWeekday = (weekday: number, style: "long" | "short" = "long"): string =>
  // 2027-08-01 is a Sunday
  formatDateToken(new Date(2027, 7, 1 + weekday), style === "long" ? "EEEE" : "EEE");

/** Two days as one text, in a language other than English: "2026年12月7日 – 12月28日", "7 déc. – 28 déc. 2026". */
export const formatDateSpan = (from: Date, to: Date): string => {
  const whole: Intl.DateTimeFormatOptions = { year: "numeric", month: "short", day: "numeric" };
  const withoutYear: Intl.DateTimeFormatOptions = { month: "short", day: "numeric" };
  if (from.getFullYear() !== to.getFullYear()) return `${formatDateParts(from, whole)} – ${formatDateParts(to, whole)}`;
  // The year is said once, at the end where the language puts it
  return isYearFirst()
    ? `${formatDateParts(from, whole)} – ${formatDateParts(to, withoutYear)}`
    : `${formatDateParts(from, withoutYear)} – ${formatDateParts(to, whole)}`;
};

/** Seconds, minutes … of a token of date-fns such as `aboutXHours`. */
const getDistanceUnit = (token: string): Intl.RelativeTimeFormatUnit => {
  const units = ["second", "minute", "hour", "day", "week", "month", "year"] as const;
  return units.find((unit) => token.toLowerCase().includes(unit)) ?? "minute";
};

/**
 * Gives date-fns the words of `Intl`, so that the steps ("1 day" from 24 hours on) are the same in
 * every language: "7 分鐘前". Less than a minute is "now".
 */
export const formatDistanceInLanguage: FormatDistanceFn = (token, count, options) => {
  const formatter = new Intl.RelativeTimeFormat(dateLanguage, { numeric: "always" });
  if (/lessThan|second|halfAMinute/i.test(token))
    return new Intl.RelativeTimeFormat(dateLanguage, { numeric: "auto" }).format(0, "second");
  const isPast = (options?.comparison ?? -1) <= 0;
  return formatter.format(isPast ? -count : count, getDistanceUnit(token));
};
