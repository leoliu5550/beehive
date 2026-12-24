/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import useSWR, { useSWRConfig } from "swr";
// plane imports
import { ISO_WEEKDAYS } from "@plane/services";
import type { TBookingConflictError, TBookingSchedule, TPlanningColumn } from "@plane/types";
// services
import { PlanningService } from "@/services/planning.service";

export const planningService = new PlanningService();

// Every key starts with this and the workspace, so that a change can refresh all that is shown of the planning
const KEY = "PLANNING";

export const useProjectBookings = (workspaceSlug: string, projectId: string, range: TPlanningColumn) =>
  useSWR(
    [KEY, workspaceSlug, "BOOKINGS", projectId, range.from, range.to],
    () => planningService.getBookings(workspaceSlug, projectId, range.from, range.to),
    { shouldRetryOnError: false, keepPreviousData: true }
  );

/** Who has time for a schedule. Nothing is requested while there is no project or no valid schedule. */
export const useBookingAvailability = (
  workspaceSlug: string,
  projectId: string | null,
  schedule: TBookingSchedule | null,
  exclude?: string
) =>
  useSWR(
    projectId && schedule
      ? [
          KEY,
          workspaceSlug,
          "AVAILABILITY",
          projectId,
          schedule.start_date,
          schedule.end_date,
          schedule.weekdays.join(),
          schedule.hours_per_day,
          exclude,
        ]
      : null,
    projectId && schedule ? () => planningService.getAvailability(workspaceSlug, projectId, schedule, exclude) : null,
    { shouldRetryOnError: false }
  );

/** What takes the time of the project's members in a range, in all projects. For project and workspace admins. */
export const useTakenTime = (workspaceSlug: string, projectId: string, range: TPlanningColumn, isEnabled: boolean) =>
  useBookingAvailability(
    workspaceSlug,
    isEnabled ? projectId : null,
    // the least possible hours, since only what is taken matters here
    { start_date: range.from, end_date: range.to, weekdays: ISO_WEEKDAYS, hours_per_day: 0.25 }
  );

export const usePlanningOverview = (
  workspaceSlug: string,
  range: TPlanningColumn,
  projectId: string | null,
  isEnabled: boolean
) =>
  useSWR(
    isEnabled ? [KEY, workspaceSlug, "OVERVIEW", range.from, range.to, projectId] : null,
    isEnabled ? () => planningService.getOverview(workspaceSlug, range.from, range.to, projectId ?? undefined) : null,
    { shouldRetryOnError: false, keepPreviousData: true }
  );

/** The state of the projects in numbers. Part of the planning, since it has the planned hours of the week. */
export const useProjectsOverview = (workspaceSlug: string) =>
  useSWR([KEY, workspaceSlug, "PROJECTS"], () => planningService.getProjectsOverview(workspaceSlug), {
    shouldRetryOnError: false,
  });

export const useRefreshPlanning = (workspaceSlug: string) => {
  const { mutate } = useSWRConfig();
  return useCallback(
    () => mutate((key) => Array.isArray(key) && key[0] === KEY && key[1] === workspaceSlug),
    [mutate, workspaceSlug]
  );
};

export const getBookingConflict = (error: unknown): TBookingConflictError | undefined =>
  (error as { code?: unknown } | undefined)?.code === "BOOKING_CONFLICT" ? (error as TBookingConflictError) : undefined;

/** The backend's `error` message when it sent one. */
export const getPlanningErrorMessage = (error: unknown): string | undefined => {
  const message = (error as { error?: unknown } | undefined)?.error;
  return typeof message === "string" && message ? message : undefined;
};
