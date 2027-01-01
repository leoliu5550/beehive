/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Background,
  BackgroundVariant,
  MarkerType,
  MiniMap,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import type { Edge, EdgeTypes, Node, NodeTypes, OnNodeDrag, OnNodesChange } from "@xyflow/react";
// oxlint-disable-next-line import/no-unassigned-import
import "@xyflow/react/dist/style.css";
import {
  AddOutline,
  ArrowCollapseOutline,
  ArrowExpandOutline,
  BlockingOutline,
  HelpOutline,
  MinusOutline,
} from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { useTranslation } from "@plane/i18n";
import type { IIssueDisplayProperties, IModule, IState, TIssue, TProject } from "@plane/types";
import type { TMindMapDirection, TMindMapIssueInput, TMindMapLayoutResult, TMindMapTreeNode } from "@plane/utils";
import {
  canDropMindMapNode,
  canReparentWorkItemNode,
  canSetWorkItemDependency,
  cn,
  findNextMindMapNode,
} from "@plane/utils";
import type { TEdgeRelationAction, TEdgeRouteStyle } from "./edges/relation-edge";
import { RelationEdge } from "./edges/relation-edge";
import { DraftNode } from "./nodes/draft-node";
import { ModuleNode } from "./nodes/module-node";
import { ProjectRootNode } from "./nodes/root-node";
import { WorkItemNode } from "./nodes/work-item-node";
import type { TMindMapCallbacks } from "./types";

const NODE_TYPES: NodeTypes = {
  project: ProjectRootNode,
  module: ModuleNode,
  work_item: WorkItemNode,
  draft: DraftNode,
};

const EDGE_TYPES: EdgeTypes = {
  relation: RelationEdge,
};

const DROP_HITBOX_PADDING = 16;

type TMindMapCanvasProps = {
  project: TProject;
  layout: TMindMapLayoutResult;
  moduleMap: Record<string, IModule>;
  issuesMap: Record<string, TIssue>;
  issueInputMap: Map<string, TMindMapIssueInput>;
  getStateById: (stateId: string | null | undefined) => IState | undefined;
  displayProperties: IIssueDisplayProperties | undefined;
  showModules: boolean;
  canEdit: boolean;
  selectedNodeId: string | null;
  editingNodeId: string | null;
  isDraftSubmitting: boolean;
  hasMoreIssues: boolean;
  totalWorkItemCount: number;
  moduleCount: number;
  callbacks: TMindMapCallbacks;
  onDropWorkItem: (draggedNode: TMindMapTreeNode, targetNode: TMindMapTreeNode) => Promise<void>;
  onEdgeRelationAction: (params: {
    sourceIssueId: string;
    targetIssueId: string;
    action: TEdgeRelationAction;
  }) => Promise<void>;
  onExpandAll: () => void;
  onCollapseAll: () => void;
  onLoadMoreIssues: () => void;
  containerRef: React.RefObject<HTMLDivElement | null>;
};

function isEditableElement(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || target.isContentEditable;
}

