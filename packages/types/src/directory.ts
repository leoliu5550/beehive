/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TLogoProps } from "./common";
import type { TWorkspaceRoleName } from "./workspace-role";

/** A group of the Active Directory. The id never changes, the name may. */
export type TDirectoryGroupLite = { id: string; name: string; dn: string };

export type TDirectoryGroup = TDirectoryGroupLite & {
  member_count: number | null;
  error: "GROUP_NOT_FOUND" | null;
};

/** What members of a group become in the workspace. `custom_role` is the id, with the kind `custom`. */
export type TDirectoryRole = { kind: "admin" | "custom" | "member" | "guest"; custom_role?: string };

/** What members of a group become in a project. */
export type TDirectoryProjectRole = "lead" | "engineer" | "member" | "guest";

export type TDirectoryMapping<TRole, TGroup = TDirectoryGroup> = { role: TRole; groups: TGroup[] };

export type TDirectoryMappingPayload<TRole> = { role: TRole; group_ids: string[] };

export type TDirectoryError = {
  code: "DIRECTORY_OFF" | "DIRECTORY_UNREACHABLE" | "DIRECTORY_REFUSED" | "GROUP_NOT_FOUND" | "FAILED";
  groups?: string[];
};

/** Somebody of a group whom the sync leaves out: without a mail address, or with one of another account. */
export type TDirectorySkippedPerson = { name: string; reason: "NO_MAIL" | "ACCOUNT_TAKEN" };

export type TDirectoryStatus = {
  /** Whether people sign in with the Active Directory at all. */
  available: boolean;
  enabled: boolean;
  status: "idle" | "running" | "failed";
  last_run_at: string | null;
  last_success_at: string | null;
  error: TDirectoryError | null;
  skipped: TDirectorySkippedPerson[];
  mappings: TDirectoryMapping<TDirectoryRole>[];
  /** The newest entry of the history. */
  last_run: Omit<TDirectoryRun, "changes"> | null;
};

/** Somebody of a group, as the Active Directory says it. */
export type TDirectoryGroupPerson = {
  name: string;
  email: string | null;
  /** `null` for somebody without an account here. */
  user_id: string | null;
  avatar_url: string | null;
  is_disabled: boolean;
  /** Why the sync leaves this person out. */
  reason: TDirectorySkippedPerson["reason"] | null;
};

/** The people of a group. There can be more than are listed. */
export type TDirectoryGroupPeople = { id: string; name: string; people: TDirectoryGroupPerson[]; count: number };

/** Where a role comes from: from groups, or given by hand. */
export type TDirectoryRoleSource = { is_from_directory: boolean; directory_groups: string[] };

/** What somebody is in the workspace and in its projects. */
export type TMemberAccess = {
  user_id: string;
  workspace: TDirectoryRoleSnapshot & TDirectoryRoleSource;
  projects: (TDirectoryRoleSource & {
    id: string;
    name: string;
    identifier: string;
    logo_props: TLogoProps;
    is_archived: boolean;
    role: number;
    is_system_engineer: boolean;
  })[];
};

export type TDirectoryPerson = { name: string; email: string };

/** What somebody is in the workspace, with all custom roles. */
export type TDirectoryRoleSnapshot = { role: number; custom_roles: TWorkspaceRoleName[] };

/** What would happen if the mappings were used. */
export type TDirectoryPreview = {
  roles: { role: TDirectoryRole; people: TDirectoryPerson[] }[];
  added: TDirectoryPerson[];
  changed: (TDirectoryPerson & { from: TDirectoryRoleSnapshot; to: TDirectoryRoleSnapshot })[];
  removed: (TDirectoryPerson & { projects_led: string[] })[];
  /** Who leaves a project but stays in the workspace. */
  projects: { project: { id: string; name: string }; removed: TDirectoryPerson[] }[];
  /** Who is in none of the chosen groups but stays, because of groups of these projects or for another reason. */
  staying: (TDirectoryPerson & { role: TDirectoryRoleSnapshot; projects: { id: string; name: string }[] })[];
  skipped: TDirectorySkippedPerson[];
  has_admin: boolean;
};

/** A role as the log keeps it: a custom one with its name of that time. */
export type TDirectoryRoleName = TDirectoryRole & Partial<TWorkspaceRoleName>;

/** A role of the workspace in the history, with the names of that time of all custom ones. */
export type TDirectoryRunRole = TDirectoryRole & { custom_roles?: TWorkspaceRoleName[] };

/** Something that a sync changed. */
export type TDirectoryRunChange = {
  person: { id: string; name: string };
  /** `null` for the workspace itself. */
  project: { id: string; name: string } | null;
  groups: string[];
} & (
  | {
      kind: "joined" | "left" | "role_changed";
      from: TDirectoryRunRole | TDirectoryProjectRole | null;
      to: TDirectoryRunRole | TDirectoryProjectRole | null;
    }
  | { kind: "renamed"; from: string | null; to: string | null }
);

/** A sync that is kept in the history. */
export type TDirectoryRun = {
  id: string;
  started_at: string;
  finished_at: string | null;
  trigger: "schedule" | "manual" | "settings" | "sign_in";
  status: "done" | "failed";
  /** Also of a sync that is done, when groups were not found: the rest of it was done. */
  error: TDirectoryError | null;
  /** `changes` and `projects` are how many of them there are, the others how many people. */
  counts: {
    joined: number;
    left: number;
    role_changed: number;
    renamed: number;
    projects: number;
    changes: number;
  };
  /** Not all of them when there are many: `counts.changes` has the real number. */
  changes: TDirectoryRunChange[];
};

export type TDirectoryRunsPage = { results: TDirectoryRun[]; next_cursor: string; next_page_results: boolean };

export type TDirectoryLogEntry<TRole> = { role: TRole; group: string };

export type TDirectoryChangeData = {
  directory_changed: {
    enabled: { from: boolean; to: boolean };
    added: TDirectoryLogEntry<TDirectoryRoleName>[];
    removed: TDirectoryLogEntry<TDirectoryRoleName>[];
  };
  /** Whom one run of the sync added and removed. There can be more people than names. */
  directory_members_changed: {
    /** `null` for the workspace itself. */
    project: { id: string; name: string } | null;
    added: { id: string; name: string }[];
    removed: { id: string; name: string }[];
    added_count: number;
    removed_count: number;
  };
  directory_project_changed: {
    project: { id: string; name: string };
    added: TDirectoryLogEntry<TDirectoryProjectRole>[];
    removed: TDirectoryLogEntry<TDirectoryProjectRole>[];
  };
};
