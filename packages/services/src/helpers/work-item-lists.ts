/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type {
  TMyWorkItems,
  TPlainDate,
  TProjectItemsKind,
  TProjectOverview,
  TProjectsOverview,
  TWorkItemFilterExpression,
} from "@plane/types";
import { sortProjectOverviews } from "./projects-overview";

/** The states of what is neither completed nor cancelled. */
const OPEN_STATE_GROUPS = "backlog,unstarted,started";

/** The filter that shows, in the list of a project, the work items that one of its numbers counts. */
export const getProjectItemsFilter = (
  kind: TProjectItemsKind,
  { today, week }: Pick<TProjectsOverview, "today" | "week">
): TWorkItemFilterExpression => {
  switch (kind) {
    case "overdue":
      return { is_overdue: true };
    case "due_this_week":
      return { and: [{ target_date__range: `${today},${week.end}` }, { state_group__in: OPEN_STATE_GROUPS }] };
    case "in_progress":
      return { state_group__in: "started" };
    case "unassigned":
      return { and: [{ is_unassigned: true }, { state_group__in: OPEN_STATE_GROUPS }] };
  }
};

/** The projects that somebody leads, those with the most overdue first. */
export const getLedProjects = (
  projects: TProjectOverview[],
  userId: string | undefined,
  compareNames?: (a: string, b: string) => number
): TProjectOverview[] =>
  sortProjectOverviews(
    projects.filter(({ leads }) => leads.some(({ id }) => id === userId)),
    { column: "overdue", direction: "desc" },
    compareNames
  );

/** The projects with the most overdue work items, without those that have none. */
export const getMostOverdueProjects = (
  projects: TProjectOverview[],
  limit: number,
  compareNames?: (a: string, b: string) => number
): TProjectOverview[] =>
  sortProjectOverviews(
    projects.filter(({ overdue }) => overdue > 0),
    { column: "overdue", direction: "desc" },
    compareNames
  ).slice(0, limit);

/** How many work items of the user are late or due until Sunday. */
export const countMyWorkItems = ({ overdue, today_items, this_week }: TMyWorkItems): number =>
  overdue.total + today_items.total + this_week.total;

/** Whether an open work item should have been done before today. */
export const isPastDue = (targetDate: TPlainDate | null, today: TPlainDate): boolean =>
  targetDate !== null && targetDate < today;
