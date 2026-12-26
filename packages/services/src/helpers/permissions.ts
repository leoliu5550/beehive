/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { WORKSPACE_RIGHT_KEYS, WORKSPACE_RIGHTS } from "@plane/constants";
import type { TWorkspaceRight, TWorkspaceSettingsItem } from "@plane/types";
import { EUserProjectRoles, EUserWorkspaceRoles } from "@plane/types";

/** The key of "public" in `NETWORK_CHOICES`. */
const PUBLIC_PROJECT_NETWORK = 2;

/** What the server says about the user in a workspace. */
export type TWorkspaceMembership =
  | {
      role: number;
      rights?: TWorkspaceRight[];
      directory_available?: boolean;
      directory_enabled?: boolean;
    }
  | undefined;

export const isPlatformAdmin = (member: TWorkspaceMembership): boolean => member?.role === EUserWorkspaceRoles.ADMIN;

/** Whether the user has a right in the workspace. A platform admin has all, a guest none. */
export function hasRight(member: TWorkspaceMembership, right: TWorkspaceRight): boolean {
  if (isPlatformAdmin(member)) return true;
  return member?.role === EUserWorkspaceRoles.MEMBER && !!member.rights?.includes(right);
}

/** Whether a page of the workspace settings opens: by the role, or by a right. */
export function canOpenWorkspaceSetting(
  member: TWorkspaceMembership,
  setting: Pick<TWorkspaceSettingsItem, "access" | "right" | "needsDirectory">
): boolean {
  if (!member || (setting.needsDirectory && !member.directory_available)) return false;
  return setting.access.includes(member.role) || (!!setting.right && hasRight(member, setting.right));
}

/** What the user is in a project. `role` is `undefined` when the user is not in it. */
export type TOwnProjectMembership = { role: number | undefined; isSystemEngineer?: boolean };

const isEngineer = ({ role, isSystemEngineer }: TOwnProjectMembership): boolean =>
  !!isSystemEngineer && !!role && role >= EUserProjectRoles.MEMBER;

/** The team overview shows everybody, or the people of the projects one leads or is system engineer in. */
export function canOpenTeamOverview(member: TWorkspaceMembership, projects: TOwnProjectMembership[]): boolean {
  return (
    hasRight(member, "team.overview") ||
    (!!member && projects.some((project) => project.role === EUserProjectRoles.ADMIN || isEngineer(project)))
  );
}

/** What the user may do in, or with, one project. A company role and the role in the project add up. */
export type TProjectAbilities = {
  canChangeNetwork: boolean;
  canPublish: boolean;
  canArchive: boolean;
  canDelete: boolean;
  /** Add and remove people and change their roles, also of those who lead the project. */
  canManageLeads: boolean;
  /** Make somebody system engineer, or take that away. */
  canManageEngineers: boolean;
  canManageBookings: boolean;
  /** The connection and what the project syncs with. */
  canManageGitlab: boolean;
  canRunGitlabSync: boolean;
  /** Edit and delete what others commented. */
  canModerateComments: boolean;
};

export function getProjectAbilities(member: TWorkspaceMembership, project: TOwnProjectMembership): TProjectAbilities {
  const isAdmin = isPlatformAdmin(member);
  const isInProject = !!project.role;
  const isLead = project.role === EUserProjectRoles.ADMIN;
  const canManageEngineers = isInProject && hasRight(member, "projects.create");
  const canManageLeads = isLead || canManageEngineers;
  const canManageGitlab = isAdmin || isEngineer(project);

  return {
    canChangeNetwork: isAdmin,
    canPublish: isAdmin && isInProject,
    canArchive: canManageLeads,
    canDelete: isAdmin,
    canManageLeads,
    canManageEngineers,
    canManageBookings: isLead || hasRight(member, "bookings.manage"),
    canManageGitlab,
    canRunGitlabSync: isLead || canManageGitlab,
    canModerateComments: isAdmin && isInProject,
  };
}

export type TJoinableProject = { network?: number; has_directory_groups?: boolean } | undefined;

/** Whether groups of the Active Directory say who is in the project, so that nobody joins or leaves by oneself. */
export const isDirectoryProject = (member: TWorkspaceMembership, project: TJoinableProject): boolean =>
  !!member?.directory_enabled && !!project?.has_directory_groups;

/** Whether somebody who is not in a project may join it by oneself: any project with the right, or else a public one. */
export const canJoinProject = (member: TWorkspaceMembership, project: TJoinableProject): boolean =>
  !isDirectoryProject(member, project) &&
  (hasRight(member, "projects.join") ||
    (member?.role === EUserWorkspaceRoles.MEMBER && project?.network === PUBLIC_PROJECT_NETWORK));

/** What somebody who is in no project can do about it: ask the IT department, create a project, or ask a lead. */
export function getNoProjectHint(member: TWorkspaceMembership): "directory" | "create_or_ask" | "ask" {
  if (member?.directory_enabled) return "directory";
  return hasRight(member, "projects.create") ? "create_or_ask" : "ask";
}

/** Whether the user may choose the groups of any project, also without being in it. Without the sync they do nothing. */
export const canManageDirectoryGroups = (member: TWorkspaceMembership): boolean =>
  !!member?.directory_enabled && hasRight(member, "projects.create");

/** The roles in a project that the user may give, the lead first. */
export const getAssignableProjectRoles = (canManageLeads: boolean): EUserProjectRoles[] => [
  ...(canManageLeads ? [EUserProjectRoles.ADMIN] : []),
  EUserProjectRoles.MEMBER,
  EUserProjectRoles.GUEST,
];

/** Without a right, also those that make no sense without it. */
const withoutRight = (rights: TWorkspaceRight[], removed: TWorkspaceRight): TWorkspaceRight[] =>
  rights.filter((right) => right !== removed && WORKSPACE_RIGHTS[right].needs !== removed);

/** Checks or unchecks a right, together with the ones it needs or that need it. In the order of the page. */
export function toggleRight(rights: TWorkspaceRight[], right: TWorkspaceRight, isChecked: boolean): TWorkspaceRight[] {
  if (!isChecked) return withoutRight(rights, right);
  const { needs } = WORKSPACE_RIGHTS[right];
  const checked = new Set([...rights, right, ...(needs ? [needs] : [])]);
  return WORKSPACE_RIGHT_KEYS.filter((key) => checked.has(key));
}

/** The checked rights that need this one, so that the page can say why it is checked along. */
export const getRightsThatNeed = (rights: TWorkspaceRight[], right: TWorkspaceRight): TWorkspaceRight[] =>
  rights.filter((key) => WORKSPACE_RIGHTS[key].needs === right);

/** What the server sends when a project would be left without a lead. */
export const isLastLeadError = (error: unknown): boolean =>
  (error as { code?: unknown } | undefined | null)?.code === "LAST_LEAD";
