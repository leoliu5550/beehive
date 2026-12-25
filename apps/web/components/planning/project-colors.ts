/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Written out, since Tailwind only finds whole class names
const PROJECT_COLORS = [
  { chip: "border-label-indigo-border bg-label-indigo-bg text-label-indigo-text", dot: "bg-label-indigo-icon" },
  { chip: "border-label-emerald-border bg-label-emerald-bg text-label-emerald-text", dot: "bg-label-emerald-icon" },
  { chip: "border-label-orange-border bg-label-orange-bg text-label-orange-text", dot: "bg-label-orange-icon" },
  { chip: "border-label-purple-border bg-label-purple-bg text-label-purple-text", dot: "bg-label-purple-icon" },
  { chip: "border-label-yellow-border bg-label-yellow-bg text-label-yellow-text", dot: "bg-label-yellow-icon" },
  { chip: "border-label-pink-border bg-label-pink-bg text-label-pink-text", dot: "bg-label-pink-icon" },
  { chip: "border-label-grey-border bg-label-grey-bg text-label-grey-text", dot: "bg-label-grey-icon" },
];

export type TProjectColor = (typeof PROJECT_COLORS)[number];

/** For projects the user may not look into: they only show that time is taken. */
export const OTHER_PROJECT_COLOR: TProjectColor = { chip: "border-subtle bg-layer-1 text-tertiary", dot: "bg-layer-3" };

/** Colors repeat after a few projects, so a project's name always has to be next to its color. */
export const getProjectColor = (index: number): TProjectColor =>
  PROJECT_COLORS[Math.max(0, index) % PROJECT_COLORS.length];
