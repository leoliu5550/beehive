/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { ROLE_DETAILS, WORKSPACE_RIGHTS } from "@plane/constants";
import type {
  TDirectoryChangeData,
  TDirectoryLogEntry,
  TGitlabChangeData,
  TMemberRoleSnapshot,
  TNotification,
  TNotificationEventData,
  TWorkspaceChangeEvent,
  TWorkspaceRight,
  TWorkspaceRoleName,
} from "@plane/types";
// local imports
import {
  DIRECTORY_NAME,
  getDirectoryProjectRoleName,
  getDirectoryRoleName,
  getRoleSnapshotName,
  listDirectoryEntries,
} from "./directory";

type TTranslate = (key: string, values?: Record<string, string>) => string;

export type TChangeText = {
  /** One sentence that says who did what. */
  sentence: string;
  /** What else belongs to it, one fact each. */
  details: string[];
};

const KEY = "workspace_settings.changes";

/** The name somebody gave a role, or else the translated name of a prepared one. */
export const getRoleName = (role: TWorkspaceRoleName, t: TTranslate): string =>
  role.name || (role.key ? t(`role_details.${role.key}.title`) : "");

/** The name of what somebody is in the workspace: the custom role, or else the base role. */
export function getMemberRoleName(role: number, customRole: TWorkspaceRoleName | null | undefined, t: TTranslate) {
  if (customRole) return getRoleName(customRole, t);
  const details = ROLE_DETAILS[role as keyof typeof ROLE_DETAILS];
  return details ? t(details.i18n_title) : "";
}

const getSnapshotName = (snapshot: TMemberRoleSnapshot, t: TTranslate) => {
  if (!snapshot) return "";
  const { role, custom_role, custom_roles } = snapshot;
  return getRoleSnapshotName({ role, custom_roles: custom_roles ?? (custom_role ? [custom_role] : []) }, t);
};

const listRights = (rights: TWorkspaceRight[], t: TTranslate): string =>
  rights
    // a right that this version does not know is shown as it is
    .map((right) => (WORKSPACE_RIGHTS[right] ? t(WORKSPACE_RIGHTS[right].i18n_title) : right))
    .join(t(`${KEY}.separator`));

function describeMapping(
  { project, from, to, states }: TGitlabChangeData["gitlab_mapping_changed"],
  actor: string,
  t: TTranslate
): TChangeText {
  const values = { actor, project: project.name };

  let sentence = t(`${KEY}.mapping_changed`, values);
  if (!from) sentence = t(`${KEY}.mapping_linked`, { ...values, to: to.source_path });
  else if (from.source_path !== to.source_path)
    sentence = t(`${KEY}.mapping_moved`, { ...values, from: from.source_path, to: to.source_path });
  else if (from.is_active !== to.is_active)
    sentence = t(`${KEY}.${to.is_active ? "mapping_started" : "mapping_stopped"}`, values);

  const details: string[] = [];
  // of a new link, only what is not the usual choice is worth a line
  if (to.include_confidential !== (from?.include_confidential ?? false))
    details.push(t(`${KEY}.${to.include_confidential ? "confidential_on" : "confidential_off"}`));
  if (from && to.sync_new_items_by_default !== from.sync_new_items_by_default)
    details.push(t(`${KEY}.${to.sync_new_items_by_default ? "new_items_on" : "new_items_off"}`));
  if (from && from.source_path === to.source_path && from.default_gitlab_project_id !== to.default_gitlab_project_id)
    details.push(t(`${KEY}.default_project_changed`));
  if (states.length > 0)
    details.push(t(`${KEY}.states_changed`, { states: states.map(({ name }) => name).join(t(`${KEY}.separator`)) }));
  return { sentence, details };
}

const describeGroups = <TRole>(
  added: TDirectoryLogEntry<TRole>[],
  removed: TDirectoryLogEntry<TRole>[],
  getName: (role: TRole) => string,
  t: TTranslate
): string[] => [
  ...(added.length > 0 ? [t(`${KEY}.groups_added`, { groups: listDirectoryEntries(added, getName, t) })] : []),
  ...(removed.length > 0 ? [t(`${KEY}.groups_removed`, { groups: listDirectoryEntries(removed, getName, t) })] : []),
];

/** How many people a line of the log names, before it only counts them. */
const MAX_NAMES = 10;

function describeDirectoryMembers(
  { project, added, removed, added_count, removed_count }: TDirectoryChangeData["directory_members_changed"],
  actor: string,
  t: TTranslate
): TChangeText {
  const tell = (what: "added" | "removed", people: { name: string }[], count: number): string[] => {
    if (count === 0) return [];
    const names = people.slice(0, MAX_NAMES).map(({ name }) => name);
    const list = names.join(t(`${KEY}.separator`));
    const others = count - names.length;
    const values = {
      actor,
      people: others > 0 ? t(`${KEY}.people_more`, { people: list, count: String(others) }) : list,
    };
    return [
      project
        ? t(`${KEY}.project_people_${what}`, { ...values, project: project.name })
        : t(`${KEY}.people_${what}`, values),
    ];
  };
  const [sentence = "", ...details] = [
    ...tell("added", added, added_count),
    ...tell("removed", removed, removed_count),
  ];
  return { sentence, details };
}

