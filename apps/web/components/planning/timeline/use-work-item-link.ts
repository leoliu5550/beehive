/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { MouseEvent } from "react";
// plane imports
import { generateWorkItemLink } from "@plane/utils";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";

/** Links to the work items of a project, which open beside the planning. Clicks for a new tab still follow the link. */
export const useWorkItemLink = (workspaceSlug: string, projectId: string) => {
  // store hooks
  const { setPeekIssue } = useIssueDetail();
  const { getProjectIdentifierById } = useProject();
  // derived values
  const identifier = getProjectIdentifierById(projectId);

  return {
    getKey: (item: { sequence_id: number }) => `${identifier}-${item.sequence_id}`,
    getLinkProps: (item: { id: string; sequence_id: number }) => ({
      href: generateWorkItemLink({
        workspaceSlug,
        projectId,
        issueId: item.id,
        projectIdentifier: identifier,
        sequenceId: item.sequence_id,
      }),
      "data-prevent-progress": true,
      onClick: (event: MouseEvent<HTMLAnchorElement>) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        setPeekIssue({ workspaceSlug, projectId, issueId: item.id });
      },
    }),
  };
};
