/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
import { observer } from "mobx-react";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { MoonOutline, TickOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TTimelineScale } from "@plane/services";
import { clipToRange, getBookedRuns, getDayDifference, getLongestRun, getPosition } from "@plane/services";
import type { TPlannedWorkItem, TPlanningCalendar, TPlanningColumn } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { usePersonName } from "../person-name";
import { usePlanningFormat } from "../use-planning-format";
import { getBarStyle, NARROW_DAYS } from "./bar";
import { useWorkItemLink } from "./use-work-item-link";

type Props = {
  workspaceSlug: string;
  item: TPlannedWorkItem;
  lane: number;
  range: TPlanningColumn;
  scale: TTimelineScale;
  calendar: TPlanningCalendar;
};

/** A work item that takes time. Unlike a booking it has an icon, its number and a thick edge, and leads to its page. */
export const WorkItemBar = observer(function WorkItemBar(props: Props) {
  const { workspaceSlug, item, lane, range, scale, calendar } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  const { getKey, getLinkProps } = useWorkItemLink(workspaceSlug, item.project_id);
  // derived values
  const clipped = clipToRange(item, range.from, range.to);
  const wholeWeeks = clipped ? [clipped] : [];
  const runs = scale === "day" ? getBookedRuns(item, range.from, range.to, calendar) : wholeWeeks;
  if (runs.length === 0) return null;
  const visible = { from: runs[0].from, to: runs[runs.length - 1].to };
  const labelRun = getLongestRun(runs);
  const isNarrow =
    scale === "day" && labelRun !== undefined && getDayDifference(labelRun.from, labelRun.to) < NARROW_DAYS;
  const key = getKey(item);
  const isOpen = !item.member_id;
  // the title of a confidential work item is its key
  const name = item.name === key ? "" : item.name;
  const wanted = isOpen && item.wanted_role ? t("issue.hours.wanted_engineer") : "";
  const hours = item.is_overtime ? format.overtime(item.hours_per_day) : format.hours(item.hours_per_day);
  const text = isNarrow ? `${key} · ${hours}` : [`${key} ${name}`.trim(), hours, wanted].filter(Boolean).join(" · ");
  const details = [
    `${t("planning.work_items.item")} ${key}`,
    name,
    item.member_id ? getPersonName(item.member_id) : wanted || t("planning.open_position"),
    format.workItemSchedule(item),
    item.is_completed && t("planning.work_items.completed"),
    item.is_member_active === false && t("planning.inactive"),
  ].filter(Boolean);

  return (
    <Link
      {...getLinkProps(item)}
      aria-label={details.join(", ")}
      title={details.join("\n")}
      className="group absolute rounded-md outline-none focus-visible:ring-2 focus-visible:ring-accent-strong"
      style={getBarStyle(visible, range, lane)}
    >
      <span className="absolute inset-x-1 top-1/2 border-t border-dashed border-strong" aria-hidden />
      {runs.map((run) => {
        const position = getPosition(run, visible);
        return (
          <span
            key={run.from}
            aria-hidden
            className={cn(
              "absolute inset-y-0 flex items-center gap-1 overflow-hidden rounded-md border border-l-4 border-strong bg-surface-1 px-1.5 group-hover:bg-layer-1",
              { "border-dashed": isOpen }
            )}
            style={{ left: `calc(${position.left}% + 1px)`, width: `calc(${position.width}% - 2px)` }}
          >
            {run === labelRun && (
              <>
                {!isNarrow && <Icon icon={item.is_completed ? TickOutline : WorkItemsOutline} tint="secondary" />}
                {item.is_overtime && <Icon icon={MoonOutline} tint="secondary" />}
                <span
                  className={cn(
                    "min-w-0 truncate text-body-xs-medium",
                    item.is_completed ? "text-secondary" : "text-primary"
                  )}
                >
                  {text}
                </span>
              </>
            )}
          </span>
        );
      })}
    </Link>
  );
});