/** Who did it: the sync with the Active Directory has no person. */
export const getChangeActorName = (
  data: { source?: string } | undefined,
  person: { display_name?: string } | null | undefined,
  t: TTranslate
): string => (data?.source === "directory" ? DIRECTORY_NAME : person?.display_name || t("planning.unknown_person"));

/** An entry of the log in words. `readerId` is the user who reads it, to whom "you" says more than a name. */
export function describeChange(
  change: TWorkspaceChangeEvent,
  actor: string,
  t: TTranslate,
  readerId?: string
): TChangeText {
  switch (change.kind) {
    case "role_created": {
      const { rights } = change.data;
      return {
        sentence: t(`${KEY}.role_created`, { actor, role: getRoleName(change.data, t) }),
        details: rights.length > 0 ? [t(`${KEY}.rights_added`, { rights: listRights(rights, t) })] : [],
      };
    }
    case "role_updated": {
      const { key, old_name, added, removed } = change.data;
      const role = getRoleName(change.data, t);
      const oldName = getRoleName({ key, name: old_name }, t);
      const details: string[] = [];
      if (oldName !== role) details.push(t(`${KEY}.role_renamed`, { name: oldName }));
      if (added.length > 0) details.push(t(`${KEY}.rights_added`, { rights: listRights(added, t) }));
      if (removed.length > 0) details.push(t(`${KEY}.rights_removed`, { rights: listRights(removed, t) }));
      return { sentence: t(`${KEY}.role_updated`, { actor, role }), details };
    }
    case "role_deleted":
      return { sentence: t(`${KEY}.role_deleted`, { actor, role: getRoleName(change.data, t) }), details: [] };
    case "member_role_changed": {
      const { member, from, to } = change.data;
      const whose = member.id === readerId ? "your" : "member";
      const what = !to ? "removed" : from ? "role_changed" : "role_given";
      return {
        sentence: t(`${KEY}.${whose}_${what}`, {
          actor,
          member: member.display_name,
          from: getSnapshotName(from, t),
          to: getSnapshotName(to, t),
        }),
        details: [],
      };
    }
    case "project_engineer_changed": {
      const { project, member, is_system_engineer } = change.data;
      const whose = member.id === readerId ? "your" : "member";
      return {
        sentence: t(`${KEY}.${whose}_engineer_${is_system_engineer ? "given" : "taken"}`, {
          actor,
          member: member.display_name,
          project: project.name,
        }),
        details: [],
      };
    }
    case "gitlab_connected":
    case "gitlab_disconnected":
      return { sentence: t(`${KEY}.${change.kind}`, { actor, url: change.data.url }), details: [] };
    case "gitlab_changed":
      return {
        sentence: t(`${KEY}.gitlab_changed`, { actor, url: change.data.url }),
        details: [
          ...(change.data.old_url !== change.data.url ? [t(`${KEY}.url_changed`, { url: change.data.old_url })] : []),
          ...(change.data.token_changed ? [t(`${KEY}.token_changed`)] : []),
        ],
      };
    case "gitlab_mapping_changed":
      return describeMapping(change.data, actor, t);
    case "directory_changed": {
      const { enabled, added, removed } = change.data;
      const what = enabled.from === enabled.to ? "changed" : enabled.to ? "on" : "off";
      return {
        sentence: t(`${KEY}.directory_${what}`, { actor }),
        details: describeGroups(added, removed, (role) => getDirectoryRoleName(role, t), t),
      };
    }
    case "directory_members_changed":
      return describeDirectoryMembers(change.data, actor, t);
    case "directory_project_changed": {
      const { project, added, removed } = change.data;
      return {
        sentence: t(`${KEY}.directory_project_changed`, { actor, project: project.name }),
        details: describeGroups(added, removed, (role) => getDirectoryProjectRoleName(role, t), t),
      };
    }
    default:
      // from a newer server
      return { sentence: t(`${KEY}.unknown`, { actor }), details: [] };
  }
}

const EVENT_ENTITIES = new Set(["workspace_role", "project_member"]);

/** Whether a notification is about a role or a project instead of a work item. */
export const isEventNotification = (notification: Pick<TNotification, "entity_name">): boolean =>
  EVENT_ENTITIES.has(notification.entity_name ?? "");

/** What such a notification tells, `undefined` when it does not say so: its `title` is shown then. */
export function getNotificationEvent(
  notification: Pick<TNotification, "entity_name" | "data">
): TNotificationEventData | undefined {
  if (!isEventNotification(notification)) return undefined;
  const data = notification.data as TNotificationEventData | undefined;
  return data?.kind ? data : undefined;
}

export function describeNotificationEvent(
  event: TNotificationEventData,
  actor: string,
  t: TTranslate,
  readerId?: string
): TChangeText {
  if (event.kind === "joined_project")
    return { sentence: t("notification.joined_project", { actor, project: event.project.name }), details: [] };
  if (event.kind === "project_without_lead")
    return { sentence: t("notification.project_without_lead", { project: event.project.name }), details: [] };
  if (event.kind === "last_admin_kept")
    return { sentence: t("notification.last_admin_kept", { member: event.member.display_name }), details: [] };
  // the change has its fields next to the kind here
  return describeChange({ kind: event.kind, data: event } as TWorkspaceChangeEvent, actor, t, readerId);
}
