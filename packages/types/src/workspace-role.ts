/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TDirectoryChangeData } from "./directory";
import type { TGitlabProjectSync } from "./gitlab";

/** What a custom role can allow in a workspace. A platform admin has every right. */
export type TWorkspaceRight =
  | "projects.overview"
  | "projects.join"
  | "projects.create"
  | "team.overview"
  | "bookings.manage"
  | "roles.watch";

/** The roles every workspace starts with. Without a name of their own, the translated one is shown. */
export type TPreparedRoleKey = "director";

export type TWorkspaceRoleName = {
  key: TPreparedRoleKey | null;
  /** Only empty while there is a `key`. */
  name: string;
};

export type TWorkspaceRole = TWorkspaceRoleName & {
  id: string;
  description: string;
  rights: TWorkspaceRight[];
  member_count: number;
};

export type TWorkspaceRolePayload = Pick<TWorkspaceRole, "name" | "description" | "rights">;

type TProjectName = { id: string; name: string };

type TPersonLite = { id: string; display_name: string; avatar_url?: string | null };

/** The role of somebody in a workspace, as the log keeps it. `null` when the person is not in the workspace. */
export type TMemberRoleSnapshot = {
  role: number;
  custom_role: TWorkspaceRoleName | null;
  /** Only when there are several. */
  custom_roles?: TWorkspaceRoleName[];
} | null;

export type TRoleChangeData = {
  role_created: TWorkspaceRoleName & { rights: TWorkspaceRight[] };
  role_updated: TWorkspaceRoleName & {
    old_name: string;
    added: TWorkspaceRight[];
    removed: TWorkspaceRight[];
  };
  role_deleted: TWorkspaceRoleName & { rights: TWorkspaceRight[] };
  member_role_changed: { member: TPersonLite; from: TMemberRoleSnapshot; to: TMemberRoleSnapshot };
  project_engineer_changed: { project: TProjectName; member: TPersonLite; is_system_engineer: boolean };
};

export type TGitlabMappingSnapshot = Pick<
  TGitlabProjectSync,
  | "source_type"
  | "source_path"
  | "default_gitlab_project_id"
  | "include_confidential"
  | "sync_new_items_by_default"
  | "is_active"
>;

export type TGitlabChangeData = {
  gitlab_connected: { project: TProjectName; url: string };
  gitlab_changed: { project: TProjectName; url: string; old_url: string; token_changed: boolean };
  gitlab_disconnected: { project: TProjectName; url: string };
  gitlab_mapping_changed: {
    project: TProjectName;
    /** `null` when the project was not linked before. */
    from: TGitlabMappingSnapshot | null;
    to: TGitlabMappingSnapshot;
    /** The states that got another label, with the names of the labels. */
    states: { name: string; from: string | null; to: string | null }[];
  };
};

type TChangeData = TRoleChangeData & TGitlabChangeData & TDirectoryChangeData;

/** What happened, by its kind. */
export type TWorkspaceChangeEvent = {
  /** `source` says that the sync with the Active Directory did it, not a person. */
  [K in keyof TChangeData]: { kind: K; data: TChangeData[K] & { source?: "directory" } };
}[keyof TChangeData];

export type TWorkspaceChangeTopic = "roles" | "gitlab";

export type TWorkspaceChange = TWorkspaceChangeEvent & {
  id: string;
  actor: TPersonLite | null;
  created_at: string;
};

export type TWorkspaceChangesPage = {
  results: TWorkspaceChange[];
  next_cursor: string;
  next_page_results: boolean;
};
