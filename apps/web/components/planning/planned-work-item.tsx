/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
import { observer } from "mobx-react";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Icon } from "@makeplane/propel/components/icon";
import { TickOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TPlannedWorkItem } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { usePersonName } from "./person-name";
import { usePlanningFormat } from "./use-planning-format";

type Props = {
  item: TPlannedWorkItem;
  /** Of a project the user may not look into, only the name is known. */
  project: { name: string; identifier: string; dot: string };
  /** Left out when the user may not open the work item. */
  href?: string;
};

/** Everything about a work item that takes time, for lists in dialogs. */
export const PlannedWorkItem = observer(function PlannedWorkItem(props: Props) {
  const { item, project, href } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const key = `${project.identifier}-${item.sequence_id}`;
  const name = item.is_other ? project.name : `${key} ${item.name === key ? "" : item.name}`.trim();
  const person = item.member_id ? getPersonName(item.member_id) : t("planning.open_position");

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-subtle p-3">
      <div className="flex min-w-0 flex-col gap-1">
        <p className="flex min-w-0 items-center gap-2 text-body-sm-medium text-primary">
          <span className={cn("size-2 shrink-0 rounded-full", project.dot)} aria-hidden />
          <Icon icon={WorkItemsOutline} tint="secondary" />
          <span className="sr-only">{t("planning.work_items.item")}</span>
          {href && !item.is_other ? (
            <Link href={href} className="min-w-0 break-words hover:underline">
              {name}
            </Link>
          ) : (
            <span className="min-w-0 break-words">{name}</span>
          )}
        </p>
        <p className="text-body-xs-regular text-secondary">
          {[!item.is_other && project.name, person].filter(Boolean).join(" · ")}
        </p>
        <p className="text-body-xs-regular text-secondary">{format.workItemSchedule(item)}</p>
      </div>
      {item.is_other && <p className="text-body-xs-regular text-tertiary">{t("planning.other_project")}</p>}
      {(item.is_completed || item.is_member_active === false || (!item.member_id && item.wanted_role)) && (
        <div className="flex flex-wrap gap-2">
          {!item.member_id && item.wanted_role && (
            <Badge variant="info" size="sm" label={t("issue.hours.wanted_engineer")} />
          )}
          {item.is_completed && (
            <Badge
              variant="success"
              size="sm"
              startIcon={<Icon icon={TickOutline} />}
              label={t("planning.work_items.completed")}
            />
          )}
          {item.is_member_active === false && <Badge variant="warning" size="sm" label={t("planning.inactive")} />}
        </div>
      )}
    </div>
  );
});
