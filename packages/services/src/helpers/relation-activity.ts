/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** The relations between work items that the history and the notifications tell about. */
const RELATIONS = new Set(["blocked_by", "blocking", "relates_to", "duplicate"]);

/** What stands in the text for the two work items, so that each language puts them where it needs them. */
const SLOTS = { issue: "[[issue]]", other: "[[other]]" } as const;

export type TRelationTextPart = { type: "text"; text: string } | { type: "issue" } | { type: "other" };

type TRelationActivity = { field?: string | null; old_value?: string | null };

type TTranslate = (key: string, values?: Record<string, string>) => string;

export const isRelationActivity = ({ field }: TRelationActivity): boolean => !!field && RELATIONS.has(field);

/**
 * What an activity says about a relation, seen from the work item that it belongs to: `issue` is that work item, `other`
 * the one that it got a relation to. The old value is only filled when the relation was removed.
 */
export function getRelationActivityParts(activity: TRelationActivity, t: TTranslate): TRelationTextPart[] {
  if (!isRelationActivity(activity)) return [];
  const text = t(`issue.activity.relation.${activity.field}.${activity.old_value ? "removed" : "added"}`, SLOTS);
  return text
    .split(/(\[\[(?:issue|other)\]\])/)
    .filter((part) => part !== "")
    .map((part) => {
      if (part === SLOTS.issue) return { type: "issue" };
      if (part === SLOTS.other) return { type: "other" };
      return { type: "text", text: part };
    });
}
