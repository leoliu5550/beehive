/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TPlanningColumn } from "@plane/types";
// local imports
import { usePlanningFormat } from "./use-planning-format";

type Props = {
  column: TPlanningColumn;
  /** The whole text, which is also what is read out. */
  label: string;
  /** Whether a day comes with its month. */
  hasMonth: boolean;
  /** Names of the holidays and the special working days in the column. */
  dayNames?: string[];
  /** Shows only the first day of a longer column. */
  isShort?: boolean;
};

/** Heading of a column. A day takes two short lines, the weekday above the date, so that both fit. */
export function PlanningColumnLabel(props: Props) {
  const { column, label, hasMonth, dayNames = [], isShort = false } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();

  // a holiday is only recognised by its name, so it is never cut off
  const names = dayNames.length > 0 && (
    <span className="block text-caption-md-medium break-words whitespace-normal text-secondary">
      {format.list(dayNames)}
    </span>
  );

  if (column.from !== column.to)
    return (
      <>
        {isShort ? (
          <>
            <span className="sr-only">{label}</span>
            <span aria-hidden className="block whitespace-nowrap">
              {t("planning.overview.week_from", { date: format.compactDate(column.from) })}
            </span>
          </>
        ) : (
          <span className="block break-words whitespace-normal">{label}</span>
        )}
        {names}
      </>
    );
  return (
    <>
      <span className="sr-only">{label}</span>
      <span aria-hidden className="flex min-w-0 flex-col whitespace-nowrap">
        <span className="truncate">{format.weekdayOf(column.from)}</span>
        <span className="truncate text-caption-md-regular">
          {hasMonth ? format.shortDate(column.from) : format.day(column.from)}
        </span>
      </span>
      {names}
    </>
  );
}
