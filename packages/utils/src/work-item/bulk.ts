/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TBulkIssueProperties, TBulkOperationsPayload, TIssue } from "@plane/types";

/** How many work items the server changes or deletes in one request. */
export const BULK_UPDATE_LIMIT = 100;

/** How many of the work items at fault are named. */
const NAMED_ITEMS_LIMIT = 5;

const REASONS = [
  "invalid_issue_ids",
  "start_after_due_date",
  "blocked_by_incomplete_issues",
  "issues_not_found",
  "invalid_assignees",
  "invalid_state",
  "invalid_labels",
] as const;

export type TBulkUpdateProblemReason = (typeof REASONS)[number] | "unknown";

export type TBulkProblemItems = {
  /** Those that are named. */
  names: string[];
  /** How many more there are. */
  moreCount: number;
};

/** Names the first of the work items at fault. One without a name, because it is gone, is only counted. */
export const getBulkProblemItems = (
  issueIds: string[],
  getName: (issueId: string) => string | undefined
): TBulkProblemItems => {
  const names = issueIds
    .map(getName)
    .filter((name): name is string => !!name)
    .slice(0, NAMED_ITEMS_LIMIT);
  return { names, moreCount: issueIds.length - names.length };
};

/** Why the server changed nothing, from whatever a failed request threw. */
export const getBulkUpdateProblem = (error: unknown): { reason: TBulkUpdateProblemReason; issueIds: string[] } => {
  const { code, issue_ids: issueIds } = (typeof error === "object" && error ? error : {}) as Record<string, unknown>;
  return {
    reason: REASONS.find((reason) => reason === code) ?? "unknown",
    issueIds: Array.isArray(issueIds) ? issueIds.map(String) : [],
  };
};

/** The text that says why. Too many work items is the only wrong choice of them that people can make. */
export const getBulkProblemKey = (reason: string): string =>
  reason === "invalid_issue_ids" ? "issue.bulk.limit" : `issue.bulk.problem.${reason}`;

/**
 * The request that makes the chosen changes. Undefined when there is nothing to change: labels are only added, so an
 * empty list of them is no change, while an empty list of assignees takes everybody off.
 */
export const getBulkUpdatePayload = (
  issueIds: string[],
  chosen: Partial<TBulkIssueProperties>
): TBulkOperationsPayload | undefined => {
  const { add_label_ids: labelIds, ...others } = chosen;
  const properties: Partial<TBulkIssueProperties> = Object.fromEntries(
    Object.entries(others).filter(([, value]) => value !== undefined)
  );
  if (labelIds?.length) properties.add_label_ids = labelIds;
  if (issueIds.length === 0 || Object.keys(properties).length === 0) return undefined;
  return { issue_ids: issueIds, properties };
};

/**
 * The sub-work items of every level that are deleted together with the given work items, without these themselves.
 * With `onlyCreatedBy`, as for a person who is not an admin, what others created is kept with everything under it.
 */
export const getDescendantIds = (
  issueIds: string[],
  issues: Pick<TIssue, "id" | "parent_id" | "created_by">[],
  onlyCreatedBy?: string
): string[] => {
  const children = new Map<string, string[]>();
  for (const { id, parent_id: parentId, created_by: createdBy } of issues) {
    if (!parentId || (onlyCreatedBy !== undefined && createdBy !== onlyCreatedBy)) continue;
    children.set(parentId, [...(children.get(parentId) ?? []), id]);
  }
  // A set takes no work item twice, and going through it also reaches those that are added on the way
  const found = new Set(issueIds);
  for (const id of found) children.get(id)?.forEach((childId) => found.add(childId));
  return [...found].slice(new Set(issueIds).size);
};
