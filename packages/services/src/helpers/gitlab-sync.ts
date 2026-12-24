/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TGitlabProjectSync } from "@plane/types";

/** What somebody chose for a new work item, and for which project: another project has its own default. */
export type TGitlabSyncChoice = {
  projectId: string;
  enabled: boolean;
};

type TWorkItemDialog = {
  /** The work item or draft that is edited, if any. */
  issueId: string | undefined;
  isDraft: boolean;
  /** A draft that is about to become a work item. */
  moveToIssue: boolean;
};

/** Whether the dialog makes a work item. Editing one, and saving a draft, does not decide about its sync. */
export function isGitlabSyncChosenInDialog(dialog: TWorkItemDialog): boolean {
  return dialog.moveToIssue || (!dialog.issueId && !dialog.isDraft);
}

/**
 * Whether a new work item syncs with GitLab: what was chosen for this project, or else the project's default.
 * `undefined` when the project does not sync, or that is not known (yet): there is nothing to choose then, and
 * the server decides.
 */
export function getGitlabSyncOfNewWorkItem(
  projectId: string | null | undefined,
  projectSync: Pick<TGitlabProjectSync, "is_active" | "sync_new_items_by_default"> | null | undefined,
  choice: TGitlabSyncChoice | null
): boolean | undefined {
  if (!projectId || !projectSync?.is_active) return undefined;
  return choice?.projectId === projectId ? choice.enabled : projectSync.sync_new_items_by_default;
}
