/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useState } from "react";
import type { OnNodeDrag, OnNodesChange } from "@xyflow/react";
import type { TMindMapIssueInput, TMindMapLayoutResult, TMindMapTreeNode } from "@plane/utils";
import { canDropMindMapNode, findMindMapDropTarget } from "@plane/utils";

export type TUseMindMapDragDropParams = {
  layout: TMindMapLayoutResult;
  issueInputMap: Map<string, TMindMapIssueInput>;
  onDropWorkItem: (draggedNode: TMindMapTreeNode, targetNode: TMindMapTreeNode) => Promise<void>;
};

/**
 * Manages controlled React Flow node dragging, drop hit-testing and measured sizes.
 */
export function useMindMapDragDrop(params: TUseMindMapDragDropParams) {
  const { layout, issueInputMap, onDropWorkItem } = params;

  const [draggingPos, setDraggingPos] = useState<{ id: string; x: number; y: number } | null>(null);
  const [dropTargetNodeId, setDropTargetNodeId] = useState<string | null>(null);
  const [invalidDropTargetNodeId, setInvalidDropTargetNodeId] = useState<string | null>(null);

  // Sizes React Flow measured. Nodes that come back without them are measured anew on every render.
  const [measuredSizes, setMeasuredSizes] = useState<ReadonlyMap<string, { width: number; height: number }>>(
    () => new Map()
  );

  const handleNodesChange: OnNodesChange = useCallback((changes) => {
    const newSizes = new Map<string, { width: number; height: number }>();
    for (const change of changes) {
      if (change.type === "position") {
        if (change.dragging && change.position) {
          setDraggingPos({ id: change.id, x: change.position.x, y: change.position.y });
        } else if (change.dragging === false) {
          setDraggingPos((prev) => (prev?.id === change.id ? null : prev));
        }
      } else if (change.type === "dimensions" && change.dimensions) {
        newSizes.set(change.id, change.dimensions);
      }
    }
    if (newSizes.size > 0) setMeasuredSizes((prev) => new Map([...prev, ...newSizes]));
  }, []);

  const handleNodeDrag: OnNodeDrag = useCallback(
    (_event, draggedFlowNode) => {
      const draggedLayoutNode = layout.nodeMap.get(draggedFlowNode.id);
      if (!draggedLayoutNode || draggedLayoutNode.treeNode.kind !== "work_item") return;

      setDraggingPos({ id: draggedFlowNode.id, x: draggedFlowNode.position.x, y: draggedFlowNode.position.y });

      const matchedCandidate = findMindMapDropTarget(draggedFlowNode.id, draggedFlowNode.position, layout);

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
    [issueInputMap, layout]
  );

  const handleNodeDragStop: OnNodeDrag = useCallback(
    (_event, draggedFlowNode) => {
      setDraggingPos(null);
      setDropTargetNodeId(null);
      setInvalidDropTargetNodeId(null);

      const draggedTreeNode = layout.treeNodeMap.get(draggedFlowNode.id);
      const targetTreeNode = findMindMapDropTarget(draggedFlowNode.id, draggedFlowNode.position, layout)?.treeNode;
      if (!draggedTreeNode || !targetTreeNode) return;
      if (!canDropMindMapNode(draggedTreeNode, targetTreeNode, issueInputMap)) return;

      void onDropWorkItem(draggedTreeNode, targetTreeNode);
    },
    [issueInputMap, layout, onDropWorkItem]
  );

  return {
    draggingPos,
    dropTargetNodeId,
    invalidDropTargetNodeId,
    measuredSizes,
    handleNodesChange,
    handleNodeDrag,
    handleNodeDragStop,
  };
}
