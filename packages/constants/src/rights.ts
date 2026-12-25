/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TWorkspaceRight } from "@plane/types";

type TWorkspaceRightDetails = {
  /** The right that this one makes no sense without. */
  needs: TWorkspaceRight | undefined;
  i18n_title: string;
  i18n_description: string;
};

const right = (key: string, needs?: TWorkspaceRight): TWorkspaceRightDetails => ({
  needs,
  i18n_title: `workspace_settings.settings.roles.rights.${key}.title`,
  i18n_description: `workspace_settings.settings.roles.rights.${key}.description`,
});

/** Mirrors `apps/api/plane/app/permissions/rights.py`. The roles page shows them in this order. */
export const WORKSPACE_RIGHTS: Record<TWorkspaceRight, TWorkspaceRightDetails> = {
  "projects.overview": right("projects_overview"),
  "projects.join": right("projects_join", "projects.overview"),
  "projects.create": right("projects_create"),
  "team.overview": right("team_overview"),
  "bookings.manage": right("bookings_manage", "team.overview"),
  "roles.watch": right("roles_watch"),
};

export const WORKSPACE_RIGHT_KEYS = Object.keys(WORKSPACE_RIGHTS) as TWorkspaceRight[];

export const WORKSPACE_ROLE_NAME_MAX_LENGTH = 80;
export const WORKSPACE_ROLE_DESCRIPTION_MAX_LENGTH = 500;
