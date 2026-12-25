/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TProjectOverview } from "@plane/types";

export const PROJECT_OVERVIEW_COLUMNS = [
  "name",
  "leads",
  "progress",
  "in_progress",
  "overdue",
  "due_this_week",
  "unassigned",
  "week_hours",
] as const;

export type TProjectOverviewColumn = (typeof PROJECT_OVERVIEW_COLUMNS)[number];

export type TProjectOverviewSort = {
  column: TProjectOverviewColumn;
  direction: "asc" | "desc";
};

type TCompareNames = (a: string, b: string) => number;

/** Projects in trouble come first. */
export const DEFAULT_PROJECT_OVERVIEW_SORT: TProjectOverviewSort = { column: "overdue", direction: "desc" };

/**
 * How much of a project is done in whole percent, `null` without work items. Rounded so that only a project with
 * everything done shows 100, and only one with nothing done shows 0.
 */
export const getProgressPercent = ({
  completed,
  total,
}: Pick<TProjectOverview, "completed" | "total">): number | null => {
  if (total <= 0) return null;
  if (completed <= 0) return 0;
  return Math.min(100, Math.max(1, Math.floor((completed / total) * 100)));
};

/** The sort after a click on a heading: the other direction, or what matters most in a new column first. */
export const getNextProjectOverviewSort = (
  current: TProjectOverviewSort,
  column: TProjectOverviewColumn
): TProjectOverviewSort => {
  if (current.column === column) return { column, direction: current.direction === "asc" ? "desc" : "asc" };
  // names from A to Z and the least progress first, but the highest numbers
  const isAscending = column === "name" || column === "leads" || column === "progress";
  return { column, direction: isAscending ? "asc" : "desc" };
};

const getSortValue = (project: TProjectOverview, column: TProjectOverviewColumn): string | number | null => {
  switch (column) {
    case "leads":
      return project.leads[0]?.display_name ?? null;
    case "progress":
      return project.total > 0 ? project.completed / project.total : null;
    default:
      return project[column];
  }
};

/** Projects that have no value, such as progress without work items, come last in both directions. */
export const sortProjectOverviews = (
  projects: TProjectOverview[],
  { column, direction }: TProjectOverviewSort,
  compareNames: TCompareNames = (a, b) => a.localeCompare(b)
): TProjectOverview[] => {
  const factor = direction === "asc" ? 1 : -1;
  return projects.toSorted((a, b) => {
    const first = getSortValue(a, column);
    const second = getSortValue(b, column);
    const byName = compareNames(a.name, b.name);
    if (first === null || second === null) return Number(first === null) - Number(second === null) || byName;
    const order =
      typeof first === "string" || typeof second === "string"
        ? compareNames(String(first), String(second))
        : first - second;
    return order * factor || byName;
  });
};

/** The projects whose name or identifier contains the text. */
export const filterProjectOverviews = (projects: TProjectOverview[], query: string): TProjectOverview[] => {
  const text = query.trim().toLowerCase();
  if (!text) return projects;
  return projects.filter(({ name, identifier }) =>
    [name, identifier].some((item) => item.toLowerCase().includes(text))
  );
};

export type TProjectOverviewSums = Pick<
  TProjectOverview,
  "overdue" | "due_this_week" | "week_hours" | "week_open_hours"
>;

export const sumProjectOverviews = (projects: TProjectOverview[]): TProjectOverviewSums => {
  const sums: TProjectOverviewSums = { overdue: 0, due_this_week: 0, week_hours: 0, week_open_hours: 0 };
  for (const project of projects) {
    sums.overdue += project.overdue;
    sums.due_this_week += project.due_this_week;
    sums.week_hours += project.week_hours;
    sums.week_open_hours += project.week_open_hours;
  }
  return sums;
};
