/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { WORKSPACE_RIGHT_KEYS, WORKSPACE_SETTINGS } from "@plane/constants";
import type { TWorkspaceRight } from "@plane/types";
import {
  canJoinProject,
  canManageDirectoryGroups,
  canOpenTeamOverview,
  canOpenWorkspaceSetting,
  getAssignableProjectRoles,
  getNoProjectHint,
  getProjectAbilities,
  getRightsThatNeed,
  hasRight,
  isLastLeadError,
  toggleRight,
} from "./permissions";

const LEAD = 20;
const MEMBER = 15;
const GUEST = 5;

const admin = { role: 20 };
const guest = { role: 5 };
const holder = (...rights: TWorkspaceRight[]) => ({ role: 15, rights });
const watcher = holder("roles.watch");
const director = holder(
  "projects.overview",
  "projects.join",
  "projects.create",
  "team.overview",
  "bookings.manage",
  "roles.watch"
);

describe("hasRight", () => {
  it("gives a platform admin every right", () => {
    expect(WORKSPACE_RIGHT_KEYS.every((right) => hasRight(admin, right))).toBe(true);
  });

  it("gives others only the rights of their role", () => {
    expect(hasRight(watcher, "roles.watch")).toBe(true);
    expect(hasRight(watcher, "projects.create")).toBe(false);
    expect(hasRight(holder(), "projects.create")).toBe(false);
  });

  it("gives nothing to guests, nor before the answer of the server is there", () => {
    expect(hasRight({ ...guest, rights: ["projects.create"] }, "projects.create")).toBe(false);
    expect(hasRight(undefined, "projects.create")).toBe(false);
    expect(hasRight({ role: 15 }, "projects.create")).toBe(false);
  });
});

describe("canOpenWorkspaceSetting", () => {
  const opens = (member: Parameters<typeof canOpenWorkspaceSetting>[0]) =>
    Object.values(WORKSPACE_SETTINGS)
      .filter((setting) => canOpenWorkspaceSetting(member, setting))
      .map(({ key }) => key);

  it("shows every page to a platform admin", () => {
    expect(opens({ ...admin, directory_available: true })).toHaveLength(Object.keys(WORKSPACE_SETTINGS).length);
  });

  it("hides the groups of the Active Directory where nobody signs in with it", () => {
    expect(opens(admin)).not.toContain("directory");
  });

  it("shows the pages of a right only to who has it", () => {
    expect(opens(director)).toContain("roles");
    expect(opens(director)).not.toContain("webhooks");
    expect(opens(holder())).not.toContain("roles");
  });

  it("shows none to who is not in the workspace", () => {
    expect(opens(undefined)).toEqual([]);
  });
});

describe("canOpenTeamOverview", () => {
  it("opens by right, or for the lead or system engineer of any project", () => {
    expect(canOpenTeamOverview(admin, [])).toBe(true);
    expect(canOpenTeamOverview(director, [])).toBe(true);
    expect(canOpenTeamOverview(holder(), [{ role: MEMBER }, { role: LEAD }])).toBe(true);
    expect(canOpenTeamOverview(holder(), [{ role: MEMBER, isSystemEngineer: true }])).toBe(true);
    expect(canOpenTeamOverview(holder(), [{ role: MEMBER }])).toBe(false);
    expect(canOpenTeamOverview(guest, [{ role: GUEST, isSystemEngineer: true }])).toBe(false);
  });
});

describe("getProjectAbilities", () => {
  const abilities = (
    member: Parameters<typeof getProjectAbilities>[0],
    role: number | undefined,
    isSystemEngineer = false
  ) =>
    Object.entries(getProjectAbilities(member, { role, isSystemEngineer }))
      .filter(([, isAllowed]) => isAllowed)
      .map(([key]) => key)
      .toSorted();

  it("gives a member and a guest of the project nothing", () => {
    expect(abilities(holder(), MEMBER)).toEqual([]);
    expect(abilities(guest, GUEST)).toEqual([]);
  });

  it("lets a lead run the project and name leads, but not name engineers, publish, delete or change GitLab", () => {
    expect(abilities(holder(), LEAD)).toEqual([
      "canArchive",
      "canManageBookings",
      "canManageLeads",
      "canRunGitlabSync",
    ]);
  });

  it("keeps what happens in a project from a platform admin who is not in it", () => {
    expect(abilities(admin, undefined)).toEqual([
      "canChangeNetwork",
      "canDelete",
      "canManageBookings",
      "canManageGitlab",
      "canRunGitlabSync",
    ]);
    expect(Object.values(getProjectAbilities(admin, { role: LEAD })).every(Boolean)).toBe(true);
  });

  it("lets who creates projects name leads and engineers and archive only in their own projects", () => {
    expect(abilities(director, MEMBER)).toEqual([
      "canArchive",
      "canManageBookings",
      "canManageEngineers",
      "canManageLeads",
    ]);
    expect(abilities(director, undefined)).toEqual(["canManageBookings"]);
  });

  it("lets a system engineer set up GitLab only in the own project, and nothing else", () => {
    expect(abilities(holder(), MEMBER, true)).toEqual(["canManageGitlab", "canRunGitlabSync"]);
    expect(abilities(guest, GUEST, true)).toEqual([]);
    expect(abilities(holder(), undefined, true)).toEqual([]);
  });

  it("keeps GitLab from a director who is not the system engineer", () => {
    expect(abilities(director, LEAD)).not.toContain("canManageGitlab");
    expect(abilities(director, MEMBER)).not.toContain("canRunGitlabSync");
  });

  it("adds up lead and system engineer", () => {
    expect(abilities(holder(), LEAD, true)).toEqual([
      "canArchive",
      "canManageBookings",
      "canManageGitlab",
      "canManageLeads",
      "canRunGitlabSync",
    ]);
  });
});

