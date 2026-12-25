/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import { mergeConflictDays } from "@plane/services";
import type { TBookingConflictDay, TBookingSchedule, TPlanningCalendar } from "@plane/types";
// local imports
import { usePlanningFormat } from "./use-planning-format";

type Props = {
  conflicts: TBookingConflictDay[];
  /** The number of all days, of which `conflicts` may only have the first. */
  count: number;
  schedule: TBookingSchedule;
  calendar?: TPlanningCalendar;
  /** Shows only the first stretches of days. All, when it is left out. */
  max?: number;
};

/** What takes the time on each day: every project with its hours and leads, and when the person is away. */
export function ConflictDays(props: Props) {
  const { conflicts, count, schedule, calendar, max } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const ranges = mergeConflictDays(conflicts, schedule, calendar);
  const shown = ranges.slice(0, max ?? ranges.length);
  const shownDays = conflicts.filter(({ date }) => shown.some(({ from, to }) => from <= date && date <= to)).length;
  const hiddenDays = count - shownDays;

  // only spans, since this is also shown within the label of a choice
  return (
    <>
      {shown.map(({ from, to, day }) => (
        <span key={from} className="flex flex-col">
          <span className="font-medium">
            {t("planning.form.conflict_limit", {
              day: format.shortRange({ from, to }),
              requested: format.number(day.requested_hours),
              free: format.number(day.free_hours),
            })}
          </span>
          {day.absent_hours > 0 && (
            <span className="pl-3">{`– ${format.away(day.absent_hours, day.available_hours === 0)}`}</span>
          )}
          {day.taken_by.map((item) => (
            <span
              key={`${item.project_name}-${item.managers.join()}-${item.is_this_project}`}
              className="pl-3 break-words"
            >
              {`– ${format.hours(item.hours)} · ${format.project(item)}`}
            </span>
          ))}
        </span>
      ))}
      {hiddenDays > 0 && <span>{t("planning.form.more_days", { count: hiddenDays })}</span>}
    </>
  );
}
