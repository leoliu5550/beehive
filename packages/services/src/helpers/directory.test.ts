/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TDirectoryGroup, TDirectoryProjectRole } from "@plane/types";
import {
  areMappingsEqual,
  getDirectoryErrorText,
  getDirectoryPayload,
  getDirectoryRoleKey,
  getDirectoryRoleName,
  getGroupPeopleSummary,
  getGroupPersonNotes,
  getProjectAccessName,
  getRoleSnapshotName,
  getRoleSourceText,
  hasCustomRole,
  isLeadGroupMissing,
  sortGroupPeople,
} from "./directory";

const t = (key: string, values?: Record<string, string>) => {
  if (key.endsWith(".separator")) return ", ";
  return values ? `${key} ${JSON.stringify(values)}` : key;
};
const group = (id: string): TDirectoryGroup => ({ id, name: id, dn: `CN=${id}`, member_count: 1, error: null });
const mapping = (role: TDirectoryProjectRole, ...ids: string[]) => ({ role, groups: ids.map(group) });

describe("names of roles", () => {
  it("names fixed roles, custom ones of the list, and those the log remembers", () => {
    expect(getDirectoryRoleName({ kind: "admin" }, t)).toBe("role_details.admin.title");
    expect(
      getDirectoryRoleName({ kind: "custom", custom_role: "1" }, t, [{ id: "1", key: "director", name: "" }])
    ).toBe("role_details.director.title");
    expect(getDirectoryRoleName({ kind: "custom", custom_role: "1", key: null, name: "HR" }, t)).toBe("HR");
  });

  it("names all custom roles of a person, or else the base role", () => {
    const custom_roles = [
      { key: null, name: "HR" },
      { key: "director" as const, name: "" },
    ];
    expect(getRoleSnapshotName({ role: 15, custom_roles }, t)).toBe("HR, role_details.director.title");
    expect(getRoleSnapshotName({ role: 5, custom_roles: [] }, t)).toBe("role_details.guest.title");
  });
});

describe("mappings", () => {
  it("sends only the roles with groups", () => {
    expect(getDirectoryPayload([mapping("lead", "a", "b"), mapping("member")])).toEqual([
      { role: "lead", group_ids: ["a", "b"] },
    ]);
  });

  it("compares what the groups give, not the order", () => {
    const same = (first: ReturnType<typeof mapping>[], second: ReturnType<typeof mapping>[]) =>
      areMappingsEqual(first, second, (role) => role);
    expect(same([mapping("lead", "a", "b"), mapping("guest")], [mapping("lead", "b", "a")])).toBe(true);
    expect(same([mapping("lead", "a")], [mapping("member", "a")])).toBe(false);
    expect(same([mapping("lead", "a")], [mapping("lead", "a", "b")])).toBe(false);
  });

  it("tells custom roles apart by their id", () => {
    expect(getDirectoryRoleKey({ kind: "custom", custom_role: "1" })).toBe("custom:1");
    expect(getDirectoryRoleKey({ kind: "member" })).toBe("member");
  });

  it("wants a lead as soon as there is a group", () => {
    expect(isLeadGroupMissing([])).toBe(false);
    expect(isLeadGroupMissing([mapping("lead"), mapping("member", "a")])).toBe(true);
    expect(isLeadGroupMissing([mapping("lead", "b"), mapping("member", "a")])).toBe(false);
  });
});

describe("getDirectoryErrorText", () => {
  it("names the groups that are gone", () => {
    expect(getDirectoryErrorText({ code: "GROUP_NOT_FOUND", groups: ["IT", "HR"] }, t)).toContain("IT, HR");
  });

  it("leaves other errors to the caller", () => {
    expect(getDirectoryErrorText({ code: "NO_ADMIN" }, t)).toContain("NO_ADMIN");
    expect(getDirectoryErrorText({ code: "NO_LEAD_PERSON" }, t)).toContain("NO_LEAD_PERSON");
    expect(getDirectoryErrorText({ code: "LAST_LEAD" }, t)).toBeUndefined();
    expect(getDirectoryErrorText(undefined, t)).toBeUndefined();
  });
});

describe("the people behind a number", () => {
  const KEY = "workspace_settings.settings.directory";
  const person = { user_id: "1", is_disabled: false, reason: null };

  it("says why somebody of a group has no access", () => {
    expect(getGroupPersonNotes(person, t)).toEqual([]);
    expect(getGroupPersonNotes({ ...person, user_id: null }, t)).toEqual([`${KEY}.people.no_account`]);
    expect(getGroupPersonNotes({ user_id: null, is_disabled: true, reason: "NO_MAIL" }, t)).toEqual([
      `${KEY}.people.disabled`,
      `${KEY}.skipped.NO_MAIL`,
    ]);
  });

  it("counts as the group does, and tells the disabled apart", () => {
    const count = (key: string, values?: Record<string, string | number>) =>
      key.endsWith("roles.people") ? `${values?.count} people` : t(key, values as Record<string, string>);
    const ann = { ...person, name: "Ann", email: null, avatar_url: null };
    const bob = { ...ann, name: "Bob" };
    const disabled = { ...ann, is_disabled: true };
    expect(getGroupPeopleSummary({ people: [ann, bob], count: 2 }, count)).toBe("2 people");
    expect(getGroupPeopleSummary({ people: [disabled, bob], count: 2 }, count)).toBe(
      `${KEY}.people.with_disabled {"people":"1 people","disabled":1}`
    );
    expect(getGroupPeopleSummary({ people: [disabled, bob], count: 9 }, count)).toBe(
      `${KEY}.people.including_disabled {"people":"9 people"}`
    );
    expect(sortGroupPeople([disabled, bob])).toEqual([bob, disabled]);
  });

  it("finds who has a custom role", () => {
    expect(hasCustomRole({ custom_role: "a" }, "a")).toBe(true);
    expect(hasCustomRole({ custom_role: "a", is_active: false }, "a")).toBe(false);
    expect(hasCustomRole({ custom_role: "a", custom_roles: ["a", "b"], is_from_directory: true }, "b")).toBe(true);
    // the list is only kept up to date for who is from the directory
    expect(hasCustomRole({ custom_role: null, custom_roles: ["a"] }, "a")).toBe(false);
  });
});

describe("what somebody has access to", () => {
  it("names the role in a project, also of a system engineer", () => {
    expect(getProjectAccessName({ role: 20, is_system_engineer: false }, t)).toBe("project_role_details.admin.title");
    expect(getProjectAccessName({ role: 15, is_system_engineer: true }, t)).toBe(
      "project_role_details.member.title, project_role_details.system_engineer.title"
    );
  });

  it("says where the role comes from", () => {
    expect(getRoleSourceText({ is_from_directory: true, directory_groups: ["IT", "HR"] }, t)).toContain("IT, HR");
    expect(getRoleSourceText({ is_from_directory: false, directory_groups: [] }, t)).toContain("by_hand");
  });
});