describe("canJoinProject", () => {
  it("opens private projects only with the right", () => {
    expect(canJoinProject(admin, { network: 0 })).toBe(true);
    expect(canJoinProject(director, { network: 0 })).toBe(true);
    expect(canJoinProject(holder(), { network: 0 })).toBe(false);
    expect(canJoinProject(holder(), { network: 2 })).toBe(true);
    expect(canJoinProject(guest, { network: 2 })).toBe(false);
  });

  it("lets nobody join where groups of the Active Directory say who is in it, while they are used", () => {
    const project = { network: 2, has_directory_groups: true };
    expect(canJoinProject({ ...admin, directory_enabled: true }, project)).toBe(false);
    expect(canJoinProject({ ...admin, directory_enabled: true }, { network: 2 })).toBe(true);
    expect(canJoinProject(admin, project)).toBe(true);
  });
});

describe("getNoProjectHint", () => {
  it("only speaks of creating a project to who may do it", () => {
    expect(getNoProjectHint(admin)).toBe("create_or_ask");
    expect(getNoProjectHint(holder())).toBe("ask");
    expect(getNoProjectHint(guest)).toBe("ask");
    expect(getNoProjectHint(undefined)).toBe("ask");
  });

  it("names the groups while they are used, whatever the rights are", () => {
    expect(getNoProjectHint({ ...admin, directory_enabled: true })).toBe("directory");
    expect(getNoProjectHint({ ...holder(), directory_enabled: true })).toBe("directory");
  });
});

describe("getAssignableProjectRoles", () => {
  it("offers the lead only to who may name leads", () => {
    expect(getAssignableProjectRoles(true)).toEqual([LEAD, MEMBER, GUEST]);
    expect(getAssignableProjectRoles(false)).toEqual([MEMBER, GUEST]);
  });
});

describe("toggleRight", () => {
  it("checks what a right needs along with it", () => {
    expect(toggleRight([], "projects.join", true)).toEqual(["projects.overview", "projects.join"]);
    expect(toggleRight(["roles.watch"], "bookings.manage", true)).toEqual([
      "team.overview",
      "bookings.manage",
      "roles.watch",
    ]);
  });

  it("unchecks what makes no sense any more", () => {
    expect(toggleRight(["projects.overview", "projects.join", "roles.watch"], "projects.overview", false)).toEqual([
      "roles.watch",
    ]);
    expect(toggleRight(["projects.overview", "projects.join"], "projects.join", false)).toEqual(["projects.overview"]);
  });

  it("knows which checked right needs another one", () => {
    expect(getRightsThatNeed(["projects.overview", "projects.join"], "projects.overview")).toEqual(["projects.join"]);
    expect(getRightsThatNeed(["projects.overview"], "projects.overview")).toEqual([]);
  });
});

describe("isLastLeadError", () => {
  it("recognizes the code of the server", () => {
    expect(isLastLeadError({ code: "LAST_LEAD", error: "…" })).toBe(true);
    expect(isLastLeadError({ error: "…" })).toBe(false);
    expect(isLastLeadError(undefined)).toBe(false);
  });
});

describe("canManageDirectoryGroups", () => {
  it("needs the sync, and the right to create projects", () => {
    expect(canManageDirectoryGroups({ ...admin, directory_enabled: true })).toBe(true);
    expect(canManageDirectoryGroups({ ...director, directory_enabled: true })).toBe(true);
    expect(canManageDirectoryGroups({ ...watcher, directory_enabled: true })).toBe(false);
    expect(canManageDirectoryGroups(admin)).toBe(false);
  });
});
