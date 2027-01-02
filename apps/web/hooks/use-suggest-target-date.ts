/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
// plane imports
import type { TWorkItemPlan } from "@plane/services";
import { getTargetDateChange, getWorkItemPlan, isSuggestedTargetDate, suggestTargetDate } from "@plane/services";
import type { TIssue, TPlainDate } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useWorkCalendar } from "@/hooks/use-work-calendar";

/**
 * Keeps the due date of a work item in step with its hours, start date and people. `autoFilled` is the due date that was
 * filled in and not touched since; leave it out for a saved work item, where that is not known.
 */
export const useSuggestTargetDate = (workspaceSlug: string | undefined) => {
  const { data: calendar } = useWorkCalendar(workspaceSlug);
  const {
    workspace: { getWorkspaceMemberDetails },
  } = useMember();

  const suggest = useCallback(
    (plan: TWorkItemPlan): TPlainDate | null =>
      suggestTargetDate(
        plan,
        calendar,
        Object.fromEntries(plan.assignee_ids.map((id) => [id, getWorkspaceMemberDetails(id)?.daily_hours]))
      ),
    [calendar, getWorkspaceMemberDetails]
  );

  /** Whether the due date is a suggestion that nobody has changed. */
  const isSuggested = useCallback(
    (issue: Partial<TIssue>, autoFilled?: TPlainDate | null) =>
      isSuggestedTargetDate({ before: getWorkItemPlan(issue), suggest, autoFilled }),
    [suggest]
  );

  /** The changes, with the due date that they bring along. */
  const withTargetDate = useCallback(
    (issue: Partial<TIssue>, changes: Partial<TWorkItemPlan>, autoFilled?: TPlainDate | null) => {
      const targetDate = getTargetDateChange({ before: getWorkItemPlan(issue), changes, suggest, autoFilled });
      return targetDate === undefined ? changes : { ...changes, target_date: targetDate };
    },
    [suggest]
  );

  return { isSuggested, withTargetDate };
};
