/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Where a text about an activity leaves room for its value, so that each language puts it where it needs it. */
export const ACTIVITY_VALUE_SLOT = "[[value]]";

export type TWorkItemActivityInput = {
  field?: string | null;
  verb?: string | null;
  old_value?: string | null;
  new_value?: string | null;
};

export type TWorkItemActivityValueType =
  | "text"
  | "user"
  | "label"
  | "cycle"
  | "module"
  | "link"
  | "priority"
  | "date"
  | "minutes"
  | "hours";

export type TWorkItemActivityText = {
  /** The text that follows the name of the person, under `issue.activity`. */
  key: string;
  value?: string;
  valueType: TWorkItemActivityValueType;
};

const INTAKE_KEYS: Record<string, string> = {
  "-1": "text.intake_declined",
  "0": "text.intake_snoozed",
  "1": "text.intake_accepted",
  "2": "text.intake_duplicate",
};

/** Properties that are given a value or emptied: the name in the key of the text, and what the value is. */
const PROPERTIES: Record<string, { name: string; valueType: TWorkItemActivityValueType; hidesOldValue?: boolean }> = {
  assignees: { name: "assignee", valueType: "user" },
  labels: { name: "label", valueType: "label" },
  parent: { name: "parent", valueType: "text" },
  start_date: { name: "start_date", valueType: "date", hidesOldValue: true },
  target_date: { name: "due_date", valueType: "date", hidesOldValue: true },
  estimated_hours: { name: "hours", valueType: "hours", hidesOldValue: true },
  estimate_point: { name: "estimate", valueType: "text", hidesOldValue: true },
  estimate_points: { name: "estimate", valueType: "text", hidesOldValue: true },
  estimate_categories: { name: "estimate", valueType: "text", hidesOldValue: true },
  estimate_time: { name: "estimate", valueType: "minutes", hidesOldValue: true },
};

const GROUPS: Record<string, "cycle" | "module"> = { cycles: "cycle", modules: "module" };

const plain = (key: string): TWorkItemActivityText => ({ key, valueType: "text" });

/**
 * Which text tells about an activity of a work item. Relations and the GitLab sync have texts of their own, see
 * `RelationActivityText` and `GitlabSyncActivityText`.
 */
export const getWorkItemActivityText = (activity: TWorkItemActivityInput): TWorkItemActivityText => {
  const { field, verb } = activity;
  const newValue = activity.new_value || undefined;
  const oldValue = activity.old_value || undefined;

  // the API writes the missing field of a new work item as "None" in notifications
  if (!field || field === "None" || field === "issue" || field === "epic") {
    if (verb === "created") return plain("text.created");
    if (verb === "converted") return plain(field === "epic" ? "text.converted_to_work_item" : "text.converted_to_epic");
    return plain(verb === "deleted" ? "text.deleted" : "text.updated");
  }

  const property = PROPERTIES[field];
  if (property) {
    const { name, valueType, hidesOldValue } = property;
    if (newValue) return { key: `text.${name}_set`, value: newValue, valueType };
    return { key: `text.${name}_removed`, value: hidesOldValue ? undefined : oldValue, valueType };
  }

  const group = GROUPS[field];
  if (group) {
    const action = verb === "created" ? "added" : verb === "updated" ? "changed" : "removed";
    return {
      key: `text.${group}_${action}`,
      value: action === "removed" ? (oldValue ?? newValue) : newValue,
      valueType: group,
    };
  }

  switch (field) {
    case "is_overtime":
      return plain(newValue?.toLowerCase() === "true" ? "text.overtime_on" : "text.overtime_off");
    case "wanted_role":
      return plain(newValue === "system_engineer" ? "text.wanted_engineer_set" : "text.wanted_role_removed");
    case "state":
      return { key: "set_state", value: newValue, valueType: "text" };
    case "name":
      return { key: "text.name", value: newValue, valueType: "text" };
    case "priority":
      return { key: "text.priority", value: newValue ?? "none", valueType: "priority" };
    case "description":
      return plain("text.description");
    case "comment":
      return plain("text.commented");
    case "attachment":
      return plain(verb === "created" ? "text.attachment_added" : "text.attachment_removed");
    case "archived_at":
      return plain(newValue === "restore" ? "text.restored" : "text.archived");
    case "intake":
    case "inbox":
      return plain(INTAKE_KEYS[verb ?? ""] ?? "text.intake_updated");
    case "link": {
      const action = verb === "created" ? "added" : verb === "updated" ? "changed" : "removed";
      return { key: `text.link_${action}`, value: newValue ?? oldValue, valueType: "link" };
    }
    default:
      return plain("text.updated");
  }
};
