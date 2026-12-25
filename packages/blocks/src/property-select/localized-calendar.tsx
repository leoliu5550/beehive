/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { enUS } from "date-fns/locale/en-US";
import type { CalendarProps } from "@makeplane/propel/components/calendar";
import { Calendar } from "@makeplane/propel/components/calendar";
import { useTranslation } from "@plane/i18n";
import { formatDateParts, isEnglishDateLanguage } from "@plane/utils";

const FULL_DATE: Intl.DateTimeFormatOptions = { year: "numeric", month: "long", day: "numeric", weekday: "long" };

const formatMonth = (month: number, width?: string) =>
  formatDateParts(new Date(2027, month, 1), { month: width === "abbreviated" ? "short" : "long" });

/** 2027-08-01 is a Sunday, which is day 0. */
const formatWeekday = (day: number, width?: string) => {
  const weekday = width === "wide" ? "long" : width === "abbreviated" ? "short" : "narrow";
  return formatDateParts(new Date(2027, 7, 1 + day), { weekday });
};

/** Propel's `Calendar` with the months, weekdays and spoken labels in the language of the user. */
export function LocalizedCalendar(props: CalendarProps) {
  const { t, currentLocale } = useTranslation();
  if (isEnglishDateLanguage()) return <Calendar {...props} />;

  const labelDay = (date: Date, modifiers?: Record<string, boolean | undefined>) => {
    const day = formatDateParts(date, FULL_DATE);
    const text = modifiers?.today ? t("common.date_picker.today", { date: day }) : day;
    return modifiers?.selected ? t("common.date_picker.selected", { date: text }) : text;
  };

  return (
    <Calendar
      locale={{
        // The code also tells the calendar whether the year comes before the month
        code: currentLocale,
        localize: {
          ...enUS.localize,
          month: (month, options) => formatMonth(month, options?.width),
          day: (day, options) => formatWeekday(day, options?.width),
        },
      }}
      formatters={{ formatYearDropdown: (date) => formatDateParts(date, { year: "numeric" }) }}
      labels={{
        labelDayButton: labelDay,
        labelGridcell: labelDay,
        labelGrid: (date) => formatDateParts(date, { year: "numeric", month: "long" }),
        labelWeekday: (date) => formatDateParts(date, { weekday: "long" }),
        labelPrevious: () => t("common.date_picker.previous_month"),
        labelNext: () => t("common.date_picker.next_month"),
        labelMonthDropdown: () => t("common.date_picker.choose_month"),
        labelYearDropdown: () => t("common.date_picker.choose_year"),
        labelPreviousYear: () => t("common.date_picker.previous_year"),
        labelNextYear: () => t("common.date_picker.next_year"),
        labelPreviousYearPage: () => t("common.date_picker.previous_years"),
        labelNextYearPage: () => t("common.date_picker.next_years"),
        labelMonthView: () => t("common.date_picker.choose_month"),
        labelYearView: () => t("common.date_picker.choose_year"),
      }}
      {...props}
    />
  );
}

LocalizedCalendar.displayName = "blocks.LocalizedCalendar";
