/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// services
import { GitlabService } from "@/services/gitlab.service";

export const gitlabService = new GitlabService();

/** `data` is `null` when the workspace is not connected. Pass no slug to skip the request. */
export const useGitlabConnection = (workspaceSlug: string | undefined) =>
  useSWR(
    workspaceSlug ? `GITLAB_CONNECTION_${workspaceSlug}` : null,
    workspaceSlug ? () => gitlabService.getConnection(workspaceSlug) : null,
    { shouldRetryOnError: false }
  );

/** `data` is `null` when the project was never linked. Polled, since syncs run in the background. */
export const useGitlabProjectSync = (workspaceSlug: string, projectId: string) =>
  useSWR(
    `GITLAB_PROJECT_SYNC_${workspaceSlug}_${projectId}`,
    () => gitlabService.getProjectSync(workspaceSlug, projectId),
    { shouldRetryOnError: false, refreshInterval: 15000 }
  );

/** The backend's `error` message when it sent one. */
export const getGitlabErrorMessage = (error: unknown): string | undefined => {
  const message = (error as { error?: unknown } | undefined)?.error;
  return typeof message === "string" && message ? message : undefined;
};
