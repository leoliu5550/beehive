/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { sumProjectOverviews } from "@plane/services";
import type { TProjectOverview } from "@plane/types";
// local imports
import { usePlanningFormat } from "../use-planning-format";
import { OverdueCount, PlannedHours } from "./values";

type Props = {
  projects: TProjectOverview[];
};

/** What all projects come to, in one line. */
export function ProjectsOverviewSums(props: Props) {
  const { projects } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const sums = sumProjectOverviews(projects);
  const items: { key: string; label: string; value: ReactNode }[] = [
    { key: "projects", label: t("common.projects"), value: format.number(projects.length) },
    { key: "overdue", label: t("planning.projects.overdue"), value: <OverdueCount count={sums.overdue} /> },
    { key: "due", label: t("planning.projects.due_this_week"), value: format.number(sums.due_this_week) },
    {
      key: "hours",
      label: t("planning.projects.hours_this_week"),
      value: <PlannedHours hours={sums.week_hours} openHours={sums.week_open_hours} />,
    },
  ];

  return (
    <dl className="flex flex-wrap gap-x-10 gap-y-3 border-b border-subtle px-page-x py-3">
      {items.map(({ key, label, value }) => (
        <div key={key} className="flex flex-col gap-0.5">
          <dt className="text-body-xs-medium text-tertiary">{label}</dt>
          <dd className="text-body-md-semibold text-primary tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
