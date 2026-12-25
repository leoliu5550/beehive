/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { MouseEvent, ReactNode } from "react";
import Link from "next/link";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { WarningTriangleOutline } from "@makeplane/propel/icons";
import { StateGroupIcon } from "@plane/blocks/icons";
import { useTranslation } from "@plane/i18n";
import { isPastDue } from "@plane/services";
import type { TOverviewWorkItem, TPlainDate } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { usePlanningFormat } from "./use-planning-format";

type Props = {
  workItem: TOverviewWorkItem;
  projectIdentifier: string;
  today: TPlainDate;
  /** Without a link, the work item is plain text. */
  href?: string;
  /** Opens the work item in place. Clicks that open a new tab still follow the link. */
  onOpen?: () => void;
  hasState?: boolean;
  hasAssignees?: boolean;
  /** Shown before the due date, such as the name of the project. */
  children?: ReactNode;
};

/** A work item in one line of a list, or in two on a phone. */
export function WorkItemLine(props: Props) {
  const { workItem, projectIdentifier, today, href, onOpen, hasState = true, hasAssignees = false, children } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const { name, state, target_date: targetDate, assignees } = workItem;
  const key = `${projectIdentifier}-${workItem.sequence_id}`;
  const isLate = isPastDue(targetDate, today);
  const people =
    assignees.length > 0
      ? format.list(assignees.map((assignee) => assignee.display_name))
      : t("planning.projects.unassigned");
  const className = "flex flex-wrap items-center gap-x-3 gap-y-1 px-2 py-2";

  const content = (
    <>
      <span className="flex min-w-0 grow basis-60 items-start gap-2">
        {hasState && state && (
          <span className="flex h-5 shrink-0 items-center" title={state.name}>
            <StateGroupIcon stateGroup={state.group} color={state.color} />
            <span className="sr-only">{state.name}</span>
          </span>
        )}
        <span className="shrink-0 text-caption-md-regular leading-5 whitespace-nowrap text-tertiary">{key}</span>
        {/* a confidential title is replaced by the key, which is already there */}
        {name !== key && <span className="min-w-0 text-body-sm-medium break-words text-primary">{name}</span>}
      </span>
      <span className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-body-xs-regular text-secondary">
        {children}
        {hasAssignees && (
          <span className={cn("max-w-48 truncate", { "text-tertiary": assignees.length === 0 })} title={people}>
            {people}
          </span>
        )}
        {targetDate ? (
          <span
            className={cn("inline-flex items-center gap-1 whitespace-nowrap", { "text-danger-primary": isLate })}
            title={isLate ? t("planning.projects.overdue") : undefined}
          >
            {isLate && (
              <>
                <Icon icon={WarningTriangleOutline} tint="danger" />
                <span className="sr-only">{t("planning.projects.overdue")}</span>
              </>
            )}
            {format.dueDate(targetDate, today)}
          </span>
        ) : (
          <span className="whitespace-nowrap text-tertiary">{t("planning.projects.no_due_date")}</span>
        )}
      </span>
    </>
  );

  if (!href) return <div className={className}>{content}</div>;

  const handleClick = (event: MouseEvent<HTMLAnchorElement>) => {
    if (!onOpen || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onOpen();
  };
  return (
    <Link
      href={href}
      onClick={handleClick}
      data-prevent-progress={onOpen ? true : undefined}
      className={cn(
        className,
        "rounded-md outline-none hover:bg-layer-transparent-hover focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-inset"
      )}
    >
      {content}
    </Link>
  );
}
