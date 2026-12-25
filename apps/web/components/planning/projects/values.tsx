/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { WarningTriangleOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TProjectItemsKind, TProjectOverview } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { usePlanningFormat } from "../use-planning-format";

/** The number whose work items are shown. */
export type TOpenedProjectItems = { project: TProjectOverview; kind: TProjectItemsKind };

/** A number that steps back when there is nothing to count. */
export function Count(props: { count: number }) {
  const { count } = props;
  // hooks
  const format = usePlanningFormat();

  return <span className={cn("tabular-nums", { "text-tertiary": count === 0 })}>{format.number(count)}</span>;
}

/** Stands out, with an icon and not by color alone, as soon as something is overdue. */
export function OverdueCount(props: { count: number }) {
  const { count } = props;
  // hooks
  const format = usePlanningFormat();

  if (count === 0) return <Count count={count} />;
  return (
    <span className="inline-flex items-center gap-1 font-semibold text-danger-primary tabular-nums">
      <Icon icon={WarningTriangleOutline} tint="danger" />
      {format.number(count)}
    </span>
  );
}

type ItemsCountProps = {
  project: TProjectOverview;
  kind: TProjectItemsKind;
  onOpen: (opened: TOpenedProjectItems) => void;
};

/** A number that opens the list of the work items it counts. */
export function ItemsCount(props: ItemsCountProps) {
  const { project, kind, onOpen } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const count = project[kind];

  if (!count) return <Count count={0} />;
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      aria-label={t("planning.projects.show_items", {
        project: project.name,
        kind: t(`planning.projects.${kind}`),
        count: format.number(count),
      })}
      className="-mx-2 cursor-pointer rounded-md px-2 py-1 underline decoration-dotted underline-offset-4 outline-none hover:bg-layer-transparent-hover hover:decoration-solid focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-inset"
      onClick={() => onOpen({ project, kind })}
    >
      {kind === "overdue" ? <OverdueCount count={count} /> : <Count count={count} />}
    </button>
  );
}

/** Hours of people, and apart from them the hours that nobody is assigned to yet. */
export function PlannedHours(props: { hours: number; openHours: number }) {
  const { hours, openHours } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();

  return (
    <span className="tabular-nums">
      <span className={cn({ "text-tertiary": hours === 0 })}>{format.hours(hours)}</span>
      {openHours > 0 && (
        <span className="text-body-xs-regular text-secondary">
          {" · "}
          {t("planning.projects.not_assigned", { hours: format.number(openHours) })}
        </span>
      )}
    </span>
  );
}
