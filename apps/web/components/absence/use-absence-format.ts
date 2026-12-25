/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TAbsenceTime } from "@plane/types";
// components
import { usePlanningFormat } from "@/components/planning/use-planning-format";

/** When somebody is not there, as text in the user's language. */
export const useAbsenceFormat = () => {
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();

  /** "All day", or the times. */
  const time = ({ start_time, end_time }: Pick<TAbsenceTime, "start_time" | "end_time">) =>
    start_time && end_time ? `${start_time}–${end_time}` : t("absence.kinds.whole_day");

  return {
    time,
    /** Dates and times, such as "Jan 5 – 7 · 09:00–12:00". */
    when: (absence: TAbsenceTime) =>
      `${format.shortRange({ from: absence.start_date, to: absence.end_date })} · ${time(absence)}`,
  };
};
