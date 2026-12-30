/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IState, TIssue, TIssueDependencySummary, TStateGroups } from "@plane/types";

export const BLOCKED_BY_ERROR_CODE = "blocked_by_incomplete_issues";

export type TBlockedByApiError = {
  code: typeof BLOCKED_BY_ERROR_CODE;
  error?: string;
  blocking_count: number;
  blocking_issues: TIssueDependencySummary[];
};

/** Only completed prerequisites satisfy a blocked_by dependency; cancelled counts as incomplete. */
export const isPrerequisiteCompleted = (stateGroup?: TStateGroups | string | null): boolean =>
  stateGroup === "completed";

/** Target state groups that cannot be entered while prerequisite work items are incomplete. */
export const isBlockedTargetStateGroup = (stateGroup?: TStateGroups | string | null): boolean =>
  stateGroup === "started" || stateGroup === "completed";

export const formatDependencyItemLabel = (
  item: Pick<TIssueDependencySummary, "project_identifier" | "sequence_id" | "name">
): string => (item.project_identifier ? `${item.project_identifier}-${item.sequence_id} ${item.name}` : item.name);

export const getIncompleteBlockers = (
  issue: Pick<TIssue, "blocked_by_issues"> | undefined,
  getIssueById: (issueId: string) => TIssue | undefined,
  getStateById: (stateId: string | null | undefined) => IState | undefined,
  getProjectIdentifierById?: (projectId: string | null | undefined) => string | undefined
): TIssueDependencySummary[] => {
  const blockers = issue?.blocked_by_issues;
  if (!blockers || blockers.length === 0) return [];

  const resolved: TIssueDependencySummary[] = [];
  for (const blocker of blockers) {
    const liveIssue = getIssueById(blocker.id);
    const liveStateId = liveIssue?.state_id ?? blocker.state_id;
    const liveState = liveStateId ? getStateById(liveStateId) : undefined;
    const stateGroup = liveState?.group ?? liveIssue?.state__group ?? blocker.state_group ?? null;

    if (isPrerequisiteCompleted(stateGroup)) continue;

    const projectId = liveIssue?.project_id ?? blocker.project_id;
    const projectIdentifier = blocker.project_identifier || getProjectIdentifierById?.(projectId) || "";

    resolved.push({
      id: blocker.id,
      sequence_id: liveIssue?.sequence_id ?? blocker.sequence_id,
      name: liveIssue?.name ?? blocker.name,
      project_id: projectId,
      project_identifier: projectIdentifier,
      state_id: liveStateId ?? null,
      state_name: liveState?.name ?? blocker.state_name ?? null,
      state_group: stateGroup,
    });
  }
  return resolved;
};

export const getBlockedByErrorFromApi = (error: unknown): TBlockedByApiError | null => {
  if (!error || typeof error !== "object") return null;
  const candidate =
    "code" in error
      ? (error as Record<string, unknown>)
      : "response" in error &&
          error.response &&
          typeof error.response === "object" &&
          "data" in error.response &&
          error.response.data &&
          typeof error.response.data === "object"
        ? (error.response.data as Record<string, unknown>)
        : null;

  if (!candidate || candidate.code !== BLOCKED_BY_ERROR_CODE) return null;

  const blockingIssues = Array.isArray(candidate.blocking_issues)
    ? (candidate.blocking_issues as TIssueDependencySummary[])
    : [];
  const blockingCount = typeof candidate.blocking_count === "number" ? candidate.blocking_count : blockingIssues.length;

  return {
    code: BLOCKED_BY_ERROR_CODE,
    error: typeof candidate.error === "string" ? candidate.error : undefined,
    blocking_count: blockingCount,
    blocking_issues: blockingIssues,
  };
};

export const getBlockedStateErrorToast = (
  error: unknown,
  t: (key: string, params?: Record<string, unknown>) => string
): { title: string; message: string } | null => {
  const blockedError = getBlockedByErrorFromApi(error);
  if (!blockedError) return null;

  if (blockedError.blocking_issues.length > 0) {
    const names = blockedError.blocking_issues.slice(0, 3).map(formatDependencyItemLabel).join(", ");
    const remaining = blockedError.blocking_count - Math.min(blockedError.blocking_issues.length, 3);
    const itemsText = remaining > 0 ? `${names} (+${remaining})` : names;
    return {
      title: t("issue.dependency.state_blocked_title"),
      message: t("issue.dependency.state_blocked_message", { items: itemsText }),
    };
  }

  return {
    title: t("issue.dependency.state_blocked_title"),
    message: t("issue.dependency.state_blocked_count_message", { count: blockedError.blocking_count }),
  };
};
