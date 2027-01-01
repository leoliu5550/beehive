/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useState } from "react";
import type { OnNodeDrag, OnNodesChange } from "@xyflow/react";
import type { TMindMapIssueInput, TMindMapLayoutResult, TMindMapTreeNode } from "@plane/utils";
import { canDropMindMapNode } from "@plane/utils";

const DROP_HITBOX_PADDING = 14;

export type TUseMindMapDragDropParams = {
  layout: TMindMapLayoutResult;
  issueInputMap: Map<string, TMindMapIssueInput>;
  onDropWorkItem: (draggedNode: TMindMapTreeNode, targetNode: TMindMapTreeNode) => Promise<void>;
};

/**
 * Manages controlled React Flow node dragging and largest-AABB-overlap drop hit-testing.
 */
export function useMindMapDragDrop(params: TUseMindMapDragDropParams) {
  const { layout, issueInputMap, onDropWorkItem } = params;

  const [draggingPos, setDraggingPos] = useState<{ id: string; x: number; y: number } | null>(null);
  const [dropTargetNodeId, setDropTargetNodeId] = useState<string | null>(null);
  const [invalidDropTargetNodeId, setInvalidDropTargetNodeId] = useState<string | null>(null);

  const findBestOverlapCandidate = useCallback(
    (draggedId: string, draggedX: number, draggedY: number, draggedWidth: number, draggedHeight: number) => {
      const dragLeft = draggedX;
      const dragRight = draggedX + draggedWidth;
      const dragTop = draggedY;
      const dragBottom = draggedY + draggedHeight;

      let bestCandidate = null;
      let bestOverlapArea = 0;

      for (const candidate of layout.nodes) {
        if (candidate.id === draggedId || candidate.treeNode.kind === "draft") continue;
        const candLeft = candidate.x - DROP_HITBOX_PADDING;
        const candRight = candidate.x + candidate.width + DROP_HITBOX_PADDING;
        const candTop = candidate.y - DROP_HITBOX_PADDING;
        const candBottom = candidate.y + candidate.height + DROP_HITBOX_PADDING;

        const overlapW = Math.min(dragRight, candRight) - Math.max(dragLeft, candLeft);
        const overlapH = Math.min(dragBottom, candBottom) - Math.max(dragTop, candTop);
        if (overlapW > 0 && overlapH > 0) {
          const area = overlapW * overlapH;
          if (area > bestOverlapArea) {
            bestOverlapArea = area;
            bestCandidate = candidate;
          }
        }
      }

      return bestCandidate;
    },
    [layout.nodes]
  );

  const handleNodesChange: OnNodesChange = useCallback((changes) => {
    for (const change of changes) {
      if (change.type === "position") {
        if (change.dragging && change.position) {
          setDraggingPos({ id: change.id, x: change.position.x, y: change.position.y });
        } else if (change.dragging === false) {
          setDraggingPos((prev) => (prev?.id === change.id ? null : prev));
        }
      }
    }
  }, []);

  const handleNodeDrag: OnNodeDrag = useCallback(
    (_event, draggedFlowNode) => {
      const draggedLayoutNode = layout.nodeMap.get(draggedFlowNode.id);
      if (!draggedLayoutNode || draggedLayoutNode.treeNode.kind !== "work_item") return;

      setDraggingPos({ id: draggedFlowNode.id, x: draggedFlowNode.position.x, y: draggedFlowNode.position.y });

      const matchedCandidate = findBestOverlapCandidate(
        draggedFlowNode.id,
        draggedFlowNode.position.x,
        draggedFlowNode.position.y,
        draggedLayoutNode.width,
        draggedLayoutNode.height
      );

      if (!matchedCandidate) {
        setDropTargetNodeId(null);
        setInvalidDropTargetNodeId(null);
        return;
      }

      if (canDropMindMapNode(draggedLayoutNode.treeNode, matchedCandidate.treeNode, issueInputMap)) {
        setDropTargetNodeId(matchedCandidate.id);
        setInvalidDropTargetNodeId(null);
      } else {
        setDropTargetNodeId(null);
        setInvalidDropTargetNodeId(matchedCandidate.id);
      }
    },
    [findBestOverlapCandidate, issueInputMap, layout.nodeMap]
  );

  const handleNodeDragStop: OnNodeDrag = useCallback(
    (_event, draggedFlowNode) => {
      const draggedLayoutNode = layout.nodeMap.get(draggedFlowNode.id);
      const matchedCandidate =
        draggedLayoutNode && draggedLayoutNode.treeNode.kind === "work_item"
          ? findBestOverlapCandidate(
              draggedFlowNode.id,
              draggedFlowNode.position.x,
              draggedFlowNode.position.y,
              draggedLayoutNode.width,
              draggedLayoutNode.height
            )
          : null;
      const targetId = matchedCandidate?.id ?? dropTargetNodeId;

      setDraggingPos(null);
      setDropTargetNodeId(null);
      setInvalidDropTargetNodeId(null);

      if (!targetId) return;
      const draggedTreeNode = layout.treeNodeMap.get(draggedFlowNode.id);
      const targetTreeNode = layout.treeNodeMap.get(targetId);
      if (!draggedTreeNode || !targetTreeNode) return;
      if (!canDropMindMapNode(draggedTreeNode, targetTreeNode, issueInputMap)) return;

      void onDropWorkItem(draggedTreeNode, targetTreeNode);
    },
    [dropTargetNodeId, findBestOverlapCandidate, issueInputMap, layout.nodeMap, layout.treeNodeMap, onDropWorkItem]
  );

  return {
    draggingPos,
    dropTargetNodeId,
    invalidDropTargetNodeId,
    handleNodesChange,
    handleNodeDrag,
    handleNodeDragStop,
  };
}
