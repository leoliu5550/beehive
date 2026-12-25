/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TStateGroups } from "./state";

/** The GitLab server of a project. The access token is write-only and never part of a response. */
export type TGitlabConnection = {
  id: string;
  url: string;
  gitlab_username: string;
};

export type TGitlabConnectionPayload = {
  url: string;
  token: string;
};

export type TGitlabSourceType = "project" | "group";

/** A GitLab project or group that a Beehive project can sync with. */
export type TGitlabSource = {
  id: number;
  name: string;
  full_path: string;
  web_url: string;
};

export type TGitlabProjectSync = {
  id: string;
  source_type: TGitlabSourceType;
  source_id: number;
  source_path: string;
  default_gitlab_project_id: number;
  include_confidential: boolean;
  /** Applied to a work item when it is created, unless its creator chose otherwise. */
  sync_new_items_by_default: boolean;
  is_active: boolean;
  last_synced_at: string | null;
  /** Empty when the last sync succeeded. */
  last_error: string;
};

/** Without `sync_new_items_by_default`, which has its own request and is kept as it is. */
export type TGitlabProjectSyncPayload = {
  source_type: TGitlabSourceType;
  source_id: number;
  /** Required for a group, ignored for a project. */
  default_gitlab_project_id?: number;
  include_confidential?: boolean;
  is_active?: boolean;
};

/** Whether a work item syncs with GitLab, in a project that does. */
export type TGitlabWorkItemSync = {
  enabled: boolean;
  /** It has a GitLab issue, which stays linked while the sync is off. */
  is_linked: boolean;
  /** Of the GitLab issue, `null` when there is none or the user may not see it. */
  url: string | null;
  can_change: boolean;
};

/** The GitLab issue of a work item. GitLab is where the times are kept; these are the last ones read. */
export type TGitlabWorkItem = {
  web_url: string;
  /** In seconds, 0 when there is none. */
  time_estimate: number;
  /** In seconds, 0 when there is none. */
  time_spent: number;
};

/** In whole minutes, given in seconds. */
export type TGitlabWorkItemPayload = {
  /** 0 removes the estimate. */
  time_estimate?: number;
  /** Added to the time spent, so a negative number corrects it. */
  add_time_spent?: number;
};

/** A GitLab label that can stand for a state. */
export type TGitlabLabel = {
  name: string;
  color: string;
  /** It belongs to a group above the synced one, or above the synced project. */
  is_inherited: boolean;
};

export type TGitlabStateLabelChoice = {
  state_id: string;
  /** The name of a GitLab label, `null` for the default. */
  label: string | null;
};

/** How GitLab shows a state. */
export type TGitlabStateLabel = {
  state_id: string;
  name: string;
  color: string;
  group: TStateGroups;
  /** The name of the GitLab label, `null` when an issue is just open or closed. */
  label: string | null;
  /** `false` when somebody chose the label. */
  is_default: boolean;
};