function MindMapCanvasInner(props: TMindMapCanvasProps) {
  const {
    project,
    layout,
    moduleMap,
    issuesMap,
    issueInputMap,
    getStateById,
    displayProperties,
    showModules,
    canEdit,
    selectedNodeId,
    editingNodeId,
    isDraftSubmitting,
    hasMoreIssues,
    totalWorkItemCount,
    moduleCount,
    callbacks,
    onDropWorkItem,
    onEdgeRelationAction,
    onExpandAll,
    onCollapseAll,
    onLoadMoreIssues,
    containerRef,
  } = props;

  const { t } = useTranslation();
  const { fitView, zoomIn, zoomOut, setCenter, getZoom, getViewport } = useReactFlow();

  const [draggingPos, setDraggingPos] = useState<{ id: string; x: number; y: number } | null>(null);
  const [dropTargetNodeId, setDropTargetNodeId] = useState<string | null>(null);
  const [invalidDropTargetNodeId, setInvalidDropTargetNodeId] = useState<string | null>(null);
  const [openEdgeMenuId, setOpenEdgeMenuId] = useState<string | null>(null);
  const [showShortcuts, setShowShortcuts] = useState(false);
  const [showAllDependencies, setShowAllDependencies] = useState(false);

  const hasFittedInitialRef = useRef(false);

  useEffect(() => {
    hasFittedInitialRef.current = false;
  }, [project.id]);

  useEffect(() => {
    if (hasFittedInitialRef.current || layout.nodes.length === 0) return;
    hasFittedInitialRef.current = true;
    const timer = requestAnimationFrame(() => {
      void fitView({ padding: 0.24, maxZoom: 1, duration: 200 });
    });
    return () => cancelAnimationFrame(timer);
  }, [fitView, layout.nodes.length]);

  const flowNodes: Node[] = useMemo(
    () =>
      layout.nodes
        .map((layoutNode): Node | null => {
          const { treeNode } = layoutNode;
          const isBeingDragged = draggingPos?.id === layoutNode.id;
          const position = isBeingDragged
            ? { x: draggingPos.x, y: draggingPos.y }
            : { x: layoutNode.x, y: layoutNode.y };
          const isSelected = selectedNodeId === layoutNode.id;
          const isEditing = editingNodeId === layoutNode.id;
          const isDropTarget = dropTargetNodeId === layoutNode.id;
          const isInvalidDropTarget = invalidDropTargetNodeId === layoutNode.id;

          if (treeNode.kind === "project") {
            return {
              id: layoutNode.id,
              type: "project",
              position,
              initialWidth: layoutNode.width,
              initialHeight: layoutNode.height,
              draggable: false,
              selectable: false,
              style: { pointerEvents: "all" },
              data: {
                treeNode,
                project,
                showModules,
                canEdit,
                isSelected,
                isDropTarget,
                totalWorkItemCount,
                moduleCount,
                callbacks,
              },
            };
          }

          if (treeNode.kind === "module") {
            const moduleData = moduleMap[treeNode.entityId];
            if (!moduleData) return null;
            return {
              id: layoutNode.id,
              type: "module",
              position,
              initialWidth: layoutNode.width,
              initialHeight: layoutNode.height,
              draggable: false,
              selectable: false,
              style: { pointerEvents: "all" },
              data: {
                treeNode,
                moduleData,
                canEdit,
                isSelected,
                isEditing,
                isCollapsed: layoutNode.isCollapsed,
                isDropTarget,
                callbacks,
              },
            };
          }

          if (treeNode.kind === "work_item") {
            const issue = issuesMap[treeNode.entityId];
            if (!issue) return null;
            return {
              id: layoutNode.id,
              type: "work_item",
              position,
              initialWidth: layoutNode.width,
              initialHeight: layoutNode.height,
              draggable: canEdit && !isEditing,
              selectable: false,
              style: { pointerEvents: "all" },
              zIndex: isBeingDragged ? 50 : undefined,
              data: {
                treeNode,
                issue,
                state: getStateById(issue.state_id),
                projectIdentifier: project.identifier ?? "",
                displayProperties,
                canEdit,
                isSelected,
                isEditing,
                isCollapsed: layoutNode.isCollapsed,
                isDropTarget,
                isInvalidDropTarget,
                callbacks,
              },
            };
          }

          const isUnderProjectRoot = treeNode.parentNodeId === layout.root.id;
          return {
            id: layoutNode.id,
            type: "draft",
            position,
            initialWidth: layoutNode.width,
            initialHeight: layoutNode.height,
            draggable: false,
            selectable: false,
            style: { pointerEvents: "all" },
            zIndex: 40,
            data: {
              treeNode,
              draftKind: treeNode.draftKind ?? "work_item",
              isSubWorkItem: Boolean(treeNode.parentIssueId),
              canToggleKind: isUnderProjectRoot && showModules,
              isSubmitting: isDraftSubmitting,
              callbacks,
            },
          };
        })
        .filter((node): node is Node => node !== null),
    [
      layout.nodes,
      layout.root.id,
      draggingPos,
      selectedNodeId,
      editingNodeId,
      dropTargetNodeId,
      invalidDropTargetNodeId,
      project,
      showModules,
      canEdit,
      totalWorkItemCount,
      moduleCount,
      callbacks,
      moduleMap,
      issuesMap,
      getStateById,
      displayProperties,
      isDraftSubmitting,
    ]
  );

  const handleToggleEdgeMenu = useCallback((edgeId: string) => {
    setOpenEdgeMenuId((prev) => (prev === edgeId ? null : edgeId));
  }, []);

  const handleSelectEdgeAction = useCallback(
    async (params: { sourceIssueId: string; targetIssueId: string; action: TEdgeRelationAction }) => {
      setOpenEdgeMenuId(null);
      await onEdgeRelationAction(params);
    },
    [onEdgeRelationAction]
  );

  const { flowEdges, crossDependencyCount } = useMemo(() => {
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
                width: 15,
                height: 15,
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
            onToggleMenu: handleToggleEdgeMenu,
            onSelectAction: handleSelectEdgeAction,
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

    // Map each visible work item entityId to its visible node ID(s) for secondary / cross-branch dependency arrows
    const visibleIssueNodeIds = new Map<string, string[]>();
    for (const node of layout.nodes) {
      if (node.treeNode.kind !== "work_item") continue;
      const list = visibleIssueNodeIds.get(node.treeNode.entityId) ?? [];
      list.push(node.id);
      visibleIssueNodeIds.set(node.treeNode.entityId, list);
    }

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

        const isSameColumn = Math.abs(sourceLayoutNode.x - node.x) < 40;
        if (isSameColumn) {
          const minY = Math.min(sourceLayoutNode.y, node.y);
          const maxY = Math.max(sourceLayoutNode.y, node.y);
          const hasNodeBetween = layout.nodes.some(
            (other) =>
              other.id !== sourceId &&
              other.id !== node.id &&
              Math.abs(other.x - sourceLayoutNode.x) < 40 &&
              other.y > minY &&
              other.y < maxY
          );

          if (!hasNodeBetween) {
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
            width: 14,
            height: 14,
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
            onToggleMenu: handleToggleEdgeMenu,
            onSelectAction: handleSelectEdgeAction,
          },
        });
      }
    }

    return {
      flowEdges: [...hierarchyEdges, ...dependencyEdges],
      crossDependencyCount: totalCrossDependencies,
    };
  }, [
    layout.edges,
    layout.nodes,
    layout.nodeMap,
    layout.treeNodeMap,
    issuesMap,
    issueInputMap,
    getStateById,
    canEdit,
    selectedNodeId,
    showAllDependencies,
    openEdgeMenuId,
    handleToggleEdgeMenu,
    handleSelectEdgeAction,
  ]);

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

      const isValid = canDropMindMapNode(
        draggedLayoutNode.treeNode,
        matchedCandidate.treeNode,
        issueInputMap,
        "sub_item"
      );
      if (isValid) {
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
      if (!canDropMindMapNode(draggedTreeNode, targetTreeNode, issueInputMap, "sub_item")) return;

      void onDropWorkItem(draggedTreeNode, targetTreeNode);
    },
    [dropTargetNodeId, findBestOverlapCandidate, issueInputMap, layout.nodeMap, layout.treeNodeMap, onDropWorkItem]
  );

  const activeDraftLayoutNode = layout.nodes.find((n) => n.treeNode.kind === "draft") ?? null;
  const activeDraftNode = activeDraftLayoutNode?.treeNode ?? null;
  const activeSelectedNode = layout.treeNodeMap.get(selectedNodeId ?? layout.root.id) ?? layout.root;
  const isDraftUnderProjectRoot = Boolean(activeDraftNode && activeDraftNode.parentNodeId === layout.root.id);

  useEffect(() => {
    containerRef.current?.focus();
  }, [containerRef, project.id]);

  useEffect(() => {
    const handleWindowKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing) return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key === "Escape" && openEdgeMenuId) {
        event.preventDefault();
        event.stopPropagation();
        event.stopImmediatePropagation();
        setOpenEdgeMenuId(null);
        return;
      }

      // Do not hijack keys when a modal/dialog or command palette is open
      if (document.querySelector('[role="dialog"], [role="alertdialog"]')) return;

      const stop = () => {
        event.preventDefault();
        event.stopPropagation();
        event.stopImmediatePropagation();
      };

      // Escape always cancels an active draft or inline rename regardless of where focus currently is
      if (event.key === "Escape") {
        if (activeDraftNode) {
          stop();
          callbacks.onCancelDraft();
          return;
        }
        if (editingNodeId) {
          stop();
          callbacks.onCancelRename();
          return;
        }
        setShowShortcuts(false);
        return;
      }

      if (isEditableElement(event.target)) return;

      const target = event.target instanceof HTMLElement ? event.target : null;
      const isOutsideCanvasControl =
        Boolean(target) &&
        Boolean(containerRef.current) &&
        !containerRef.current!.contains(target) &&
        target !== document.body &&
        target !== document.documentElement;
      if (isOutsideCanvasControl && (event.key === "Enter" || event.key === " " || event.key === "Tab")) {
        return;
      }

      const activeId = selectedNodeId ?? layout.root.id;
      const activeTreeNode = layout.treeNodeMap.get(activeId);
      if (!activeTreeNode) return;

      const directionMap: Record<string, TMindMapDirection> = {
        ArrowUp: "up",
        ArrowDown: "down",
        ArrowLeft: "left",
        ArrowRight: "right",
      };
      const direction = directionMap[event.key];
      if (direction) {
        stop();
        const nextId = findNextMindMapNode(activeId, direction, layout);
        if (nextId) callbacks.onSelectNode(nextId);
        return;
      }

      if (event.key === " ") {
        if (activeTreeNode.kind !== "project" && activeTreeNode.totalDescendantCount > 0) {
          stop();
          callbacks.onToggleCollapse(activeTreeNode.id);
        }
        return;
      }

      if (!canEdit) return;

      if ((event.key === "m" || event.key === "M") && showModules) {
        stop();
        callbacks.onStartAddModule(activeTreeNode.kind === "module" ? activeTreeNode.id : null);
        return;
      }

      if (event.key === "Tab") {
        stop();
        if (event.shiftKey && activeTreeNode.kind === "project" && showModules) {
          callbacks.onStartAddModule();
          return;
        }
        if (activeTreeNode.kind === "project") {
          callbacks.onStartAddWorkItem({
            parentNodeId: activeTreeNode.id,
            moduleId: null,
            parentIssueId: null,
          });
        } else if (activeTreeNode.kind === "module") {
          callbacks.onStartAddWorkItem({
            parentNodeId: activeTreeNode.id,
            moduleId: activeTreeNode.entityId,
            parentIssueId: null,
          });
        } else if (activeTreeNode.kind === "work_item") {
          callbacks.onStartAddWorkItem({
            parentNodeId: activeTreeNode.id,
            moduleId: activeTreeNode.moduleId,
            parentIssueId: activeTreeNode.entityId,
          });
        }
        return;
      }

      if (event.key === "Enter") {
        stop();
        if (activeTreeNode.kind === "project") {
          callbacks.onStartAddWorkItem({
            parentNodeId: activeTreeNode.id,
            moduleId: null,
            parentIssueId: null,
          });
        } else if (activeTreeNode.kind === "module" && showModules) {
          callbacks.onStartAddModule(activeTreeNode.id);
        } else if (activeTreeNode.kind === "work_item" && activeTreeNode.parentNodeId) {
          const structuralParentId = activeTreeNode.structuralParentNodeId ?? activeTreeNode.parentNodeId;
          callbacks.onStartAddWorkItem({
            parentNodeId: structuralParentId,
            moduleId: activeTreeNode.moduleId,
            parentIssueId: activeTreeNode.parentIssueId,
            insertAfterNodeId: activeTreeNode.parentRelation === "dependency" ? null : activeTreeNode.id,
          });
        }
        return;
      }

      if (event.key === "F2") {
        if (activeTreeNode.kind === "module" || activeTreeNode.kind === "work_item") {
          stop();
          callbacks.onStartRename(activeTreeNode.id);
        }
        return;
      }

      if (event.key === "Delete" || event.key === "Backspace") {
        if (activeTreeNode.kind === "work_item") {
          const issue = issuesMap[activeTreeNode.entityId];
          if (issue) {
            stop();
            callbacks.onRequestDeleteIssue(issue);
          }
        } else if (activeTreeNode.kind === "module") {
          const mod = moduleMap[activeTreeNode.entityId];
          if (mod) {
            stop();
            callbacks.onRequestDeleteModule(mod);
          }
        }
      }
    };

    window.addEventListener("keydown", handleWindowKeyDown, { capture: true });
    return () => window.removeEventListener("keydown", handleWindowKeyDown, { capture: true });
  }, [
    activeDraftNode,
    editingNodeId,
    openEdgeMenuId,
    containerRef,
    selectedNodeId,
    layout,
    canEdit,
    showModules,
    callbacks,
    issuesMap,
    moduleMap,
  ]);

  // Smoothly pan the draft node into view whenever a new draft is opened or repositioned off-screen
  useEffect(() => {
    if (!activeDraftLayoutNode || !containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const viewport = getViewport();
    const screenX = activeDraftLayoutNode.x * viewport.zoom + viewport.x;
    const screenY = activeDraftLayoutNode.y * viewport.zoom + viewport.y;
    const screenRight = screenX + activeDraftLayoutNode.width * viewport.zoom;
    const screenBottom = screenY + activeDraftLayoutNode.height * viewport.zoom;
    const margin = 80;
    const isOutOfView =
      screenX < margin || screenY < margin || screenRight > rect.width - margin || screenBottom > rect.height - margin;

    if (isOutOfView) {
      const targetZoom = Math.max(getZoom(), 0.85);
      void setCenter(
        activeDraftLayoutNode.x + activeDraftLayoutNode.width / 2,
        activeDraftLayoutNode.y + activeDraftLayoutNode.height / 2,
        { zoom: targetZoom, duration: 220 }
      );
    }
  }, [activeDraftLayoutNode, containerRef, getViewport, getZoom, setCenter]);

  return (
    <div ref={containerRef} tabIndex={0} className="relative h-full w-full bg-surface-1 outline-none">
      <ReactFlow
        nodes={flowNodes}
        edges={flowEdges}
        nodeTypes={NODE_TYPES}
        edgeTypes={EDGE_TYPES}
        onNodesChange={handleNodesChange}
        onNodeDrag={handleNodeDrag}
        onNodeDragStop={handleNodeDragStop}
        onPaneClick={() => {
          setShowShortcuts(false);
          setOpenEdgeMenuId(null);
          containerRef.current?.focus();
        }}
        nodesConnectable={false}
        nodesFocusable={false}
        elementsSelectable={false}
        deleteKeyCode={null}
        minZoom={0.2}
        maxZoom={2}
        proOptions={{ hideAttribution: true }}
        className="bg-surface-1"
      >
        <Background variant={BackgroundVariant.Dots} gap={20} size={1} className="opacity-40" />

        {hasMoreIssues && (
          <Panel position="top-center">
            <button
              type="button"
              onClick={onLoadMoreIssues}
              className="shadow-sm rounded-full border border-subtle bg-layer-1 px-3 py-1.5 text-caption-sm-medium text-primary transition-colors hover:border-accent-strong hover:text-accent-primary"
            >
              {t("issue.mind_map.load_more")}
            </button>
          </Panel>
        )}

        {canEdit && (
          <Panel position="bottom-center">
            <div className="shadow-sm mb-1 flex flex-wrap items-center justify-center gap-2 rounded-full border border-subtle bg-layer-1/95 px-3.5 py-1.5 text-caption-xs-regular text-secondary backdrop-blur-xs">
              {activeDraftNode ? (
                <>
                  <span
                    className={cn(
                      "inline-flex items-center rounded px-1.5 py-0.5 text-[10px] font-semibold",
                      activeDraftNode.draftKind === "module"
                        ? "bg-label-purple-icon text-on-color"
                        : "bg-accent-primary/15 text-accent-primary"
                    )}
                  >
                    {activeDraftNode.draftKind === "module"
                      ? t("issue.mind_map.badge_module")
                      : activeDraftNode.parentIssueId
                        ? t("issue.mind_map.badge_sub_work_item")
                        : t("issue.mind_map.badge_work_item")}
                  </span>
                  {isDraftUnderProjectRoot && showModules && (
                    <span className="inline-flex items-center gap-1">
                      <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut key name */}
                        Tab
                      </kbd>
                      <span>{t("issue.mind_map.switch_draft_type_hint")}</span>
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1">
                    <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                      {/* i18n-ignore: keyboard shortcut key name */}
                      Enter
                    </kbd>
                    <span>{t("issue.mind_map.hint_confirm")}</span>
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                      {/* i18n-ignore: keyboard shortcut key name */}
                      Esc
                    </kbd>
                    <span>{t("issue.mind_map.hint_cancel")}</span>
                  </span>
                </>
              ) : activeSelectedNode.kind === "project" ? (
                <>
                  {showModules && (
                    <span className="inline-flex items-center gap-1 text-label-purple-text">
                      <kbd className="font-mono rounded border border-label-purple-border bg-label-purple-bg px-1 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut key name */}M
                      </kbd>
                      <span>{t("issue.mind_map.add_module")}</span>
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1">
                    <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                      {/* i18n-ignore: keyboard shortcut key name */}
                      Tab
                    </kbd>
                    <span>{t("issue.mind_map.add_work_item")}</span>
                  </span>
                </>
              ) : activeSelectedNode.kind === "module" ? (
                <>
                  <span className="inline-flex items-center gap-1">
                    <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                      {/* i18n-ignore: keyboard shortcut key name */}
                      Tab
                    </kbd>
                    <span>{t("issue.mind_map.hint_add_work_item_in_module")}</span>
                  </span>
                  {showModules && (
                    <span className="inline-flex items-center gap-1 text-label-purple-text">
                      <kbd className="font-mono rounded border border-label-purple-border bg-label-purple-bg px-1 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut key name */}
                        Enter
                      </kbd>
                      <span>{t("issue.mind_map.hint_add_sibling_module")}</span>
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1">
                    <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                      {/* i18n-ignore: keyboard shortcut key name */}
                      F2
                    </kbd>
                    <span>{t("issue.mind_map.shortcut_rename")}</span>
                  </span>
                </>
              ) : (
                <>
                  <span className="inline-flex items-center gap-1">
                    <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                      {/* i18n-ignore: keyboard shortcut key name */}
                      Tab
                    </kbd>
                    <span>{t("issue.mind_map.add_sub_work_item")}</span>
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                      {/* i18n-ignore: keyboard shortcut key name */}
                      Enter
                    </kbd>
                    <span>{t("issue.mind_map.hint_add_sibling_work_item")}</span>
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <kbd className="font-mono rounded border border-subtle bg-surface-1 px-1 py-0.5 text-[10px]">
                      {/* i18n-ignore: keyboard shortcut key name */}
                      F2
                    </kbd>
                    <span>{t("issue.mind_map.shortcut_rename")}</span>
                  </span>
                </>
              )}
            </div>
          </Panel>
        )}

        <Panel position="bottom-left">
          <div className="shadow-sm flex items-center gap-1 rounded-lg border border-subtle bg-layer-1/95 p-1 backdrop-blur-xs">
            <Tooltip label={t("issue.mind_map.zoom_out")} side="top">
              <button
                type="button"
                aria-label={t("issue.mind_map.zoom_out")}
                onClick={() => void zoomOut({ duration: 150 })}
                className="flex size-7 items-center justify-center rounded-md text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
              >
                <MinusOutline className="size-4" />
              </button>
            </Tooltip>

            <Tooltip label={t("issue.mind_map.zoom_in")} side="top">
              <button
                type="button"
                aria-label={t("issue.mind_map.zoom_in")}
                onClick={() => void zoomIn({ duration: 150 })}
                className="flex size-7 items-center justify-center rounded-md text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
              >
                <AddOutline className="size-4" />
              </button>
            </Tooltip>

            <Tooltip label={t("issue.mind_map.fit_view")} side="top">
              <button
                type="button"
                aria-label={t("issue.mind_map.fit_view")}
                onClick={() => void fitView({ padding: 0.24, maxZoom: 1, duration: 200 })}
                className="flex h-7 items-center justify-center rounded-md px-2 text-caption-sm-medium text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
              >
                {t("issue.mind_map.fit_view")}
              </button>
            </Tooltip>

            <span aria-hidden="true" className="bg-subtle mx-0.5 h-4 w-px" />

            <Tooltip label={t("issue.mind_map.expand_all")} side="top">
              <button
                type="button"
                aria-label={t("issue.mind_map.expand_all")}
                onClick={onExpandAll}
                className="flex size-7 items-center justify-center rounded-md text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
              >
                <ArrowExpandOutline className="size-4" />
              </button>
            </Tooltip>

            <Tooltip label={t("issue.mind_map.collapse_all")} side="top">
              <button
                type="button"
                aria-label={t("issue.mind_map.collapse_all")}
                onClick={onCollapseAll}
                className="flex size-7 items-center justify-center rounded-md text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
              >
                <ArrowCollapseOutline className="size-4" />
              </button>
            </Tooltip>

            <Tooltip
              label={
                showAllDependencies
                  ? t("issue.mind_map.focus_dependencies_only")
                  : t("issue.mind_map.show_all_dependencies")
              }
              side="top"
            >
              <button
                type="button"
                aria-label={
                  showAllDependencies
                    ? t("issue.mind_map.focus_dependencies_only")
                    : t("issue.mind_map.show_all_dependencies")
                }
                aria-pressed={showAllDependencies}
                onClick={() => setShowAllDependencies((prev) => !prev)}
                className={cn(
                  "relative flex h-7 items-center justify-center gap-1 rounded-md px-1.5 transition-colors",
                  showAllDependencies
                    ? "bg-danger-subtle/50 text-danger-primary"
                    : "text-secondary hover:bg-layer-2 hover:text-primary"
                )}
              >
                <BlockingOutline className="size-4" />
                {crossDependencyCount > 0 && (
                  <span className="text-[10px] font-semibold tabular-nums">{crossDependencyCount}</span>
                )}
              </button>
            </Tooltip>

            <span aria-hidden="true" className="bg-subtle mx-0.5 h-4 w-px" />

            <div className="relative">
              <Tooltip label={t("issue.mind_map.shortcuts_title")} side="top">
                <button
                  type="button"
                  aria-label={t("issue.mind_map.shortcuts_title")}
                  onClick={() => setShowShortcuts((prev) => !prev)}
                  className={cn(
                    "flex size-7 items-center justify-center rounded-md transition-colors",
                    showShortcuts
                      ? "bg-accent-primary/15 text-accent-primary"
                      : "text-secondary hover:bg-layer-2 hover:text-primary"
                  )}
                >
                  <HelpOutline className="size-4" />
                </button>
              </Tooltip>

              {showShortcuts && (
                <div className="shadow-lg absolute bottom-9 left-0 z-50 w-72 rounded-lg border border-subtle bg-layer-1 p-3">
                  <div className="mb-2 text-caption-sm-semibold text-primary">
                    {t("issue.mind_map.shortcuts_title")}
                  </div>
                  <dl className="space-y-1.5 text-caption-xs-regular text-secondary">
                    <div className="flex items-center justify-between gap-2">
                      <dt>{t("issue.mind_map.shortcut_add_child")}</dt>
                      <dd className="font-mono rounded border border-subtle bg-surface-1 px-1.5 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut key name */}
                        Tab
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <dt>{t("issue.mind_map.shortcut_add_sibling")}</dt>
                      <dd className="font-mono rounded border border-subtle bg-surface-1 px-1.5 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut key name */}
                        Enter
                      </dd>
                    </div>
                    {showModules && (
                      <div className="flex items-center justify-between gap-2">
                        <dt>{t("issue.mind_map.shortcut_add_module")}</dt>
                        <dd className="font-mono rounded border border-subtle bg-surface-1 px-1.5 py-0.5 text-[10px]">
                          {/* i18n-ignore: keyboard shortcut key name */}M
                        </dd>
                      </div>
                    )}
                    <div className="flex items-center justify-between gap-2">
                      <dt>{t("issue.mind_map.shortcut_rename")}</dt>
                      <dd className="font-mono rounded border border-subtle bg-surface-1 px-1.5 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut key name */}
                        F2
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <dt>{t("issue.mind_map.shortcut_toggle_collapse")}</dt>
                      <dd className="font-mono rounded border border-subtle bg-surface-1 px-1.5 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut key name */}
                        Space
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <dt>{t("issue.mind_map.shortcut_navigate")}</dt>
                      <dd className="font-mono rounded border border-subtle bg-surface-1 px-1.5 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut arrow glyphs */}↑ ↓ ← →
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <dt>{t("issue.mind_map.shortcut_delete")}</dt>
                      <dd className="font-mono rounded border border-subtle bg-surface-1 px-1.5 py-0.5 text-[10px]">
                        {/* i18n-ignore: keyboard shortcut key name */}
                        Del
                      </dd>
                    </div>
                  </dl>
                </div>
              )}
            </div>
          </div>
        </Panel>

        <MiniMap
          pannable
          zoomable
          nodeStrokeWidth={2}
          nodeColor={(node) => {
            if (node.id === selectedNodeId) return "#3f76ff";
            if (node.type === "project") return "#3f76ff";
            if (node.type === "module") return "#8b5cf6";
            if (node.type === "draft") return "#93c5fd";
            return "#94a3b8";
          }}
          className="!shadow-sm !rounded-lg !border !border-subtle !bg-layer-1/90"
          maskColor="rgba(148, 163, 184, 0.18)"
        />
      </ReactFlow>
    </div>
  );
}

export function MindMapCanvas(props: TMindMapCanvasProps) {
  return (
    <ReactFlowProvider>
      <MindMapCanvasInner {...props} />
    </ReactFlowProvider>
  );
}
