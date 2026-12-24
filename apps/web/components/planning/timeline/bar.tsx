/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { LockOutline, WarningTriangleOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TTimelineScale } from "@plane/services";
import { clipToRange, getBookedRuns, getDayDifference, getLongestRun, getPosition } from "@plane/services";
import type { TBookingTaken, TPlanningColumn, TResourceBooking } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { usePersonName } from "../person-name";
import { usePlanningFormat } from "../use-planning-format";

export const LANE_HEIGHT = 32;
// up to so many days, only the name of the project that took them is legible
const NARROW_DAYS = 2;

type Props = {
  /** A booking of this project, or time that another project took. */
  item: TResourceBooking | TBookingTaken;
  lane: number;
  range: TPlanningColumn;
  scale: TTimelineScale;
  onOpen: (booking: TResourceBooking) => void;
};

export const TimelineBar = observer(function TimelineBar(props: Props) {
  const { item, lane, range, scale, onOpen } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const clipped = clipToRange(item, range.from, range.to);
  const booking = "id" in item ? item : null;
  // only days are wide enough to show which of them are left out
  const wholeWeeks = clipped ? [clipped] : [];
  const runs = scale === "day" ? getBookedRuns(item, range.from, range.to) : wholeWeeks;
  if (runs.length === 0) return null;
  // from the first booked day to the last one
  const visible = { from: runs[0].from, to: runs[runs.length - 1].to };
  const { left, width } = getPosition(visible, range);
  const style = { left: `${left}%`, width: `${width}%`, top: lane * LANE_HEIGHT + 4, height: LANE_HEIGHT - 4 };
  const labelRun = getLongestRun(runs);
  const isNarrow =
    scale === "day" && labelRun !== undefined && getDayDifference(labelRun.from, labelRun.to) < NARROW_DAYS;
  const getText = () => {
    const hours = format.hours(item.hours_per_day);
    if (!("id" in item)) return `${isNarrow ? item.project_name : format.takenBy(item)} · ${hours}`;
    // the days themselves show the weekdays, unless whole weeks are drawn as one
    return [item.title, hours, scale !== "day" && format.weekdays(item.weekdays)].filter(Boolean).join(" · ");
  };

  const content = (
    <>
      <span className="absolute inset-x-1 top-1/2 border-t border-dashed border-strong" aria-hidden />
      {runs.map((run) => {
        const position = getPosition(run, visible);
        return (
          <span
            key={run.from}
            aria-hidden
            className={cn("absolute inset-y-0 flex items-center gap-1 overflow-hidden rounded-md border px-1.5", {
              "border-accent-subtle bg-accent-subtle group-hover:border-accent-strong": booking?.member_id,
              "border-dashed border-accent-strong bg-surface-1 group-hover:bg-accent-subtle":
                booking && !booking.member_id,
              "border-subtle bg-layer-1": !booking,
              "border-danger-strong": booking?.is_forced,
            })}
            style={{ left: `calc(${position.left}% + 1px)`, width: `calc(${position.width}% - 2px)` }}
          >
            {run === labelRun && (
              <>
                {!booking && <Icon icon={LockOutline} tint="tertiary" />}
                {booking?.is_forced && <Icon icon={WarningTriangleOutline} tint="danger" />}
                <span
                  className={cn("min-w-0 truncate text-body-xs-medium", booking ? "text-primary" : "text-tertiary")}
                >
                  {getText()}
                </span>
              </>
            )}
          </span>
        );
      })}
    </>
  );

  if (!booking)
    return (
      <div
        role="img"
        aria-label={`${format.takenBy(item as TBookingTaken)}, ${format.schedule(item)}`}
        title={`${format.takenBy(item as TBookingTaken)}\n${format.schedule(item)}`}
        className="absolute"
        style={style}
      >
        {content}
      </div>
    );

  const person = booking.member_id ? getPersonName(booking.member_id) : t("planning.open_position");
  const details = [
    person,
    booking.title,
    format.schedule(booking),
    booking.is_forced && t("planning.forced"),
    booking.is_member_active === false && t("planning.inactive"),
  ].filter(Boolean);

  return (
    <button
      type="button"
      onClick={() => onOpen(booking)}
      aria-label={details.join(", ")}
      title={details.join("\n")}
      className="group absolute rounded-md text-left outline-none focus-visible:ring-2 focus-visible:ring-accent-strong"
      style={style}
    >
      {content}
    </button>
  );
});
