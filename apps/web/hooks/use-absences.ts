/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import useSWR, { useSWRConfig } from "swr";
// plane imports
import type { TPlanningColumn } from "@plane/types";
// hooks
import { useRefreshPlanning } from "@/hooks/use-planning";
// services
import { AbsenceService } from "@/services/absence.service";

export const absenceService = new AbsenceService();

const KEY = "ABSENCES";

/**
 * The absences that the user may see in a range, of one person or of all: the own ones, and those the user may change.
 * Nothing is requested without a workspace.
 */
export const useAbsences = (workspaceSlug: string | undefined, range: TPlanningColumn, memberId?: string) =>
  useSWR(
    workspaceSlug ? [KEY, workspaceSlug, range.from, range.to, memberId] : null,
    workspaceSlug ? () => absenceService.list(workspaceSlug, range, memberId) : null,
    { shouldRetryOnError: false, keepPreviousData: true }
  );

/** An absence changes the time that people have. */
export const useRefreshAbsences = (workspaceSlug: string) => {
  const { mutate } = useSWRConfig();
  const refreshPlanning = useRefreshPlanning(workspaceSlug);
  return useCallback(
    () =>
      Promise.all([
        mutate((key) => Array.isArray(key) && key[0] === KEY && key[1] === workspaceSlug),
        refreshPlanning(),
      ]),
    [mutate, refreshPlanning, workspaceSlug]
  );
};
