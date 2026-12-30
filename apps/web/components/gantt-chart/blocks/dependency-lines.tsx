/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import type { TIssue } from "@plane/types";
// helpers
import { isPrerequisiteCompleted } from "@/helpers/issue-dependency.helper";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useTimeLineChartStore } from "@/hooks/use-timeline-chart";
// constants
import { BLOCK_HEIGHT } from "../constants";
// local helpers
import type { TGanttDependencyEdge } from "./dependency-lines.helper";
import { buildDependencyPath } from "./dependency-lines.helper";

type Props = {
  blockIds: string[];
  itemsContainerWidth: number;
  showAllBlocks: boolean;
  enableDependency: boolean | ((blockId: string) => boolean);
};

export const GanttDependencyLines = observer(function GanttDependencyLines(props: Props) {
  const { blockIds, itemsContainerWidth, showAllBlocks, enableDependency } = props;
  const { getBlockById, activeBlockId } = useTimeLineChartStore();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getStateById } = useProjectState();

  if (enableDependency === false || !blockIds || blockIds.length === 0) return null;

  // Match the exact vertical row slots rendered by GanttChartBlocksList / GanttChartBlock
  const rowIndexMap = new Map<string, number>();
  let visibleRowIndex = 0;
  for (const blockId of blockIds) {
    const block = getBlockById(blockId);
    const isBlockVisibleOnChart = Boolean(block?.start_date || block?.target_date);
    if (!block || !block.data || (!showAllBlocks && !isBlockVisibleOnChart)) continue;
    rowIndexMap.set(blockId, visibleRowIndex);
    visibleRowIndex += 1;
  }

  const totalHeight = Math.max(visibleRowIndex * BLOCK_HEIGHT, BLOCK_HEIGHT);
  const edges: TGanttDependencyEdge[] = [];

  for (const toId of blockIds) {
    const isAllowedForBlock = typeof enableDependency === "function" ? enableDependency(toId) : enableDependency;
    if (!isAllowedForBlock) continue;

    const toRow = rowIndexMap.get(toId);
    if (toRow === undefined) continue;

    const toBlock = getBlockById(toId);
    const toPosition = toBlock?.position;
    if (!toBlock || !toPosition || !(toBlock.start_date || toBlock.target_date)) continue;

    const toIssue = (getIssueById(toId) ?? toBlock.data) as TIssue | undefined;
    const blockers = toIssue?.blocked_by_issues;
    if (!blockers || blockers.length === 0) continue;

    for (const blocker of blockers) {
      const fromId = blocker.id;
      if (fromId === toId) continue;

      const fromRow = rowIndexMap.get(fromId);
      if (fromRow === undefined) continue;

      const fromBlock = getBlockById(fromId);
      const fromPosition = fromBlock?.position;
      if (!fromBlock || !fromPosition || !(fromBlock.start_date || fromBlock.target_date)) continue;

      const liveFromIssue = getIssueById(fromId);
      const liveStateId = liveFromIssue?.state_id ?? blocker.state_id;
      const liveState = liveStateId ? getStateById(liveStateId) : undefined;
      const stateGroup = liveState?.group ?? liveFromIssue?.state__group ?? blocker.state_group ?? null;

      const startX = fromPosition.marginLeft + fromPosition.width;
      const startY = fromRow * BLOCK_HEIGHT + BLOCK_HEIGHT / 2;
      const endX = toPosition.marginLeft;
      const endY = toRow * BLOCK_HEIGHT + BLOCK_HEIGHT / 2;

      edges.push({
        id: `${fromId}->${toId}`,
        fromId,
        toId,
        startX,
        startY,
        endX,
        endY,
        isIncomplete: !isPrerequisiteCompleted(stateGroup),
        isDateConflict: startX > endX,
      });
    }
  }

  if (edges.length === 0) return null;

  return (
    <svg
      data-testid="gantt-dependency-lines"
      className="pointer-events-none absolute top-0 left-0 z-[6] overflow-visible"
      width={itemsContainerWidth}
      height={totalHeight}
      aria-hidden="true"
    >
      <defs>
        <marker
          id="gantt-dep-arrow-blocked"
          viewBox="0 0 10 10"
          refX="8"
          refY="5"
          markerWidth="6"
          markerHeight="6"
          orient="auto-start-reverse"
        >
          <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#e5484d" />
        </marker>
        <marker
          id="gantt-dep-arrow-resolved"
          viewBox="0 0 10 10"
          refX="8"
          refY="5"
          markerWidth="6"
          markerHeight="6"
          orient="auto-start-reverse"
        >
          <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#94a3b8" />
        </marker>
      </defs>
      {edges.map((edge) => {
        const isAlert = edge.isIncomplete || edge.isDateConflict;
        const isHighlighted = activeBlockId === edge.fromId || activeBlockId === edge.toId;
        const stroke = isAlert ? "#e5484d" : "#94a3b8";
        const markerEnd = isAlert ? "url(#gantt-dep-arrow-blocked)" : "url(#gantt-dep-arrow-resolved)";
        const d = buildDependencyPath(edge.startX, edge.startY, edge.endX, edge.endY);

        return (
          <g key={edge.id}>
            <circle
              cx={edge.startX}
              cy={edge.startY}
              r={isHighlighted ? 3.5 : 2.5}
              fill={stroke}
              opacity={isHighlighted ? 1 : 0.85}
            />
            <path
              d={d}
              fill="none"
              stroke={stroke}
              strokeWidth={isHighlighted ? 2.25 : 1.5}
              strokeDasharray={!isAlert ? "4 3" : undefined}
              strokeLinecap="round"
              strokeLinejoin="round"
              opacity={isHighlighted ? 1 : isAlert ? 0.85 : 0.65}
              markerEnd={markerEnd}
            />
          </g>
        );
      })}
    </svg>
  );
});
