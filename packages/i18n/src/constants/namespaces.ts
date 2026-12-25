/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const NAMESPACES = [
  "absence",
  "accessibility",
  "auth",
  "automation",
  "calendar",
  "common",
  "cycle",
  "editor",
  "empty-state",
  "home",
  "inbox",
  "instance",
  "integration",
  "module",
  "navigation",
  "notification",
  "onboarding",
  "page",
  "planning",
  "power-k",
  "project",
  "project-settings",
  "settings",
  "stickies",
  "work-item",
  "workspace",
  "workspace-settings",
] as const;

export type TNamespace = (typeof NAMESPACES)[number];

export const DEFAULT_NAMESPACE: TNamespace = "common";
