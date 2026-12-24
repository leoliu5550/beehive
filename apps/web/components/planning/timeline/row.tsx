/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import type { TTimelineScale } from "@plane/services";
import { assignLanes, countBookedDays, getIsoWeekday, getPosition } from "@plane/services";
import type { TBookingTaken, TPlainDate, TPlanningColumn, TResourceBooking } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { LANE_HEIGHT, TimelineBar } from "./bar";

type Props = {
  name: ReactNode;
  items: (TResourceBooking | TBookingTaken)[];
  columns: TPlanningColumn[];
  range: TPlanningColumn;
  scale: TTimelineScale;
  today: TPlainDate;
  onOpen: (booking: TResourceBooking) => void;
};

// what other projects took has no id, but two bookings in one line never start on the same day
const getKey = (item: TResourceBooking | TBookingTaken, lane: number) =>
  "id" in item ? item.id : `${lane}_${item.start_date}`;

/** A person, or the open positions, with what is planned. */
export function TimelineRow(props: Props) {
  const { name, items, columns, range, scale, today, onOpen } = props;
  // derived values
  const { items: placed, laneCount } = assignLanes(
    items.filter((item) => countBookedDays(item, range.from, range.to) > 0)
  );

  return (
    <li className="flex border-b border-subtle">
      <div className="sticky left-0 z-10 flex w-56 shrink-0 items-start gap-2 border-r border-subtle bg-surface-1 px-3 py-2">
        {name}
      </div>
      <div className="relative min-w-0 flex-1" style={{ minHeight: Math.max(1, laneCount) * LANE_HEIGHT + 12 }}>
        {columns.map((column) => {
          const { left, width } = getPosition(column, range);
          return (
            <span
              key={column.from}
              aria-hidden
              className={cn("absolute inset-y-0 border-r border-subtle", {
                "bg-layer-1": scale === "day" && getIsoWeekday(column.from) > 5,
                "bg-accent-subtle/40": column.from <= today && today <= column.to,
              })}
              style={{ left: `${left}%`, width: `${width}%` }}
            />
          );
        })}
        {placed.map(({ booking, lane }) => (
          <TimelineBar
            key={getKey(booking, lane)}
            item={booking}
            lane={lane}
            range={range}
            scale={scale}
            onOpen={onOpen}
          />
        ))}
      </div>
    </li>
  );
}
