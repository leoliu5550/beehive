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
import { WorkCalendarService } from "@/services/work-calendar.service";

export const workCalendarService = new WorkCalendarService();

const KEY = "WORK_CALENDAR";

/**
 * Working time and special days, the latter only within the range, or all without one. Nothing is requested without a
 * workspace. While another range loads, `data` still has the days of the previous one and `isLoading` is true.
 */
export const useWorkCalendar = (workspaceSlug: string | undefined, range?: TPlanningColumn) =>
  useSWR(
    workspaceSlug ? [KEY, workspaceSlug, range?.from, range?.to] : null,
    workspaceSlug ? () => workCalendarService.retrieve(workspaceSlug, range) : null,
    { shouldRetryOnError: false, keepPreviousData: true }
  );

/** The calendar changes the hours of everything that is planned, and of the absences. */
export const useRefreshWorkCalendar = (workspaceSlug: string) => {
  const { mutate } = useSWRConfig();
  const refreshPlanning = useRefreshPlanning(workspaceSlug);
  return useCallback(
    () =>
      Promise.all([
        mutate((key) => Array.isArray(key) && (key[0] === KEY || key[0] === "ABSENCES") && key[1] === workspaceSlug),
        refreshPlanning(),
      ]),
    [mutate, refreshPlanning, workspaceSlug]
  );
};
