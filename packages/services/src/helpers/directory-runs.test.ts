/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TDirectoryRun, TDirectoryRunChange } from "@plane/types";
import { describeRunChange, getRunErrorText, getRunSummary, getUnlistedCount, groupRunChanges } from "./directory-runs";

const KEY = "workspace_settings.settings.directory.runs";

const t = (key: string, values?: Record<string, string | number>) => {
  if (key.endsWith(".separator")) return ", ";
  const name = key.replace(`${KEY}.`, "");
  return values ? `${name} ${JSON.stringify(values)}` : name;
};

const counts = (values: Partial<TDirectoryRun["counts"]> = {}): TDirectoryRun["counts"] => ({
  joined: 0,
  left: 0,
  role_changed: 0,
  renamed: 0,
  projects: 0,
  changes: 0,
  ...values,
});
const wms = { id: "p1", name: "WMS" };
const joined: TDirectoryRunChange = {
  kind: "joined",
  person: { id: "u1", name: "Chen" },
  project: wms,
  from: null,
  to: "member",
  groups: ["G-WMS"],
};

describe("getRunSummary", () => {
  it("names only what happened", () => {
    expect(getRunSummary(counts({ joined: 2, role_changed: 1, projects: 3 }), t)).toBe(
      'counts.joined {"count":2}, counts.role_changed {"count":1}'
    );
  });

  it("says that nothing changed", () => {
    expect(getRunSummary(counts(), t)).toBe("nothing");
  });
});

describe("getUnlistedCount", () => {
  it("counts the changes that were not kept, not the people", () => {
    expect(
      getUnlistedCount({ counts: counts({ joined: 90, left: 1, projects: 4, changes: 251 }), changes: [joined] })
    ).toBe(250);
    expect(getUnlistedCount({ counts: counts({ joined: 1, projects: 1, changes: 1 }), changes: [joined] })).toBe(0);
  });
});

describe("getRunErrorText", () => {
  it("says what stopped a sync, or which groups were missing", () => {
    expect(getRunErrorText(null, t)).toBeUndefined();
    expect(getRunErrorText({ code: "DIRECTORY_OFF" }, t)).toBe("turned_off");
    expect(getRunErrorText({ code: "GROUP_NOT_FOUND", groups: ["IT"] }, t)).toContain("IT");
  });
});

describe("groupRunChanges", () => {
  it("puts the workspace first, and the changes of a project together", () => {
    const inWorkspace: TDirectoryRunChange = { ...joined, project: null, to: { kind: "member" } };
    const inOther: TDirectoryRunChange = { ...joined, project: { id: "p2", name: "ERP" } };
    expect(groupRunChanges([joined, inOther, inWorkspace, joined])).toEqual([
      { project: null, changes: [inWorkspace] },
      { project: wms, changes: [joined, joined] },
      { project: inOther.project, changes: [inOther] },
    ]);
  });

  it("leaves out the workspace when nothing changed there", () => {
    expect(groupRunChanges([joined]).map(({ project }) => project)).toEqual([wms]);
  });
});

describe("describeRunChange", () => {
  it("says who joined what, as what, and because of which groups", () => {
    const text = describeRunChange(joined, t);
    expect(text).toMatch(/^with_groups /);
    expect(text).toContain("joined_project");
    expect(text).toContain("project_role_details.member.title");
    expect(text).toContain('"count":1,"groups":"G-WMS"');
  });

  it("does without groups", () => {
    expect(describeRunChange({ ...joined, kind: "left", project: null, groups: [] }, t)).toMatch(/^left_workspace /);
  });

  it("names both roles, custom ones as they were called then", () => {
    const change: TDirectoryRunChange = {
      ...joined,
      kind: "role_changed",
      project: null,
      from: {
        kind: "custom",
        custom_role: "r1",
        custom_roles: [
          { key: null, name: "HR" },
          { key: "director", name: "" },
        ],
      },
      to: { kind: "admin" },
      groups: [],
    };
    const text = describeRunChange(change, t);
    expect(text).toMatch(/^role_changed_workspace /);
    expect(text).toContain('"from":"HR, role_details.director.title","to":"role_details.admin.title"');
    expect(describeRunChange({ ...change, from: null }, t)).toContain('"from":"unknown_role"');
  });

  it("tells the old and the new name", () => {
    expect(
      describeRunChange({ ...joined, kind: "renamed", project: null, from: "Chen", to: "Chen Wei", groups: [] }, t)
    ).toBe('renamed {"from":"Chen","to":"Chen Wei"}');
  });
});
