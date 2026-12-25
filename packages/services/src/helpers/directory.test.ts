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
  getRoleSnapshotName,
  isLeadGroupMissing,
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
