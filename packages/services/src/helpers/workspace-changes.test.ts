/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TGitlabMappingSnapshot, TNotification, TWorkspaceChangeEvent } from "@plane/types";
import {
  describeChange,
  describeNotificationEvent,
  getMemberRoleName,
  getNotificationEvent,
  getRoleName,
  isEventNotification,
} from "./workspace-changes";

/** Shows the key and the values instead of a sentence. */
const t = (key: string, values?: Record<string, string>) => {
  const name = key.replace("workspace_settings.changes.", "");
  if (name === "separator") return ", ";
  return values ? `${name} ${JSON.stringify(values)}` : name;
};
const tell = (change: TWorkspaceChangeEvent, readerId?: string) => describeChange(change, "Mei", t, readerId);

const snapshot = (values: Partial<TGitlabMappingSnapshot> = {}): TGitlabMappingSnapshot => ({
  source_type: "project",
  source_path: "web/site",
  default_gitlab_project_id: 1,
  include_confidential: false,
  sync_new_items_by_default: true,
  is_active: true,
  ...values,
});
const mapping = (
  from: TGitlabMappingSnapshot | null,
  to: TGitlabMappingSnapshot,
  states: { name: string; from: string | null; to: string | null }[] = []
) => tell({ kind: "gitlab_mapping_changed", data: { project: { id: "p", name: "Website" }, from, to, states } });

const engineerChange = (is_system_engineer: boolean): TWorkspaceChangeEvent => ({
  kind: "project_engineer_changed",
  data: { project: { id: "p", name: "Website" }, member: { id: "jan", display_name: "Jan" }, is_system_engineer },
});

describe("names of roles", () => {
  it("translates a prepared role until somebody names it", () => {
    expect(getRoleName({ key: "director", name: "" }, t)).toBe("role_details.director.title");
    expect(getRoleName({ key: "director", name: "Board" }, t)).toBe("Board");
  });

  it("falls back to the base role", () => {
    expect(getMemberRoleName(15, null, t)).toBe("role_details.member.title");
    expect(getMemberRoleName(15, { key: null, name: "Auditor" }, t)).toBe("Auditor");
  });
});

describe("changes of roles", () => {
  it("lists what was renamed, added and removed", () => {
    const { sentence, details } = tell({
      kind: "role_updated",
      data: {
        name: "Board",
        key: "director",
        old_name: "",
        added: ["roles.watch"],
        removed: ["projects.join", "projects.create"],
      },
    });
    expect(sentence).toBe('role_updated {"actor":"Mei","role":"Board"}');
    expect(details).toHaveLength(3);
    expect(details[0]).toContain("role_details.director.title");
    expect(details[2]).toContain("projects_join.title, workspace_settings.settings.roles.rights.projects_create.title");
  });

  it("has no details when only the description changed", () => {
    const data = { name: "Board", key: null, old_name: "Board", added: [], removed: [] };
    expect(tell({ kind: "role_updated", data }).details).toEqual([]);
  });

  it("speaks to the person concerned", () => {
    const change: TWorkspaceChangeEvent = {
      kind: "member_role_changed",
      data: {
        member: { id: "jan", display_name: "Jan" },
        from: { role: 15, custom_role: null },
        to: { role: 20, custom_role: null },
      },
    };
    expect(tell(change).sentence).toMatch(/^member_role_changed /);
    expect(tell(change, "jan").sentence).toMatch(/^your_role_changed /);
    expect(tell({ ...change, data: { ...change.data, to: null } }).sentence).toMatch(/^member_removed /);
    expect(tell({ ...change, data: { ...change.data, from: null } }).sentence).toMatch(/^member_role_given /);
  });
});

describe("changes of system engineers", () => {
  it("names the person and the project", () => {
    expect(tell(engineerChange(true)).sentence).toBe(
      'member_engineer_given {"actor":"Mei","member":"Jan","project":"Website"}'
    );
    expect(tell(engineerChange(false)).sentence).toMatch(/^member_engineer_taken /);
  });

  it("speaks to the person concerned", () => {
    expect(tell(engineerChange(true), "jan").sentence).toMatch(/^your_engineer_given /);
    expect(tell(engineerChange(false), "jan").sentence).toMatch(/^your_engineer_taken /);
  });
});

describe("changes of GitLab", () => {
  const project = { id: "p", name: "Website" };

  it("tells a new address and a new token apart", () => {
    const data = { project, url: "https://b", old_url: "https://a", token_changed: true };
    expect(tell({ kind: "gitlab_changed", data }).details).toEqual([
      'url_changed {"url":"https://a"}',
      "token_changed",
    ]);
    const same = { project, url: "https://a", old_url: "https://a", token_changed: true };
    expect(tell({ kind: "gitlab_changed", data: same }).details).toEqual(["token_changed"]);
  });

  it("chooses the sentence by what happened to the mapping", () => {
    expect(mapping(null, snapshot())).toEqual({
      sentence: 'mapping_linked {"actor":"Mei","project":"Website","to":"web/site"}',
      details: [],
    });
    expect(mapping(snapshot(), snapshot({ source_path: "web/new" })).sentence).toMatch(/^mapping_moved /);
    expect(mapping(snapshot(), snapshot({ is_active: false })).sentence).toMatch(/^mapping_stopped /);
    expect(mapping(snapshot({ is_active: false }), snapshot()).sentence).toMatch(/^mapping_started /);
  });

  it("always tells when confidential issues are switched on", () => {
    expect(mapping(null, snapshot({ include_confidential: true })).details).toEqual(["confidential_on"]);
    expect(mapping(snapshot({ include_confidential: true }), snapshot()).details).toEqual(["confidential_off"]);
  });

  it("names the states with another label", () => {
    const { sentence, details } = mapping(snapshot(), snapshot(), [
      { name: "Todo", from: null, to: "todo" },
      { name: "Done", from: "done", to: null },
    ]);
    expect(sentence).toMatch(/^mapping_changed /);
    expect(details).toEqual(['states_changed {"states":"Todo, Done"}']);
  });
});

describe("notifications", () => {
  const notification = (entity_name: string, data: unknown) => ({ entity_name, data }) as TNotification;

  it("leaves those about work items alone", () => {
    const item = notification("issue", { issue: { id: "1" } });
    expect(isEventNotification(item)).toBe(false);
    expect(getNotificationEvent(item)).toBeUndefined();
  });

  it("describes who joined a project", () => {
    const event = getNotificationEvent(
      notification("project_member", { kind: "joined_project", project: { id: "p", name: "Website" } })
    );
    expect(event && describeNotificationEvent(event, "Mei", t).sentence).toBe(
      'notification.joined_project {"actor":"Mei","project":"Website"}'
    );
  });

  it("describes a change, whose fields are next to the kind", () => {
    const event = getNotificationEvent(
      notification("workspace_role", {
        kind: "member_role_changed",
        member: { id: "jan", display_name: "Jan" },
        from: { role: 15, custom_role: null },
        to: { role: 15, custom_role: { key: "director", name: "" } },
      })
    );
    const text = event && describeNotificationEvent(event, "Mei", t, "jan").sentence;
    expect(text).toContain("your_role_changed");
    expect(text).toContain("role_details.director.title");
  });

  it("does not break on a notification without data", () => {
    expect(getNotificationEvent(notification("workspace_role", null))).toBeUndefined();
  });

  it("does not break on a kind of a newer server", () => {
    const event = getNotificationEvent(notification("workspace_role", { kind: "something_new" }));
    expect(event && describeNotificationEvent(event, "Mei", t).sentence).toBe('unknown {"actor":"Mei"}');
  });
});
