/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TCalendarDisplayMode, TCalendarLayouts } from "@plane/types";
import { EStartOfTheWeek } from "@plane/types";

export const DAYS_LIST: {
  [dayIndex: number]: {
    value: EStartOfTheWeek;
  };
} = {
  1: {
    value: EStartOfTheWeek.SUNDAY,
  },
  2: {
    value: EStartOfTheWeek.MONDAY,
  },
  3: {
    value: EStartOfTheWeek.TUESDAY,
  },
  4: {
    value: EStartOfTheWeek.WEDNESDAY,
  },
  5: {
    value: EStartOfTheWeek.THURSDAY,
  },
  6: {
    value: EStartOfTheWeek.FRIDAY,
  },
  7: {
    value: EStartOfTheWeek.SATURDAY,
  },
};

export const CALENDAR_LAYOUTS: {
  [layout in TCalendarLayouts]: {
    key: TCalendarLayouts;
    i18n_title: string;
  };
} = {
  month: {
    key: "month",
    i18n_title: "common.calendar.month_layout",
  },
  week: {
    key: "week",
    i18n_title: "common.calendar.week_layout",
  },
};

export const CALENDAR_DISPLAY_MODES: {
  [mode in TCalendarDisplayMode]: {
    key: TCalendarDisplayMode;
    i18n_title: string;
  };
} = {
  due_date: {
    key: "due_date",
    i18n_title: "due_date",
  },
  start_date: {
    key: "start_date",
    i18n_title: "start_date",
  },
  date_range: {
    key: "date_range",
    i18n_title: "date_range",
  },
};
