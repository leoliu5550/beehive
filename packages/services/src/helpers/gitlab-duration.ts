/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// GitLab's time tracking units in seconds, largest first
const UNITS: [unit: string, seconds: number][] = [
  ["mo", 4 * 5 * 8 * 3600],
  ["w", 5 * 8 * 3600],
  ["d", 8 * 3600],
  ["h", 3600],
  ["m", 60],
];

/**
 * Seconds in GitLab's notation, such as `1w 2d 3h 30m`. Seconds that do not fill a minute, which only
 * GitLab itself can record, are kept so that the value matches the one shown there.
 */
export function formatGitlabDuration(seconds: number): string {
  let rest = Math.abs(seconds);
  const parts: string[] = [];
  for (const [unit, size] of [...UNITS, ["s", 1] as const]) {
    const count = Math.floor(rest / size);
    if (count) parts.push(`${count}${unit}`);
    rest -= count * size;
  }
  if (parts.length === 0) return "0m";
  return `${seconds < 0 ? "-" : ""}${parts.join(" ")}`;
}

/** The seconds that a text in GitLab's notation stands for, or `null` when it is not valid. A leading minus negates all of it. */
export function parseGitlabDuration(text: string): number | null {
  const match = /^(-?)\s*((?:\d+\s*(?:mo|[wdhm])\s*)+)$/.exec(text.trim().toLowerCase());
  if (!match) return null;
  let seconds = 0;
  let count = 0;
  // The text is valid, so its tokens alternate between a count and a unit
  for (const [token] of match[2].matchAll(/\d+|[a-z]+/g)) {
    const size = UNITS.find(([unit]) => unit === token)?.[1];
    if (size) seconds += count * size;
    else count = Number(token);
  }
  if (!Number.isSafeInteger(seconds)) return null;
  return match[1] && seconds ? -seconds : seconds;
}
