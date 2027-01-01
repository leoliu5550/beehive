/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { MarkerType } from "@xyflow/react";
import type { Edge } from "@xyflow/react";
import type { IState, TIssue } from "@plane/types";
import type { TMindMapIssueInput, TMindMapLayoutNode, TMindMapLayoutResult } from "@plane/utils";
import { canReparentWorkItemNode, canSetWorkItemDependency } from "@plane/utils";
import type { TEdgeRelationAction, TEdgeRouteStyle } from "./relation-edge";

const SAME_COLUMN_TOLERANCE = 40;
const PRIMARY_ARROW_SIZE = 15;
const SECONDARY_ARROW_SIZE = 14;

export type TBuildMindMapFlowEdgesParams = {
  layout: TMindMapLayoutResult;
  issuesMap: Record<string, TIssue>;
  issueInputMap: Map<string, TMindMapIssueInput>;
  getStateById: (stateId: string | null | undefined) => IState | undefined;
  canEdit: boolean;
  selectedNodeId: string | null;
  showAllDependencies: boolean;
  openEdgeMenuId: string | null;
  onToggleEdgeMenu: (edgeId: string) => void;
  onSelectEdgeAction: (params: {
    sourceIssueId: string;
    targetIssueId: string;
    action: TEdgeRelationAction;
  }) => Promise<void>;
};

export type TBuildMindMapFlowEdgesResult = {
  flowEdges: Edge[];
  crossDependencyCount: number;
};

/**
 * Builds React Flow edges for the Mind Map:
 * - Hierarchy edges (solid gray) and primary same-scope chained dependencies (horizontal dashed arrows)
 * - Secondary / cross-branch dependency edges (shown on node selection or when "show all" is enabled)
 *   using pre-bucketed column obstacle checks for non-crossing routing.
 */
