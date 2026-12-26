/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId, useState } from "react";
import Link from "next/link";
import { observer } from "mobx-react";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Icon } from "@makeplane/propel/components/icon";
import { ChevronDownOutline, ChevronRightOutline, WarningTriangleOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { getMissingDates } from "@plane/services";
import type { TUnscheduledWorkItem } from "@plane/types";
// local imports
import { usePersonName } from "../person-name";
import { usePlanningFormat } from "../use-planning-format";
import { useWorkItemLink } from "./use-work-item-link";

const MISSING_DATES = {
  both: "planning.work_items.no_dates",
  start: "planning.work_items.no_start",
  due: "planning.work_items.no_due",
} as const;

const getReasonKey = (item: TUnscheduledWorkItem) => {
  if (item.reason === "no_dates") return MISSING_DATES[getMissingDates(item) ?? "both"];
  return `planning.work_items.${item.reason}` as const;
};

type Props = {
  workspaceSlug: string;
  projectId: string;
  items: TUnscheduledWorkItem[];
  /** The number of all, of which `items` may only have the first. */
  total: number;
  isInitiallyOpen: boolean;
};

/** The work items that lack something for taking time, so that none is missing without a word. */
export const UnscheduledWorkItems = observer(function UnscheduledWorkItems(props: Props) {
  const { workspaceSlug, projectId, items, total, isInitiallyOpen } = props;
  // states
  const [isOpen, setIsOpen] = useState(isInitiallyOpen);
  const contentId = useId();
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  const { getKey, getLinkProps } = useWorkItemLink(workspaceSlug, projectId);

  const getPeople = (item: TUnscheduledWorkItem) => {
    if (item.assignee_ids.length > 0) return format.list(item.assignee_ids.map(getPersonName));
    return item.wanted_role ? t("issue.hours.wanted_engineer") : t("planning.projects.unassigned");
  };

  return (
    <section className="shrink-0 border-b border-subtle">
      <h2>
        <button
          type="button"
          className="flex w-full items-center gap-2 px-page-x py-2 text-left text-body-xs-medium text-primary outline-none hover:bg-layer-transparent-hover focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-inset"
          onClick={() => setIsOpen(!isOpen)}
          aria-expanded={isOpen}
          aria-controls={isOpen ? contentId : undefined}
        >
          <Icon icon={isOpen ? ChevronDownOutline : ChevronRightOutline} tint="secondary" />
          <Icon icon={WarningTriangleOutline} tint="secondary" />
          {`${t("planning.work_items.unscheduled")} (${format.number(total)})`}
        </button>
      </h2>
      {isOpen && (
        <div id={contentId} className="max-h-56 overflow-y-auto px-page-x pb-3">
          <p className="pb-1 text-body-xs-regular text-secondary">{t("planning.work_items.unscheduled_description")}</p>
          <ul>
            {items.map((item) => {
              const key = getKey(item);
              return (
                <li key={item.id}>
                  <Link
                    {...getLinkProps(item)}
                    className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-2 py-1.5 outline-none hover:bg-layer-transparent-hover focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-inset"
                  >
                    <span className="flex min-w-0 grow basis-60 items-baseline gap-2">
                      <span className="shrink-0 text-caption-md-regular text-tertiary">{key}</span>
                      {item.name !== key && (
                        <span className="min-w-0 text-body-sm-medium break-words text-primary">{item.name}</span>
                      )}
                    </span>
                    <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-body-xs-regular text-secondary">
                      <span>{getPeople(item)}</span>
                      <Badge variant="warning" size="sm" label={t(getReasonKey(item))} />
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
          {items.length < total && (
            <p className="px-2 pt-1 text-body-xs-regular text-tertiary">
              {t("planning.projects.items_first", { shown: format.number(items.length), total: format.number(total) })}
            </p>
          )}
        </div>
      )}
    </section>
  );
});
