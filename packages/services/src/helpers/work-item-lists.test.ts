/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TProjectItemsKind, TProjectOverview } from "@plane/types";
import {
  countMyWorkItems,
  getLedProjects,
  getMostOverdueProjects,
  getProjectItemsFilter,
  isPastDue,
} from "./work-item-lists";

const project = (name: string, overdue: number, leads: string[] = []): TProjectOverview => ({
  id: name,
  name,
  identifier: name.slice(0, 3).toUpperCase(),
  logo_props: {} as TProjectOverview["logo_props"],
  is_member: true,
  can_join: false,
  leads: leads.map((id) => ({ id, display_name: id, avatar_url: null })),
  total: 10,
  completed: 0,
  in_progress: 0,
  overdue,
  due_this_week: 0,
  unassigned: 0,
  week_hours: 0,
  week_open_hours: 0,
});
const group = (total: number) => ({ total, items: [] });
const names = (projects: TProjectOverview[]) => projects.map(({ name }) => name);

describe("getProjectItemsFilter", () => {
  const dates = { today: "2026-12-25", week: { start: "2026-12-21", end: "2026-12-27" } };

  it.each<[TProjectItemsKind, object]>([
    ["overdue", { is_overdue: true }],
    [
      "due_this_week",
      { and: [{ target_date__range: "2026-12-25,2026-12-27" }, { state_group__in: "backlog,unstarted,started" }] },
    ],
    ["in_progress", { state_group__in: "started" }],
    ["unassigned", { and: [{ is_unassigned: true }, { state_group__in: "backlog,unstarted,started" }] }],
  ])("finds what the number for %s counts", (kind, filter) => {
    expect(getProjectItemsFilter(kind, dates)).toEqual(filter);
  });
});

describe("getLedProjects", () => {
  const projects = [project("Alpha", 0, ["me", "you"]), project("Beta", 5, ["you"]), project("Gamma", 2, ["me"])];

  it("has only the projects of the person, the most overdue first", () => {
    expect(names(getLedProjects(projects, "me"))).toEqual(["Gamma", "Alpha"]);
  });

  it("has none while the person is not known", () => {
    expect(getLedProjects(projects, undefined)).toEqual([]);
  });
});

describe("getMostOverdueProjects", () => {
  it("stops at the limit and leaves out projects without overdue work items", () => {
    const projects = [project("Alpha", 0), project("Beta", 1), project("Gamma", 7), project("Delta", 1)];
    expect(names(getMostOverdueProjects(projects, 2))).toEqual(["Gamma", "Beta"]);
    expect(names(getMostOverdueProjects(projects, 5))).toEqual(["Gamma", "Beta", "Delta"]);
  });
});

describe("countMyWorkItems", () => {
  it("counts all, not only the listed ones", () => {
    expect(
      countMyWorkItems({ today: "2026-12-25", overdue: group(30), today_items: group(1), this_week: group(0) })
    ).toBe(31);
  });
});

describe("isPastDue", () => {
  it.each([
    ["2026-12-24", true],
    ["2026-12-25", false],
    ["2027-01-01", false],
    [null, false],
  ])("%s is past due on December 25: %s", (date, expected) => {
    expect(isPastDue(date, "2026-12-25")).toBe(expected);
  });
});
