/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { getValueFromLocalStorage, setValueIntoLocalStorage } from "@plane/hooks";

const COLLAPSED_NODES_STORAGE_KEY = "mind_map_layout_collapsed_nodes";
const MAX_STORED_PROJECTS = 30;
const MAX_NODES_PER_PROJECT = 300;

type TCollapsedMap = Record<string, string[]>;

const readStorage = (): TCollapsedMap => {
  try {
    const raw = getValueFromLocalStorage(COLLAPSED_NODES_STORAGE_KEY, {});
    return raw && typeof raw === "object" && !Array.isArray(raw) ? (raw as TCollapsedMap) : {};
  } catch {
    return {};
  }
};

export const readCollapsedMindMapNodes = (projectId: string): Set<string> => {
  const map = readStorage();
  const list = Object.hasOwn(map, projectId) ? map[projectId] : undefined;
  return new Set(Array.isArray(list) ? list.filter((value): value is string => typeof value === "string") : []);
};

export const persistCollapsedMindMapNodes = (projectId: string, collapsedIds: ReadonlySet<string>) => {
  const map = readStorage();
  const entries = Object.entries(map).filter(
    ([key, value]) => key !== projectId && key !== "__proto__" && key !== "constructor" && Array.isArray(value)
  );
  const nextList = Array.from(collapsedIds)
    .filter((value): value is string => typeof value === "string")
    .slice(-MAX_NODES_PER_PROJECT);
  if (nextList.length > 0) {
    entries.push([projectId, nextList]);
  }
  const bounded = Object.fromEntries(entries.slice(-MAX_STORED_PROJECTS));
  setValueIntoLocalStorage(COLLAPSED_NODES_STORAGE_KEY, bounded);
};
