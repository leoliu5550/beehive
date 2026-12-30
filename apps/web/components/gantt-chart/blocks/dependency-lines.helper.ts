/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TGanttDependencyEdge = {
  id: string;
  fromId: string;
  toId: string;
  startX: number;
  startY: number;
  endX: number;
  endY: number;
  isIncomplete: boolean;
  isDateConflict: boolean;
};

const STUB_PX = 12;
const RADIUS_PX = 6;

/**
 * Build a clean rounded orthogonal SVG path from the right edge of prerequisite A (`startX, startY`)
 * to the left edge of dependent B (`endX, endY`).
 */
export const buildDependencyPath = (startX: number, startY: number, endX: number, endY: number): string => {
  const dy = endY - startY;
  const dirY = dy >= 0 ? 1 : -1;

  // Same row (defensive fallback)
  if (Math.abs(dy) < 1) {
    return `M ${startX} ${startY} L ${endX} ${endY}`;
  }

  // Forward route: enough horizontal room between A's right edge and B's left edge
  if (endX >= startX + STUB_PX * 2) {
    const midX = startX + (endX - startX) / 2;
    const r = Math.min(RADIUS_PX, Math.abs(dy) / 2, (midX - startX) / 2, (endX - midX) / 2);
    return [
      `M ${startX} ${startY}`,
      `L ${midX - r} ${startY}`,
      `Q ${midX} ${startY} ${midX} ${startY + dirY * r}`,
      `L ${midX} ${endY - dirY * r}`,
      `Q ${midX} ${endY} ${midX + r} ${endY}`,
      `L ${endX} ${endY}`,
    ].join(" ");
  }

  // Wrap-around Z-route when B starts before or too close to A's end
  const rightX = startX + STUB_PX;
  const leftX = endX - STUB_PX;
  const midY = startY + dy / 2;
  const halfDy = Math.abs(midY - startY);
  const r = Math.min(RADIUS_PX, halfDy / 2, STUB_PX / 2);

  return [
    `M ${startX} ${startY}`,
    `L ${rightX - r} ${startY}`,
    `Q ${rightX} ${startY} ${rightX} ${startY + dirY * r}`,
    `L ${rightX} ${midY - dirY * r}`,
    `Q ${rightX} ${midY} ${rightX - r} ${midY}`,
    `L ${leftX + r} ${midY}`,
    `Q ${leftX} ${midY} ${leftX} ${midY + dirY * r}`,
    `L ${leftX} ${endY - dirY * r}`,
    `Q ${leftX} ${endY} ${leftX + r} ${endY}`,
    `L ${endX} ${endY}`,
  ].join(" ");
};
