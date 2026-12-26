/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import type { TTimelineScale } from "@plane/services";
import {
  assignLanes,
  countBookedDays,
  getDayColumns,
  getDayDifference,
  getPosition,
  isWorkingDay,
} from "@plane/services";
import type {
  TAbsenceTime,
  TBookingTaken,
  TPlainDate,
  TPlannedWorkItem,
  TPlanningCalendar,
  TPlanningColumn,
  TResourceBooking,
} from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { AbsenceBar, LANE_HEIGHT, TimelineBar } from "./bar";
import { WorkItemBar } from "./work-item-bar";

type TItem = TResourceBooking | TBookingTaken | TPlannedWorkItem;

type Props = {
  workspaceSlug: string;
  name: ReactNode;
  items: TItem[];
  absences?: TAbsenceTime[];
  calendar: TPlanningCalendar;
  columns: TPlanningColumn[];
  range: TPlanningColumn;
  scale: TTimelineScale;
  today: TPlainDate;
  onOpen: (booking: TResourceBooking) => void;
};

// what other projects took has no id, but two bookings in one line never start on the same day
const getKey = (item: TItem | TAbsenceTime, lane: number) => ("id" in item ? item.id : `${lane}_${item.start_date}`);

/** A person, or the open positions, with what is planned. */
export function TimelineRow(props: Props) {
  const { workspaceSlug, name, items, absences = [], calendar, columns, range, scale, today, onOpen } = props;
  // derived values
  const { items: placed, laneCount } = assignLanes(
    items.filter((item) => countBookedDays(item, range.from, range.to, calendar) > 0)
  );
  // above what is planned, since it matters for all of it
  const { items: placedAbsences, laneCount: absenceLaneCount } = assignLanes(absences);
  // days off among the days, and only the holidays where a column is longer: weekends would be nothing but stripes
  const daysOff = (
    scale === "day"
      ? getDayColumns(range.from, getDayDifference(range.from, range.to) + 1)
      : calendar.days.map(({ date }) => ({ from: date, to: date }))
  ).filter(({ from }) => range.from <= from && from <= range.to && !isWorkingDay(calendar, from));

  return (
    <li className="flex border-b border-subtle">
      <div className="sticky left-0 z-10 flex w-56 shrink-0 items-start gap-2 border-r border-subtle bg-surface-1 px-3 py-2">
        {name}
      </div>
      <div
        className="relative min-w-0 flex-1"
        style={{ minHeight: Math.max(1, absenceLaneCount + laneCount) * LANE_HEIGHT + 12 }}
      >
        {daysOff.map((day) => {
          const { left, width } = getPosition(day, range);
          return (
            <span
              key={day.from}
              aria-hidden
              className="absolute inset-y-0 bg-layer-1"
              style={{ left: `${left}%`, width: `${width}%` }}
            />
          );
        })}
        {columns.map((column) => {
          const { left, width } = getPosition(column, range);
          return (
            <span
              key={column.from}
              aria-hidden
              className={cn("absolute inset-y-0 border-r border-subtle", {
                "bg-accent-subtle/40": column.from <= today && today <= column.to,
              })}
              style={{ left: `${left}%`, width: `${width}%` }}
            />
          );
        })}
        {placedAbsences.map(({ booking: absence, lane }) => (
          <AbsenceBar key={getKey(absence, lane)} absence={absence} lane={lane} range={range} />
        ))}
        {placed.map(({ booking: item, lane }) => {
          const shared = { lane: absenceLaneCount + lane, range, scale, calendar };
          return "sequence_id" in item ? (
            <WorkItemBar key={getKey(item, lane)} workspaceSlug={workspaceSlug} item={item} {...shared} />
          ) : (
            <TimelineBar key={getKey(item, lane)} item={item} onOpen={onOpen} {...shared} />
          );
        })}
      </div>
    </li>
  );
}
