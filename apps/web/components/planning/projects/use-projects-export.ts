/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TCsvCell } from "@plane/services";
import type { TProjectOverview } from "@plane/types";
// local imports
import { usePlanningFormat } from "../use-planning-format";

/** The table of the projects for a file, in the order on screen. What a cell shows as two numbers gets two columns. */
export const useProjectsExport = () => {
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();

  return (projects: TProjectOverview[]): TCsvCell[][] => [
    [
      t("common.project"),
      t("project_role_details.admin.title"),
      t("common.completed"),
      t("planning.export.total"),
      t("planning.projects.in_progress"),
      t("planning.projects.overdue"),
      t("planning.projects.due_this_week"),
      t("planning.projects.unassigned"),
      t("planning.projects.hours_this_week"),
      t("planning.export.week_open_hours"),
    ],
    ...projects.map((project) => [
      project.name,
      format.list(project.leads.map((lead) => lead.display_name)),
      project.completed,
      project.total,
      project.in_progress,
      project.overdue,
      project.due_this_week,
      project.unassigned,
      project.week_hours,
      project.week_open_hours,
    ]),
  ];
};
