/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TDirectoryRun, TDirectoryRunChange } from "@plane/types";
import { EUserWorkspaceRoles } from "@plane/types";
// local imports
import {
  getDirectoryErrorText,
  getDirectoryProjectRoleName,
  getDirectoryRoleName,
  getRoleSnapshotName,
} from "./directory";

type TTranslate = (key: string, values?: Record<string, string | number>) => string;

const KEY = "workspace_settings.settings.directory.runs";
const SEPARATOR = "workspace_settings.changes.separator";

const COUNTED = ["joined", "left", "role_changed", "renamed"] as const;

/** How many people joined, left and so on: "2 joined, 1 left", or that nothing changed. */
export function getRunSummary(counts: TDirectoryRun["counts"], t: TTranslate): string {
  const parts = COUNTED.filter((kind) => counts[kind] > 0).map((kind) =>
    t(`${KEY}.counts.${kind}`, { count: counts[kind] })
  );
  return parts.length > 0 ? parts.join(t(SEPARATOR)) : t(`${KEY}.nothing`);
}

/** How many changes of a run were not kept, so that they cannot be listed. */
export const getUnlistedCount = ({ counts, changes }: Pick<TDirectoryRun, "counts" | "changes">): number =>
  Math.max(0, counts.changes - changes.length);

/** What went wrong in a run, also when most of it was done. */
export function getRunErrorText(error: TDirectoryRun["error"], t: TTranslate): string | undefined {
  if (!error) return undefined;
  if (error.code === "DIRECTORY_OFF") return t(`${KEY}.turned_off`);
  return getDirectoryErrorText(error, t) ?? t("workspace_settings.settings.directory.errors.FAILED");
}

export type TRunChangeGroup = { project: TDirectoryRunChange["project"]; changes: TDirectoryRunChange[] };

/** The changes of the workspace first, then those of each project. */
export function groupRunChanges(changes: TDirectoryRunChange[]): TRunChangeGroup[] {
  const groups = new Map<string | null, TRunChangeGroup>([[null, { project: null, changes: [] }]]);
  changes.forEach((change) => {
    const id = change.project?.id ?? null;
    const group = groups.get(id);
    if (group) group.changes.push(change);
    else groups.set(id, { project: change.project, changes: [change] });
  });
  return [...groups.values()].filter((group) => group.changes.length > 0);
}

/** One change in a sentence. */
export function describeRunChange(change: TDirectoryRunChange, t: TTranslate): string {
  const { person, project, groups } = change;
  if (change.kind === "renamed")
    return t(`${KEY}.renamed`, { from: change.from ?? person.name, to: change.to ?? person.name });

  const getName = (role: typeof change.from): string => {
    if (!role) return t(`${KEY}.unknown_role`);
    if (typeof role === "string") return getDirectoryProjectRoleName(role, t);
    if (role.custom_roles?.length)
      return getRoleSnapshotName({ role: EUserWorkspaceRoles.MEMBER, custom_roles: role.custom_roles }, t);
    return getDirectoryRoleName(role, t) || t(`${KEY}.unknown_role`);
  };
  const sentence = t(`${KEY}.${change.kind}_${project ? "project" : "workspace"}`, {
    person: person.name,
    project: project?.name ?? "",
    from: getName(change.from),
    to: getName(change.to),
  });
  return groups.length > 0
    ? t(`${KEY}.with_groups`, { sentence, count: groups.length, groups: groups.join(t(SEPARATOR)) })
    : sentence;
}