export function buildMindMapFlowEdges(params: TBuildMindMapFlowEdgesParams): TBuildMindMapFlowEdgesResult {
  const {
    layout,
    issuesMap,
    issueInputMap,
    getStateById,
    canEdit,
    selectedNodeId,
    showAllDependencies,
    openEdgeMenuId,
    onToggleEdgeMenu,
    onSelectEdgeAction,
  } = params;

  const mergedPairKeys = new Set<string>();

  const hierarchyEdges: Edge[] = layout.edges.map((edge) => {
    const isDraftEdge = edge.targetKind === "draft";
    const sourceTreeNode = layout.treeNodeMap.get(edge.source);
    const targetTreeNode = layout.treeNodeMap.get(edge.target);
    const isModuleEdge = edge.targetKind === "module" || (isDraftEdge && targetTreeNode?.draftKind === "module");

    if (sourceTreeNode?.kind === "work_item" && targetTreeNode?.kind === "work_item") {
      const pairKey = `${edge.source}->${edge.target}`;
      mergedPairKeys.add(pairKey);

      const isChainedDependency = edge.relation === "dependency";
      const isParentChild = !isChainedDependency;
      const sourceIssue = issuesMap[sourceTreeNode.entityId];
      const targetIssue = issuesMap[targetTreeNode.entityId];
      const isDependency =
        isChainedDependency ||
        Boolean(targetIssue?.blocked_by_issues?.some((blocker) => blocker.id === sourceTreeNode.entityId));
      const sourceState = sourceIssue ? getStateById(sourceIssue.state_id) : undefined;
      const isDependencyCompleted = sourceState?.group === "completed";

      return {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        type: "relation",
        animated: isDependency && !isDependencyCompleted,
        className: isDependency
          ? isDependencyCompleted
            ? "text-success-primary/75"
            : "text-danger-primary/85"
          : "text-tertiary/65",
        markerEnd: isDependency
          ? {
              type: MarkerType.ArrowClosed,
              width: PRIMARY_ARROW_SIZE,
              height: PRIMARY_ARROW_SIZE,
              color: "currentColor",
            }
          : undefined,
        style: {
          stroke: "currentColor",
          strokeWidth: isDependency ? 1.75 : 1.5,
          strokeDasharray: isDependency ? "6 4" : undefined,
        },
        data: {
          sourceIssueId: sourceTreeNode.entityId,
          targetIssueId: targetTreeNode.entityId,
          sourceName: sourceTreeNode.label,
          targetName: targetTreeNode.label,
          isParentChild,
          isDependency,
          isDependencyCompleted,
          canSetDependency: !isDependency && canSetWorkItemDependency(targetTreeNode, sourceTreeNode, issueInputMap),
          canReparent: isChainedDependency
            ? canReparentWorkItemNode(targetTreeNode, sourceTreeNode, issueInputMap)
            : false,
          canEdit,
          isMenuOpen: openEdgeMenuId === edge.id,
          routeStyle: "bezier" as TEdgeRouteStyle,
          onToggleMenu: onToggleEdgeMenu,
          onSelectAction: onSelectEdgeAction,
        },
      };
    }

    return {
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: "default",
      animated: isDraftEdge,
      className: isModuleEdge
        ? "text-label-purple-icon/75"
        : isDraftEdge
          ? "text-accent-primary/70"
          : "text-tertiary/60",
      style: {
        stroke: "currentColor",
        strokeWidth: isModuleEdge ? 2 : 1.5,
        strokeDasharray: isDraftEdge ? "5 4" : undefined,
      },
    };
  });

  // Pre-index visible work items by entityId and pre-bucket layout nodes by X column for O(1) obstacle checks
  const visibleIssueNodeIds = new Map<string, string[]>();
  const nodesByColumn = new Map<number, TMindMapLayoutNode[]>();
  for (const node of layout.nodes) {
    const colBucket = Math.round(node.x / SAME_COLUMN_TOLERANCE);
    const colList = nodesByColumn.get(colBucket) ?? [];
    colList.push(node);
    nodesByColumn.set(colBucket, colList);

    if (node.treeNode.kind !== "work_item") continue;
    const list = visibleIssueNodeIds.get(node.treeNode.entityId) ?? [];
    list.push(node.id);
    visibleIssueNodeIds.set(node.treeNode.entityId, list);
  }

  const hasNodeBetweenInColumn = (sourceNode: TMindMapLayoutNode, targetNode: TMindMapLayoutNode): boolean => {
    const minY = Math.min(sourceNode.y, targetNode.y);
    const maxY = Math.max(sourceNode.y, targetNode.y);
    const centerBucket = Math.round(sourceNode.x / SAME_COLUMN_TOLERANCE);
    for (let b = centerBucket - 1; b <= centerBucket + 1; b += 1) {
      const bucketNodes = nodesByColumn.get(b);
      if (!bucketNodes) continue;
      for (const other of bucketNodes) {
        if (
          other.id !== sourceNode.id &&
          other.id !== targetNode.id &&
          Math.abs(other.x - sourceNode.x) < SAME_COLUMN_TOLERANCE &&
          other.y > minY &&
          other.y < maxY
        ) {
          return true;
        }
      }
    }
    return false;
  };

  const dependencyEdges: Edge[] = [];
  let totalCrossDependencies = 0;

  for (const node of layout.nodes) {
    if (node.treeNode.kind !== "work_item") continue;
    const dependentIssue = issuesMap[node.treeNode.entityId];
    if (!dependentIssue?.blocked_by_issues?.length) continue;

    for (const blocker of dependentIssue.blocked_by_issues) {
      const blockerNodeIds = visibleIssueNodeIds.get(blocker.id);
      if (!blockerNodeIds || blockerNodeIds.length === 0) continue;
      const sameScopeBlockerId = blockerNodeIds.find((id) => {
        const n = layout.treeNodeMap.get(id);
        return n?.moduleId === node.treeNode.moduleId;
      });
      const sourceId = sameScopeBlockerId ?? blockerNodeIds[0]!;
      const pairKey = `${sourceId}->${node.id}`;
      if (mergedPairKeys.has(pairKey)) continue;
      mergedPairKeys.add(pairKey);

      const sourceLayoutNode = layout.nodeMap.get(sourceId);
      const sourceTreeNode = sourceLayoutNode?.treeNode;
      if (!sourceLayoutNode || !sourceTreeNode) continue;

      totalCrossDependencies += 1;

      const edgeId = `dep:${pairKey}`;
      const isFocused = selectedNodeId === sourceId || selectedNodeId === node.id || openEdgeMenuId === edgeId;
      if (!showAllDependencies && !isFocused) continue;

      const blockerIssue = issuesMap[blocker.id];
      const blockerState = blockerIssue ? getStateById(blockerIssue.state_id) : undefined;
      const isCompleted = (blockerState?.group ?? blocker.state_group) === "completed";

      // Choose non-crossing handles based on relative node geometry
      let sourceHandle: string | undefined;
      let targetHandle: string | undefined;
      let routeStyle: TEdgeRouteStyle = "bezier";

      const isSameColumn = Math.abs(sourceLayoutNode.x - node.x) < SAME_COLUMN_TOLERANCE;
      if (isSameColumn) {
        if (!hasNodeBetweenInColumn(sourceLayoutNode, node)) {
          if (sourceLayoutNode.y < node.y) {
            sourceHandle = "dep-bottom-source";
            targetHandle = "dep-top-target";
          } else {
            sourceHandle = "dep-top-source";
            targetHandle = "dep-bottom-target";
          }
        } else {
          sourceHandle = "dep-right-source";
          targetHandle = "dep-right-target";
          routeStyle = "right-arc";
        }
      } else if (sourceLayoutNode.x > node.x) {
        sourceHandle = "dep-bottom-source";
        targetHandle = "dep-bottom-target";
        routeStyle = "bottom-arc";
      }

      dependencyEdges.push({
        id: edgeId,
        source: sourceId,
        target: node.id,
        sourceHandle,
        targetHandle,
        type: "relation",
        zIndex: isFocused ? 35 : 15,
        animated: !isCompleted,
        className: isCompleted ? "text-success-primary/75" : "text-danger-primary/85",
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: SECONDARY_ARROW_SIZE,
          height: SECONDARY_ARROW_SIZE,
          color: "currentColor",
        },
        style: {
          stroke: "currentColor",
          strokeWidth: isFocused ? 2 : 1.75,
          strokeDasharray: "6 4",
        },
        data: {
          sourceIssueId: blocker.id,
          targetIssueId: node.treeNode.entityId,
          sourceName: sourceTreeNode.label,
          targetName: node.treeNode.label,
          isParentChild: false,
          isDependency: true,
          isDependencyCompleted: isCompleted,
          canSetDependency: false,
          canReparent: canReparentWorkItemNode(node.treeNode, sourceTreeNode, issueInputMap),
          canEdit,
          isMenuOpen: openEdgeMenuId === edgeId,
          routeStyle,
          onToggleMenu: onToggleEdgeMenu,
          onSelectAction: onSelectEdgeAction,
        },
      });
    }
  }

  return {
    flowEdges: [...hierarchyEdges, ...dependencyEdges],
    crossDependencyCount: totalCrossDependencies,
  };
}
