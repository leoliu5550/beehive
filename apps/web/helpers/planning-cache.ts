/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { mutate } from "swr";

/** Every key of the planning starts with this and the workspace, so that a change can refresh all that is shown of it. */
export const PLANNING_KEY = "PLANNING";

/** Loads what is on screen of the planning again. Also for the stores, whose changes of work items change it. */
export const refreshPlanning = (workspaceSlug: string) =>
  mutate((key) => Array.isArray(key) && key[0] === PLANNING_KEY && key[1] === workspaceSlug);
