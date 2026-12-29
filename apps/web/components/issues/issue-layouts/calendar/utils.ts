/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { differenceInCalendarDays } from "date-fns/differenceInCalendarDays";
import type { TCalendarDisplayMode, TIssue } from "@plane/types";
import { getDate, shiftCalendarIsoDate } from "@plane/utils";

export const handleDragDrop = async (
  issueId: string,
  sourceDate: string,
  destinationDate: string,
  workspaceSlug: string | undefined,
  projectId: string | undefined,
  updateIssue?: (projectId: string, issueId: string, data: Partial<TIssue>) => Promise<void>,
  displayMode: TCalendarDisplayMode = "due_date",
  issue?: TIssue
) => {
  if (!workspaceSlug || !projectId || !updateIssue) return;

  if (sourceDate === destinationDate) return;

  if (displayMode === "start_date") {
    return await updateIssue(projectId, issueId, {
      id: issueId,
      start_date: destinationDate,
    });
  }

  if (displayMode === "date_range" && issue) {
    const sourceParsed = getDate(sourceDate);
    const destParsed = getDate(destinationDate);
    if (!sourceParsed || !destParsed) return;
    const deltaDays = differenceInCalendarDays(destParsed, sourceParsed);
    if (deltaDays === 0) return;

    const payload: Partial<TIssue> = { id: issueId };
    if (issue.start_date) payload.start_date = shiftCalendarIsoDate(issue.start_date, deltaDays);
    if (issue.target_date) payload.target_date = shiftCalendarIsoDate(issue.target_date, deltaDays);
    if (!payload.start_date && !payload.target_date) {
      payload.target_date = destinationDate;
    }

    return await updateIssue(projectId, issueId, payload);
  }

  const updatedIssue = {
    id: issueId,
    target_date: destinationDate,
  };

  return await updateIssue(projectId, updatedIssue.id, updatedIssue);
};
