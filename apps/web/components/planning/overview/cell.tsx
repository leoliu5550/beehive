/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { WarningTriangleOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// local imports
import type { TProjectColor } from "../project-colors";
import { usePlanningFormat } from "../use-planning-format";

const MAX_CHIPS = 3;

export type TCellItem = {
  key: string;
  label: string;
  hours: number;
  color: TProjectColor;
};

type Props = {
  /** Who and when, for those who do not see the row and the column. */
  label: string;
  items: TCellItem[];
  isOpenPosition?: boolean;
  isOverbooked?: boolean;
  isToday: boolean;
  isWeekend: boolean;
  onOpen: () => void;
};

/** The projects of a person in a day or a week, or the open positions of a project. */
export function OverviewCell(props: Props) {
  const { label, items, isOpenPosition, isOverbooked, isToday, isWeekend, onOpen } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const shown = items.length > MAX_CHIPS ? items.slice(0, MAX_CHIPS - 1) : items;
  const texts = items.map((item) => `${item.label} ${format.hours(item.hours)}`);
  const total = items.reduce((sum, item) => sum + item.hours, 0);
  const details = [isOverbooked && t("planning.overview.over"), ...texts].filter(Boolean);

  return (
    <td
      className={cn("h-px border-r border-b border-subtle p-0 align-top", {
        "bg-layer-1": isWeekend,
        "bg-accent-subtle/40": isToday,
      })}
    >
      <button
        type="button"
        onClick={onOpen}
        aria-label={`${label}: ${details.join(", ") || t("planning.nothing_planned")}`}
        title={details.join("\n")}
        className={cn(
          "flex size-full min-h-11 flex-col gap-1 p-1 text-left outline-none hover:bg-layer-transparent-hover focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-inset",
          { "ring-1 ring-danger-strong ring-inset": isOverbooked }
        )}
      >
        {shown.map((item) => (
          <span
            key={item.key}
            className={cn(
              "flex w-full min-w-0 items-center justify-between gap-1 rounded-sm border px-1.5 py-0.5 text-caption-md-medium",
              item.color.chip,
              { "border-dashed": isOpenPosition }
            )}
          >
            <span className="truncate">{item.label}</span>
            <span className="shrink-0 tabular-nums">{format.number(item.hours)}</span>
          </span>
        ))}
        {items.length > shown.length && (
          <span className="px-1.5 text-caption-md-regular text-tertiary">
            {t("planning.overview.more", { count: items.length - shown.length })}
          </span>
        )}
        {isOverbooked && (
          <span className="flex items-center gap-1 px-1 text-caption-md-medium text-danger-primary">
            <Icon icon={WarningTriangleOutline} tint="danger" />
            {format.hours(total)}
          </span>
        )}
      </button>
    </td>
  );
}
