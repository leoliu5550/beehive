/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { comparer } from "mobx";
import { observer } from "mobx-react";
import { useTheme } from "next-themes";
import {
  Background,
  BackgroundVariant,
  MiniMap,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import type { EdgeTypes, Node, NodeTypes } from "@xyflow/react";
// oxlint-disable-next-line import/no-unassigned-import
import "@xyflow/react/dist/style.css";
import { useTranslation } from "@plane/i18n";
import type { IIssueDisplayProperties, IModule, IState, TIssue, TProject } from "@plane/types";
import type { TMindMapIssueInput, TMindMapLayoutResult, TMindMapTreeNode } from "@plane/utils";
import { getVisibleMindMapNode } from "@plane/utils";
import { MindMapShortcutBar } from "./components/mind-map-shortcut-bar";
import { MindMapToolbar } from "./components/mind-map-toolbar";
import { buildMindMapFlowEdges } from "./edges/build-flow-edges";
import { RelationEdge } from "./edges/relation-edge";
import type { TEdgeRelationAction } from "./edges/relation-edge";
import { useMindMapDragDrop } from "./hooks/use-mind-map-drag-drop";
import { FOCUSABLE_CONTROL_SELECTOR, useMindMapKeyboard } from "./hooks/use-mind-map-keyboard";
import { DraftNode } from "./nodes/draft-node";
import { ModuleNode } from "./nodes/module-node";
import { ProjectRootNode } from "./nodes/root-node";
import { WorkItemNode } from "./nodes/work-item-node";
import type { TMindMapCallbacks } from "./types";

const FIT_VIEW_PADDING = 0.24;
const DRAFT_AUTOPAN_MARGIN = 80;
const DRAFT_AUTOPAN_MIN_ZOOM = 0.85;
const ZOOM_ANIMATION_MS = 150;
const FIT_VIEW_ANIMATION_MS = 200;
const PAN_ANIMATION_MS = 220;

const NODE_TYPES: NodeTypes = {
  project: ProjectRootNode,
  module: ModuleNode,
  work_item: WorkItemNode,
  draft: DraftNode,
};

const EDGE_TYPES: EdgeTypes = {
  relation: RelationEdge,
};

/** Whether nothing that can change about a node did. The other fields follow from its id. */
const isSameFlowNode = (a: Node, b: Node): boolean =>
  a.draggable === b.draggable &&
  a.zIndex === b.zIndex &&
  a.measured === b.measured &&
  comparer.shallow(a.position, b.position) &&
  comparer.shallow(a.data, b.data);

export type TMindMapCanvasProps = {
  project: TProject;
  layout: TMindMapLayoutResult;
  moduleMap: Record<string, IModule>;
  issuesMap: Record<string, TIssue>;
  issueInputMap: Map<string, TMindMapIssueInput>;
  getStateById: (stateId: string | null | undefined) => IState | undefined;
  displayProperties: IIssueDisplayProperties | undefined;
  showModules: boolean;
  canEdit: boolean;
  isPeekOpen: boolean;
  selectedNodeId: string | null;
  editingNodeId: string | null;
  isDraftSubmitting: boolean;
  hasMoreIssues: boolean;
  isLoadingMore: boolean;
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

const MindMapCanvasInner = observer(function MindMapCanvasInner(props: TMindMapCanvasProps) {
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
    isPeekOpen,
    selectedNodeId,
    editingNodeId,
    isDraftSubmitting,
    hasMoreIssues,
    isLoadingMore,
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
  const { resolvedTheme } = useTheme();
  const { fitView, zoomIn, zoomOut, setCenter, getZoom, getViewport } = useReactFlow();

  const [openEdgeMenuId, setOpenEdgeMenuId] = useState<string | null>(null);
  const [showShortcuts, setShowShortcuts] = useState(false);
  const [showAllDependencies, setShowAllDependencies] = useState(false);

  const hasFittedInitialRef = useRef(false);
  const previousNodesRef = useRef<Map<string, Node>>(new Map());

  useEffect(() => {
    hasFittedInitialRef.current = false;
  }, [project.id]);

  useEffect(() => {
    if (hasFittedInitialRef.current || layout.nodes.length === 0) return;
    hasFittedInitialRef.current = true;
    const timer = requestAnimationFrame(() => {
      void fitView({ padding: FIT_VIEW_PADDING, maxZoom: 1, duration: FIT_VIEW_ANIMATION_MS });
    });
    return () => cancelAnimationFrame(timer);
  }, [fitView, layout.nodes.length]);

  const {
    draggingPos,
    dropTargetNodeId,
    invalidDropTargetNodeId,
    measuredSizes,
    handleNodesChange,
    handleNodeDrag,
    handleNodeDragStop,
  } = useMindMapDragDrop({
    layout,
    issueInputMap,
    onDropWorkItem,
  });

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

  // What is highlighted, and what the keyboard acts on: a node hidden by a collapse passes the selection to its ancestor
  const activeSelectedNode = getVisibleMindMapNode(selectedNodeId, layout);
  const activeNodeId = activeSelectedNode.id;

  // Build React Flow nodes synchronously inside observer so MobX updates to issue state/priority/assignees re-render live
  const flowNodes: Node[] = layout.nodes
    .map((layoutNode): Node | null => {
      const { treeNode } = layoutNode;
      const isBeingDragged = draggingPos?.id === layoutNode.id;
      const position = isBeingDragged ? { x: draggingPos.x, y: draggingPos.y } : { x: layoutNode.x, y: layoutNode.y };
      const isSelected = activeNodeId === layoutNode.id;
      const isEditing = editingNodeId === layoutNode.id;
      const isDropTarget = dropTargetNodeId === layoutNode.id;
      const isInvalidDropTarget = invalidDropTargetNodeId === layoutNode.id;

      if (treeNode.kind === "project") {
        return {
          id: layoutNode.id,
          type: "project",
          position,
          measured: measuredSizes.get(layoutNode.id),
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
          measured: measuredSizes.get(layoutNode.id),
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
          measured: measuredSizes.get(layoutNode.id),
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
        measured: measuredSizes.get(layoutNode.id),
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
    .filter((node): node is Node => node !== null)
    .map((node) => {
      // Cards observe their own data, so an unchanged node can stay the same object and React Flow skips it
      const previous = previousNodesRef.current.get(node.id);
      return previous && isSameFlowNode(previous, node) ? previous : node;
    });
  previousNodesRef.current = new Map(flowNodes.map((node) => [node.id, node]));

  const { flowEdges, crossDependencyCount } = buildMindMapFlowEdges({
    layout,
    issuesMap,
    issueInputMap,
    getStateById,
    canEdit,
    selectedNodeId: activeNodeId,
    showAllDependencies,
    openEdgeMenuId,
    onToggleEdgeMenu: handleToggleEdgeMenu,
    onSelectEdgeAction: handleSelectEdgeAction,
  });

  const activeDraftLayoutNode = useMemo(
    () => layout.nodes.find((n) => n.treeNode.kind === "draft") ?? null,
    [layout.nodes]
  );
  const activeDraftNode = activeDraftLayoutNode?.treeNode ?? null;
  const isDraftUnderProjectRoot = Boolean(activeDraftNode && activeDraftNode.parentNodeId === layout.root.id);

  useEffect(() => {
    containerRef.current?.focus();
  }, [containerRef, project.id]);

  const handleCloseEdgeMenu = useCallback(() => setOpenEdgeMenuId(null), []);
  const handleCloseShortcuts = useCallback(() => setShowShortcuts(false), []);

  useMindMapKeyboard({
    containerRef,
    layout,
    selectedNodeId,
    activeDraftNode,
    editingNodeId,
    openEdgeMenuId,
    isPeekOpen,
    canEdit,
    showModules,
    issuesMap,
    moduleMap,
    callbacks,
    onCloseEdgeMenu: handleCloseEdgeMenu,
    onCloseShortcuts: handleCloseShortcuts,
  });

  // Smoothly pan the draft node into view whenever a new draft is opened or repositioned off-screen
  useEffect(() => {
    if (!activeDraftLayoutNode || !containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const viewport = getViewport();
    const screenX = activeDraftLayoutNode.x * viewport.zoom + viewport.x;
    const screenY = activeDraftLayoutNode.y * viewport.zoom + viewport.y;
    const screenRight = screenX + activeDraftLayoutNode.width * viewport.zoom;
    const screenBottom = screenY + activeDraftLayoutNode.height * viewport.zoom;
    const isOutOfView =
      screenX < DRAFT_AUTOPAN_MARGIN ||
      screenY < DRAFT_AUTOPAN_MARGIN ||
      screenRight > rect.width - DRAFT_AUTOPAN_MARGIN ||
      screenBottom > rect.height - DRAFT_AUTOPAN_MARGIN;

    if (isOutOfView) {
      const targetZoom = Math.max(getZoom(), DRAFT_AUTOPAN_MIN_ZOOM);
      void setCenter(
        activeDraftLayoutNode.x + activeDraftLayoutNode.width / 2,
        activeDraftLayoutNode.y + activeDraftLayoutNode.height / 2,
        { zoom: targetZoom, duration: PAN_ANIMATION_MS }
      );
    }
  }, [activeDraftLayoutNode, containerRef, getViewport, getZoom, setCenter]);

  const colorMode = resolvedTheme === "dark" ? "dark" : "light";

  return (
    <div
      ref={containerRef}
      role="tree"
      aria-label={project.name}
      tabIndex={0}
      className="relative h-full w-full bg-surface-1 outline-none"
      onClickCapture={(e) => {
        // A mouse click leaves the focus on the button, where Enter would press it again instead of adding a card
        const focused = document.activeElement;
        if (e.detail > 0 && focused?.matches(FOCUSABLE_CONTROL_SELECTOR) && e.currentTarget.contains(focused)) {
          e.currentTarget.focus({ preventScroll: true });
        }
      }}
    >
      <ReactFlow
        nodes={flowNodes}
        edges={flowEdges}
        nodeTypes={NODE_TYPES}
        edgeTypes={EDGE_TYPES}
        colorMode={colorMode}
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
        zoomOnDoubleClick={false}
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
              disabled={isLoadingMore}
              onClick={onLoadMoreIssues}
              className="shadow-sm rounded-full border border-subtle bg-layer-1 px-3 py-1.5 text-caption-sm-medium text-primary transition-colors hover:border-accent-strong hover:text-accent-primary disabled:cursor-not-allowed disabled:opacity-60"
            >
              {t("issue.mind_map.load_more")}
            </button>
          </Panel>
        )}

        {canEdit && (
          <Panel position="bottom-center">
            <MindMapShortcutBar
              activeDraftNode={activeDraftNode}
              activeSelectedNode={activeSelectedNode}
              isDraftUnderProjectRoot={isDraftUnderProjectRoot}
              showModules={showModules}
            />
          </Panel>
        )}

        <Panel position="bottom-left">
          <MindMapToolbar
            showModules={showModules}
            showShortcuts={showShortcuts}
            showAllDependencies={showAllDependencies}
            crossDependencyCount={crossDependencyCount}
            onZoomOut={() => void zoomOut({ duration: ZOOM_ANIMATION_MS })}
            onZoomIn={() => void zoomIn({ duration: ZOOM_ANIMATION_MS })}
            onFitView={() => void fitView({ padding: FIT_VIEW_PADDING, maxZoom: 1, duration: FIT_VIEW_ANIMATION_MS })}
            onExpandAll={onExpandAll}
            onCollapseAll={onCollapseAll}
            onToggleDependencies={() => setShowAllDependencies((prev) => !prev)}
            onToggleShortcuts={() => setShowShortcuts((prev) => !prev)}
          />
        </Panel>

        <MiniMap
          pannable
          zoomable
          nodeStrokeWidth={2}
          nodeColor={(node) => {
            if (node.id === activeNodeId || node.type === "project") return "var(--bg-accent-primary, #f59e0b)";
            if (node.type === "module") return "var(--color-purple-500, #8b5cf6)";
            if (node.type === "draft") return "var(--brand-300, #fcd34d)";
            return colorMode === "dark" ? "#64748b" : "#94a3b8";
          }}
          className="!shadow-sm !rounded-lg !border !border-subtle !bg-layer-1/90"
          maskColor={colorMode === "dark" ? "rgba(15, 23, 42, 0.45)" : "rgba(148, 163, 184, 0.18)"}
        />
      </ReactFlow>
    </div>
  );
});

export function MindMapCanvas(props: TMindMapCanvasProps) {
  return (
    <ReactFlowProvider>
      <MindMapCanvasInner {...props} />
    </ReactFlowProvider>
  );
}
