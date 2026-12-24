/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane imports
import type { TGitlabConnection, TGitlabProjectSync } from "@plane/types";
// services
import { GitlabService } from "@/services/gitlab.service";

export const gitlabService = new GitlabService();

const getConnectionKey = (workspaceSlug: string) => `GITLAB_CONNECTION_${workspaceSlug}`;

const getProjectSyncKey = (workspaceSlug: string, projectId: string) =>
  `GITLAB_PROJECT_SYNC_${workspaceSlug}_${projectId}`;

/** `data` is `null` when the workspace is not connected. Pass no slug to skip the request. */
export const useGitlabConnection = (workspaceSlug: string | undefined) =>
  useSWR(
    workspaceSlug ? getConnectionKey(workspaceSlug) : null,
    workspaceSlug ? () => gitlabService.getConnection(workspaceSlug) : null,
    { shouldRetryOnError: false }
  );

/** `data` is `null` when the project was never linked. Polled, since syncs run in the background. */
export const useGitlabProjectSync = (workspaceSlug: string, projectId: string) =>
  useSWR(getProjectSyncKey(workspaceSlug, projectId), () => gitlabService.getProjectSync(workspaceSlug, projectId), {
    shouldRetryOnError: false,
    refreshInterval: 15000,
  });

/**
 * What the project syncs with, `undefined` while it does not sync, or that is not known (yet). For pages that
 * are not about GitLab: a workspace is asked for its connection once, and without one nothing else is requested.
 */
export const useActiveGitlabSync = (
  workspaceSlug: string | undefined,
  projectId: string | undefined
): TGitlabProjectSync | undefined => {
  const { data: connection } = useSWR(
    workspaceSlug ? getConnectionKey(workspaceSlug) : null,
    workspaceSlug ? () => gitlabService.getConnection(workspaceSlug) : null,
    {
      shouldRetryOnError: false,
      revalidateIfStale: false,
      revalidateOnFocus: false,
      revalidateOnReconnect: false,
      // the app's default of `true` asks again on every visit
      revalidateOnMount: undefined,
    }
  );
  const { data: sync } = useSWR(
    connection && workspaceSlug && projectId ? getProjectSyncKey(workspaceSlug, projectId) : null,
    workspaceSlug && projectId ? () => gitlabService.getProjectSync(workspaceSlug, projectId) : null,
    { shouldRetryOnError: false }
  );
  return connection && sync?.is_active ? sync : undefined;
};

/** The GitLab labels that stand for the states, in the order of the states. */
export const useGitlabStateLabels = (workspaceSlug: string, projectId: string) =>
  useSWR(
    `GITLAB_STATE_LABELS_${workspaceSlug}_${projectId}`,
    () => gitlabService.getStateLabels(workspaceSlug, projectId),
    { shouldRetryOnError: false }
  );

/**
 * Whether the work item syncs, `data` is `null` when its project does not. Nothing is requested once it is known
 * that the workspace is not connected; the connection itself is not fetched for this.
 */
export const useGitlabWorkItemSync = (workspaceSlug: string, projectId: string, issueId: string) => {
  const { data: connection } = useSWR<TGitlabConnection | null>(getConnectionKey(workspaceSlug), null);
  return useSWR(
    connection === null ? null : `GITLAB_WORK_ITEM_SYNC_${workspaceSlug}_${projectId}_${issueId}`,
    () => gitlabService.getWorkItemSync(workspaceSlug, projectId, issueId),
    {
      shouldRetryOnError: false,
      // the GitLab issue is created in the background, and can be shown once its first sync is done
      refreshInterval: (sync) => (sync?.enabled && !sync.url && sync.can_change ? 15000 : 0),
    }
  );
};

/** `data` is `null` when the work item has no GitLab issue. Only requested while the work item syncs with one. */
export const useGitlabWorkItem = (workspaceSlug: string, projectId: string, issueId: string, isSyncing: boolean) =>
  useSWR(
    isSyncing ? `GITLAB_WORK_ITEM_${workspaceSlug}_${projectId}_${issueId}` : null,
    () => gitlabService.getWorkItem(workspaceSlug, projectId, issueId),
    { shouldRetryOnError: false }
  );

/** The backend's `error` message when it sent one. */
export const getGitlabErrorMessage = (error: unknown): string | undefined => {
  const message = (error as { error?: unknown } | undefined)?.error;
  return typeof message === "string" && message ? message : undefined;
};
