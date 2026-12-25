/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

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
  code: "DIRECTORY_UNREACHABLE" | "DIRECTORY_REFUSED" | "GROUP_NOT_FOUND" | "FAILED";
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
