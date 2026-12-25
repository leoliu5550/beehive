/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TProjectOverview } from "@plane/types";
import {
  DEFAULT_PROJECT_OVERVIEW_SORT,
  filterProjectOverviews,
  getNextProjectOverviewSort,
  getProgressPercent,
  sortProjectOverviews,
  sumProjectOverviews,
} from "./projects-overview";

const project = (name: string, values: Partial<TProjectOverview> = {}): TProjectOverview => ({
  id: name,
  name,
  identifier: name.slice(0, 3).toUpperCase(),
  logo_props: {} as TProjectOverview["logo_props"],
  is_member: true,
  can_join: false,
  leads: [],
  total: 0,
  completed: 0,
  in_progress: 0,
  overdue: 0,
  due_this_week: 0,
  unassigned: 0,
  week_hours: 0,
  week_open_hours: 0,
  ...values,
});

const lead = (name: string) => ({ id: name, display_name: name, avatar_url: null });
const names = (projects: TProjectOverview[]) => projects.map(({ name }) => name);

describe("getProgressPercent", () => {
  it("has no value without work items", () => {
    expect(getProgressPercent({ completed: 0, total: 0 })).toBeNull();
  });

  it.each([
    [0, 30, 0],
    [12, 30, 40],
    [1, 1000, 1],
    [999, 1000, 99],
    [30, 30, 100],
  ])("shows %i of %i as %i percent", (completed, total, percent) => {
    expect(getProgressPercent({ completed, total })).toBe(percent);
  });
});

describe("sortProjectOverviews", () => {
  it("puts the most overdue first by default, then goes by name", () => {
    const projects = [
      project("Delta"),
      project("Beta", { overdue: 2 }),
      project("Alpha"),
      project("Gamma", { overdue: 5 }),
    ];
    expect(names(sortProjectOverviews(projects, DEFAULT_PROJECT_OVERVIEW_SORT))).toEqual([
      "Gamma",
      "Beta",
      "Alpha",
      "Delta",
    ]);
    expect(names(projects)).toEqual(["Delta", "Beta", "Alpha", "Gamma"]);
  });

  it("keeps names in order where the numbers are equal, also when descending", () => {
    const projects = [project("B", { in_progress: 1 }), project("A", { in_progress: 1 })];
    expect(names(sortProjectOverviews(projects, { column: "in_progress", direction: "desc" }))).toEqual(["A", "B"]);
  });

  it("sorts names in both directions", () => {
    const projects = [project("B"), project("C"), project("A")];
    expect(names(sortProjectOverviews(projects, { column: "name", direction: "asc" }))).toEqual(["A", "B", "C"]);
    expect(names(sortProjectOverviews(projects, { column: "name", direction: "desc" }))).toEqual(["C", "B", "A"]);
  });

  it("uses the given order of names", () => {
    const { compare } = new Intl.Collator("en", { numeric: true });
    const projects = [project("Case 10"), project("Case 2")];
    expect(names(sortProjectOverviews(projects, { column: "name", direction: "asc" }, compare))).toEqual([
      "Case 2",
      "Case 10",
    ]);
  });

  it("compares progress by share and puts projects without work items last", () => {
    const projects = [
      project("Empty"),
      project("Half", { completed: 5, total: 10 }),
      project("Tenth", { completed: 10, total: 100 }),
    ];
    expect(names(sortProjectOverviews(projects, { column: "progress", direction: "asc" }))).toEqual([
      "Tenth",
      "Half",
      "Empty",
    ]);
    expect(names(sortProjectOverviews(projects, { column: "progress", direction: "desc" }))).toEqual([
      "Half",
      "Tenth",
      "Empty",
    ]);
  });

  it("groups projects by their first lead and puts those without one last", () => {
    const projects = [
      project("A"),
      project("B", { leads: [lead("Wu")] }),
      project("C", { leads: [lead("Chen"), lead("Zhou")] }),
      project("D", { leads: [lead("Chen")] }),
    ];
    expect(names(sortProjectOverviews(projects, { column: "leads", direction: "asc" }))).toEqual(["C", "D", "B", "A"]);
    expect(names(sortProjectOverviews(projects, { column: "leads", direction: "desc" }))).toEqual(["B", "C", "D", "A"]);
  });
});

describe("getNextProjectOverviewSort", () => {
  it("turns the direction around in the same column", () => {
    expect(getNextProjectOverviewSort({ column: "overdue", direction: "desc" }, "overdue").direction).toBe("asc");
    expect(getNextProjectOverviewSort({ column: "overdue", direction: "asc" }, "overdue").direction).toBe("desc");
  });

  it("starts a new column with what matters most", () => {
    expect(getNextProjectOverviewSort(DEFAULT_PROJECT_OVERVIEW_SORT, "name").direction).toBe("asc");
    expect(getNextProjectOverviewSort(DEFAULT_PROJECT_OVERVIEW_SORT, "leads").direction).toBe("asc");
    expect(getNextProjectOverviewSort(DEFAULT_PROJECT_OVERVIEW_SORT, "progress").direction).toBe("asc");
    expect(getNextProjectOverviewSort(DEFAULT_PROJECT_OVERVIEW_SORT, "week_hours").direction).toBe("desc");
  });
});

describe("filterProjectOverviews", () => {
  const projects = [project("Harbour"), project("Bridge")];

  it("finds parts of the name and the identifier in any case", () => {
    expect(names(filterProjectOverviews(projects, " BOUR "))).toEqual(["Harbour"]);
    expect(names(filterProjectOverviews(projects, "bri"))).toEqual(["Bridge"]);
    expect(filterProjectOverviews(projects, "tunnel")).toEqual([]);
  });

  it("keeps all without a text", () => {
    expect(filterProjectOverviews(projects, "  ")).toEqual(projects);
  });
});

describe("sumProjectOverviews", () => {
  it("adds up all projects and keeps open positions apart", () => {
    expect(
      sumProjectOverviews([
        project("A", { overdue: 2, due_this_week: 1, week_hours: 7.5, week_open_hours: 8 }),
        project("B", { overdue: 1, due_this_week: 4, week_hours: 0.25 }),
      ])
    ).toEqual({ overdue: 3, due_this_week: 5, week_hours: 7.75, week_open_hours: 8 });
  });

  it("is zero without projects", () => {
    expect(sumProjectOverviews([])).toEqual({ overdue: 0, due_this_week: 0, week_hours: 0, week_open_hours: 0 });
  });
});
