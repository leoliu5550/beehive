/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import type { TPlanningColumn } from "@plane/types";
// local imports
import { usePlanningFormat } from "./use-planning-format";

type Props = {
  column: TPlanningColumn;
  /** The whole text, which is also what is read out. */
  label: string;
  /** Whether a day comes with its month. */
  hasMonth: boolean;
};

/** Heading of a column. A day takes two short lines, the weekday above the date, so that both fit. */
export function PlanningColumnLabel(props: Props) {
  const { column, label, hasMonth } = props;
  // hooks
  const format = usePlanningFormat();

  if (column.from !== column.to) return <span className="block truncate">{label}</span>;
  return (
    <>
      <span className="sr-only">{label}</span>
      <span aria-hidden className="flex min-w-0 flex-col whitespace-nowrap">
        <span className="truncate">{format.weekdayOf(column.from)}</span>
        <span className="truncate text-caption-md-regular">
          {hasMonth ? format.shortDate(column.from) : format.day(column.from)}
        </span>
      </span>
    </>
  );
}
