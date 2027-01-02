/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Control } from "react-hook-form";
import { useController, useWatch } from "react-hook-form";
// plane imports
import type { TWorkItemPlan } from "@plane/services";
import type { TIssue } from "@plane/types";
// local imports
import { WorkItemHoursDetails } from "./hours-details";

type Props = {
  control: Control<TIssue>;
  workspaceSlug: string;
  projectId: string;
  issueId?: string;
  /** Changes what decides the planning, and the due date with it. */
  onPlanChange: (changes: Partial<TWorkItemPlan>) => void;
};

/** The details of the hours in the dialog, where nothing is saved yet. */
export function FormHoursDetails(props: Props) {
  const { control, workspaceSlug, projectId, issueId, onPlanChange } = props;
  // form info
  const { field: overtime } = useController({ control, name: "is_overtime" });
  const { field: wantedRole } = useController({ control, name: "wanted_role" });
  const { field: shares } = useController({ control, name: "hour_shares" });
  const [hours, startDate, targetDate, assigneeIds] = useWatch({
    control,
    name: ["estimated_hours", "start_date", "target_date", "assignee_ids"],
  });

  return (
    <WorkItemHoursDetails
      workspaceSlug={workspaceSlug}
      projectId={projectId}
      issueId={issueId}
      isLive
      className="max-h-52 overflow-y-auto"
      plan={{
        estimated_hours: hours ?? null,
        is_overtime: overtime.value ?? false,
        wanted_role: wantedRole.value ?? "",
        hour_shares: shares.value ?? {},
        start_date: startDate ?? null,
        target_date: targetDate ?? null,
        assignee_ids: assigneeIds ?? [],
      }}
      onChange={onPlanChange}
    />
  );
}
