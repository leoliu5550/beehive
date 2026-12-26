/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Control } from "react-hook-form";
import { useController, useWatch } from "react-hook-form";
// plane imports
import type { TIssue } from "@plane/types";
// local imports
import { WorkItemHoursDetails } from "./hours-details";

type Props = {
  control: Control<TIssue>;
  workspaceSlug: string;
  projectId: string;
  issueId?: string;
  onChange: () => void;
};

/** The details of the hours in the dialog, where nothing is saved yet. */
export function FormHoursDetails(props: Props) {
  const { control, workspaceSlug, projectId, issueId, onChange } = props;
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
      onChange={(changes) => {
        if (changes.is_overtime !== undefined) overtime.onChange(changes.is_overtime);
        if (changes.wanted_role !== undefined) wantedRole.onChange(changes.wanted_role);
        if (changes.hour_shares) shares.onChange(changes.hour_shares);
        onChange();
      }}
    />
  );
}
