/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import { getProjectShares, sumDays } from "@plane/services";
import type { TPlanningColumn, TPlanningMember } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import type { TProjectColor } from "../project-colors";
import { usePlanningFormat } from "../use-planning-format";

type Props = {
  workspaceSlug: string;
  member: TPlanningMember;
  range: TPlanningColumn;
  getProject: (projectId: string) => { name: string; color: TProjectColor };
};

/** How the planned hours of a person are spread over projects. */
export function ProjectShares(props: Props) {
  const { workspaceSlug, member, range, getProject } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const sum = sumDays(member.days, range.from, range.to);
  const shares = getProjectShares(sum.by_project);
  const overtime = Object.entries(sum.overtime_by_project);

  return (
    <div className="flex flex-col items-start gap-4">
      {shares.length > 0 && (
        <div className="flex w-full flex-col gap-2">
          <h3 className="text-body-xs-semibold text-secondary">{t("planning.overview.shares")}</h3>
          <ul className="flex flex-col gap-2.5">
            {shares.map(({ projectId, hours, percent }) => {
              const { name, color } = getProject(projectId);
              return (
                <li key={projectId} className="flex flex-col gap-1">
                  <span className="flex items-baseline justify-between gap-3 text-body-sm-regular text-primary">
                    <span className="min-w-0 break-words">{name}</span>
                    <span className="shrink-0 tabular-nums">
                      {format.percent(percent)} · {format.hours(hours)}
                    </span>
                  </span>
                  <span className="h-1.5 w-full overflow-hidden rounded-full bg-layer-1" aria-hidden>
                    <span className={cn("block h-full rounded-full", color.dot)} style={{ width: `${percent}%` }} />
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {overtime.length > 0 && (
        <div className="flex w-full flex-col gap-1">
          <h3 className="text-body-xs-semibold text-secondary">{t("planning.overtime")}</h3>
          <ul className="flex flex-col gap-1">
            {overtime.map(([projectId, hours]) => (
              <li
                key={projectId}
                className="flex items-baseline justify-between gap-3 text-body-sm-regular text-primary"
              >
                <span className="min-w-0 break-words">{getProject(projectId).name}</span>
                <span className="shrink-0 tabular-nums">{format.hours(hours)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <Button
        variant="secondary"
        size="md"
        stretch="auto"
        nativeButton={false}
        render={<Link href={`/${workspaceSlug}/profile/${member.member_id}`} />}
        label={t("planning.overview.work_items")}
      />
    </div>
  );
}
