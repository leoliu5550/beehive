/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { MoonOutline, UserMinusOutline, WarningTriangleOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TLoad, TLoadStatus } from "@plane/services";
import { cn } from "@plane/utils";
// local imports
import { usePlanningFormat } from "../use-planning-format";
import type { TCell, TCellItem } from "./use-cell-texts";
import { useCellTexts } from "./use-cell-texts";

const MAX_CHIPS = 3;

// the words tell them apart, so that eight weeks need no room for icons
const LEFT_STYLES: Record<TLoadStatus, string> = {
  over: "bg-danger-subtle text-danger-primary",
  full: "bg-layer-1 text-secondary",
  partial: "bg-accent-subtle text-primary",
  free: "bg-success-subtle text-success-primary",
  none: "border border-dashed border-strong text-tertiary",
};

/** How much time a person has left, readable from afar. */
function HoursLeft(props: { load: TLoad }) {
  const { load } = props;
  // hooks
  const texts = useCellTexts();

  return (
    <>
      <span
        className={cn(
          "flex w-full items-center gap-1 rounded-sm px-1 py-0.5 text-caption-md-medium",
          LEFT_STYLES[load.status]
        )}
      >
        {load.status === "over" && <Icon icon={WarningTriangleOutline} tint="danger" />}
        <span className="min-w-0 break-words tabular-nums">{texts.getLeft(load)}</span>
      </span>
      {texts.getLeftDetails(load).map((text) => (
        <span key={text} className="px-1 text-caption-md-regular break-words text-secondary">
          {text}
        </span>
      ))}
    </>
  );
}

type ChipProps = {
  item: TCellItem;
  isOpenPosition?: boolean;
  /** Only has room on paper. */
  isHidden: boolean;
};

function Chip(props: ChipProps) {
  const { item, isOpenPosition, isHidden } = props;
  // hooks
  const format = usePlanningFormat();

  return (
    <span
      className={cn(
        "w-full min-w-0 rounded-sm border px-1.5 py-0.5 text-caption-md-medium",
        item.color.chip,
        item.isOvertime ? "flex-col" : "items-center justify-between gap-1",
        isHidden ? "hidden print:flex" : "flex",
        { "border-dashed": isOpenPosition }
      )}
    >
      <span className="truncate">{item.label}</span>
      {item.isOvertime ? (
        <span className="flex items-center gap-1 tabular-nums">
          <Icon icon={MoonOutline} />
          {format.overtime(item.hours)}
        </span>
      ) : (
        <span className="shrink-0 tabular-nums">{format.number(item.hours)}</span>
      )}
    </span>
  );
}

type Props = TCell & {
  /** Who and when, for those who do not see the row and the column. */
  label: string;
  /** Shows how much time is left instead of what takes it. */
  isHoursLeft: boolean;
  isOpenPosition?: boolean;
  isToday: boolean;
  isDayOff: boolean;
  onOpen: () => void;
};

/** The time of a person in a day or a week, or the open positions of a project. */
export function OverviewCell(props: Props) {
  const { label, items, load, planned, isHoursLeft, isOpenPosition, isToday, isDayOff, onOpen } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const texts = useCellTexts();
  // derived values
  const cell = { items, load, planned };
  const away = texts.getAway(load);
  const shownCount = items.length > MAX_CHIPS ? MAX_CHIPS - 1 : items.length;
  const details = [...new Set([...(isHoursLeft ? texts.getLeftLines(cell) : []), ...texts.getDetails(cell)])];

  const renderHoursLeft = () => {
    if (load) return <HoursLeft load={load} />;
    if (items.length === 0 || !planned) return null;
    return (
      <span className="w-full rounded-sm border border-dashed border-strong px-1 py-0.5 text-caption-md-medium break-words text-secondary tabular-nums">
        {format.planned(planned)}
      </span>
    );
  };

  const renderItems = () => (
    <>
      {away && (
        <span className="flex w-full items-center gap-1 rounded-sm border border-dashed border-strong bg-layer-2 px-1 py-0.5 text-caption-md-medium text-secondary">
          <Icon icon={UserMinusOutline} tint="secondary" />
          <span className="min-w-0 break-words">{away}</span>
        </span>
      )}
      {items.map((item, index) => (
        <Chip key={item.key} item={item} isOpenPosition={isOpenPosition} isHidden={index >= shownCount} />
      ))}
      {items.length > shownCount && (
        <span className="px-1.5 text-caption-md-regular text-tertiary print:hidden">
          {t("planning.overview.more", { count: items.length - shownCount })}
        </span>
      )}
      {load?.status === "over" && (
        <span className="flex items-center gap-1 px-1 text-caption-md-medium text-danger-primary">
          <Icon icon={WarningTriangleOutline} tint="danger" />
          <span className="min-w-0 break-words">{texts.getExcess(load)}</span>
        </span>
      )}
    </>
  );

  return (
    <td
      className={cn("h-px border-r border-b border-subtle p-0 align-top", {
        "bg-layer-1": isDayOff,
        "bg-accent-subtle/40": isToday,
      })}
    >
      <button
        type="button"
        onClick={onOpen}
        aria-label={format.labelled(label, details.join(", ") || t("planning.nothing_planned"))}
        title={details.join("\n")}
        className={cn(
          "flex size-full min-h-11 flex-col gap-1 p-1 text-left outline-none hover:bg-layer-transparent-hover focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-inset",
          { "ring-1 ring-danger-strong ring-inset": load?.status === "over" }
        )}
      >
        {isHoursLeft ? renderHoursLeft() : renderItems()}
      </button>
    </td>
  );
}
