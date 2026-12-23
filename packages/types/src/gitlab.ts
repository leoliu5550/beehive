/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** The workspace's GitLab server. The access token is write-only and never part of a response. */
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

/** A GitLab project or group that a Plane project can sync with. */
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
  is_active: boolean;
  last_synced_at: string | null;
  /** Empty when the last sync succeeded. */
  last_error: string;
};

export type TGitlabProjectSyncPayload = {
  source_type: TGitlabSourceType;
  source_id: number;
  /** Required for a group, ignored for a project. */
  default_gitlab_project_id?: number;
  include_confidential?: boolean;
  is_active?: boolean;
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
