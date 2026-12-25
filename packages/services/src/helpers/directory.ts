/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { PROJECT_ROLE_DETAILS, ROLE_DETAILS } from "@plane/constants";
import type {
  TDirectoryGroupPeople,
  TDirectoryGroupPerson,
  TDirectoryLogEntry,
  TDirectoryMapping,
  TDirectoryMappingPayload,
  TDirectoryProjectRole,
  TDirectoryRole,
  TDirectoryRoleName,
  TDirectoryRoleSnapshot,
  TDirectoryRoleSource,
  TMemberAccess,
  TWorkspaceRoleName,
} from "@plane/types";
import { EUserWorkspaceRoles } from "@plane/types";

type TTranslate = (key: string, values?: Record<string, string>) => string;

/** How the Active Directory is called wherever it does something. */
export const DIRECTORY_NAME = "AD";

const SEPARATOR = "workspace_settings.changes.separator";

const FIXED_ROLES = {
  admin: EUserWorkspaceRoles.ADMIN,
  member: EUserWorkspaceRoles.MEMBER,
  guest: EUserWorkspaceRoles.GUEST,
} as const;

/** The roles that groups can give in a project, the lead first. */
export const DIRECTORY_PROJECT_ROLES: TDirectoryProjectRole[] = ["lead", "engineer", "member", "guest"];

const PROJECT_ROLE_KEYS: Record<TDirectoryProjectRole, string> = {
  lead: "project_role_details.admin.title",
  engineer: "project_role_details.system_engineer.title",
  member: "project_role_details.member.title",
  guest: "project_role_details.guest.title",
};

export const getDirectoryProjectRoleName = (role: TDirectoryProjectRole, t: TTranslate): string =>
  t(PROJECT_ROLE_KEYS[role]);

/** Tells the roles of a workspace apart, which are objects. */
export const getDirectoryRoleKey = ({ kind, custom_role }: TDirectoryRole): string =>
  kind === "custom" ? `custom:${custom_role}` : kind;

/** Names a role of the workspace. The name of a custom one is in the role itself, or in the given list. */
export function getDirectoryRoleName(
  role: TDirectoryRoleName,
  t: TTranslate,
  customRoles: (TWorkspaceRoleName & { id: string })[] = []
): string {
  if (role.kind !== "custom") return t(ROLE_DETAILS[FIXED_ROLES[role.kind]].i18n_title);
  const { key, name } = customRoles.find(({ id }) => id === role.custom_role) ?? role;
  return name || (key ? t(`role_details.${key}.title`) : "");
}

/** Names all that somebody is in the workspace. */
export const getRoleSnapshotName = ({ role, custom_roles }: TDirectoryRoleSnapshot, t: TTranslate): string => {
  if (custom_roles.length > 0)
    return custom_roles.map(({ key, name }) => name || t(`role_details.${key}.title`)).join(t(SEPARATOR));
  const details = ROLE_DETAILS[role as keyof typeof ROLE_DETAILS];
  return details ? t(details.i18n_title) : "";
};

/** Names all that somebody is in a project: a system engineer is also a member or lead. */
export function getProjectAccessName(
  { role, is_system_engineer }: Pick<TMemberAccess["projects"][number], "role" | "is_system_engineer">,
  t: TTranslate
): string {
  const details = PROJECT_ROLE_DETAILS[role as keyof typeof PROJECT_ROLE_DETAILS];
  return [
    ...(details ? [t(details.i18n_title)] : []),
    ...(is_system_engineer ? [getDirectoryProjectRoleName("engineer", t)] : []),
  ].join(t(SEPARATOR));
}

/** Says which groups gave a role, or that somebody gave it by hand. */
export const getRoleSourceText = (
  { is_from_directory, directory_groups }: TDirectoryRoleSource,
  t: TTranslate
): string =>
  is_from_directory
    ? t("workspace_settings.settings.directory.managed_by", { groups: directory_groups.join(t(SEPARATOR)) })
    : t("workspace_settings.settings.directory.access.by_hand");

/** What else is worth knowing about somebody of a group: why this person has no access. */
export function getGroupPersonNotes(
  { user_id, is_disabled, reason }: Pick<TDirectoryGroupPerson, "user_id" | "is_disabled" | "reason">,
  t: TTranslate
): string[] {
  const key = "workspace_settings.settings.directory";
  const notes: string[] = [];
  if (is_disabled) notes.push(t(`${key}.people.disabled`));
  if (reason) notes.push(t(`${key}.skipped.${reason}`));
  return notes.length === 0 && !user_id ? [t(`${key}.people.no_account`)] : notes;
}

