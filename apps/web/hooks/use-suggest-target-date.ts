/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
// plane imports
import type { TWorkItemPlan } from "@plane/services";
import { suggestTargetDate } from "@plane/services";
import type { TPlainDate } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useWorkCalendar } from "@/hooks/use-work-calendar";

/**
 * Returns a callback that calculates a suggested due date (`target_date`) from a work item's
 * estimated hours, start date, assignees/shares, workspace working calendar, and per-member daily hours.
 */
export const useSuggestTargetDate = (workspaceSlug: string | undefined) => {
  const { data: calendar } = useWorkCalendar(workspaceSlug);
  const {
    workspace: { getWorkspaceMemberDetails },
  } = useMember();

  return useCallback(
    (
      plan: Pick<TWorkItemPlan, "estimated_hours" | "start_date" | "is_overtime" | "assignee_ids" | "hour_shares">
    ): TPlainDate | null => {
      if (!calendar) return null;
      const memberDailyHours: Record<string, number | null | undefined> = {};
      for (const memberId of plan.assignee_ids) {
        memberDailyHours[memberId] = getWorkspaceMemberDetails(memberId)?.daily_hours;
      }
      return suggestTargetDate(plan, calendar, memberDailyHours);
    },
    [calendar, getWorkspaceMemberDetails]
  );
};