/** Those who are disabled go last, since the sync leaves them out. */
export const sortGroupPeople = (people: TDirectoryGroupPerson[]): TDirectoryGroupPerson[] => [
  ...people.filter(({ is_disabled }) => !is_disabled),
  ...people.filter(({ is_disabled }) => is_disabled),
];

/** How many people are in a group. Those who are disabled are told apart, as the number of the group leaves them out. */
export function getGroupPeopleSummary(
  { people, count }: Pick<TDirectoryGroupPeople, "people" | "count">,
  t: (key: string, values?: Record<string, string | number>) => string
): string {
  const key = "workspace_settings.settings.directory.people";
  const countPeople = (number: number) => t("workspace_settings.settings.roles.people", { count: number });
  // nobody knows how many of those who are not listed are disabled
  if (count > people.length) return t(`${key}.including_disabled`, { people: countPeople(count) });
  const disabled = people.filter(({ is_disabled }) => is_disabled).length;
  const enabled = countPeople(count - disabled);
  return disabled > 0 ? t(`${key}.with_disabled`, { people: enabled, disabled }) : enabled;
}

type TRoleHolder = {
  is_active?: boolean;
  custom_role?: string | null;
  custom_roles?: string[];
  is_from_directory?: boolean;
};

/** Whether somebody in the workspace has a custom role. Only groups can give several. */
export const hasCustomRole = (member: TRoleHolder, roleId: string): boolean =>
  member.is_active !== false &&
  (member.custom_role === roleId || (!!member.is_from_directory && !!member.custom_roles?.includes(roleId)));

/** "Role: group" for every group that was added or taken away. */
export const listDirectoryEntries = <TRole>(
  entries: TDirectoryLogEntry<TRole>[],
  getName: (role: TRole) => string,
  t: TTranslate
): string =>
  entries
    .map(({ role, group }) => t("workspace_settings.changes.role_group", { role: getName(role), group }))
    .join(t(SEPARATOR));

/** What the server is told: only the roles that have a group. */
export const getDirectoryPayload = <TRole>(mappings: TDirectoryMapping<TRole>[]): TDirectoryMappingPayload<TRole>[] =>
  mappings
    .filter(({ groups }) => groups.length > 0)
    .map(({ role, groups }) => ({ role, group_ids: groups.map(({ id }) => id) }));

/** Whether both give the same groups to the same roles, in whatever order. */
export function areMappingsEqual<TRole>(
  first: TDirectoryMapping<TRole>[],
  second: TDirectoryMapping<TRole>[],
  getKey: (role: TRole) => string
): boolean {
  const list = (mappings: TDirectoryMapping<TRole>[]) =>
    new Set(mappings.flatMap(({ role, groups }) => groups.map(({ id }) => `${getKey(role)} ${id}`)));
  const firstSet = list(first);
  const secondSet = list(second);
  return firstSet.size === secondSet.size && [...firstSet].every((entry) => secondSet.has(entry));
}

/** Whether a project would have groups but none that gives it a lead. */
export const isLeadGroupMissing = (mappings: TDirectoryMapping<TDirectoryProjectRole>[]): boolean =>
  mappings.some(({ groups }) => groups.length > 0) &&
  !mappings.some(({ role, groups }) => role === "lead" && groups.length > 0);

const ERROR_CODES = new Set([
  "DIRECTORY_OFF",
  "DIRECTORY_REFUSED",
  "DIRECTORY_UNREACHABLE",
  "FAILED",
  "FROM_DIRECTORY",
  "NO_ADMIN",
  "NO_LEAD_GROUP",
  "NO_LEAD_PERSON",
]);

/** What went wrong with the Active Directory, in words. `undefined` when it is another error. */
export function getDirectoryErrorText(error: unknown, t: TTranslate): string | undefined {
  const { code, groups } = (error ?? {}) as { code?: string; groups?: string[] };
  const key = "workspace_settings.settings.directory.errors";
  if (code === "GROUP_NOT_FOUND") return t(`${key}.GROUP_NOT_FOUND`, { groups: (groups ?? []).join(t(SEPARATOR)) });
  return code && ERROR_CODES.has(code) ? t(`${key}.${code}`) : undefined;
}
