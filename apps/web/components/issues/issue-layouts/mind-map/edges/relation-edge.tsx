/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { BaseEdge, EdgeLabelRenderer, getBezierPath } from "@xyflow/react";
import type { Edge, EdgeProps } from "@xyflow/react";
import { BlockingOutline, DeleteOutline, SubWorkItemsOutline, TickOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { cn, getMindMapEdgeMode } from "@plane/utils";

const RIGHT_ARC_MIN_BULGE = 44;
const RIGHT_ARC_MAX_BULGE = 96;
const RIGHT_ARC_RATIO = 0.28;
const BOTTOM_ARC_MIN_BULGE = 42;
const BOTTOM_ARC_MAX_BULGE = 84;
const BOTTOM_ARC_RATIO = 0.22;

export type TEdgeRelationAction = "sub_only" | "dep_only" | "remove_dep";
export type TEdgeRouteStyle = "bezier" | "right-arc" | "bottom-arc";

export type TRelationEdgeData = {
  sourceIssueId: string;
  targetIssueId: string;
  sourceName: string;
  targetName: string;
  isParentChild: boolean;
  isDependency: boolean;
  isDependencyCompleted: boolean;
  canSetDependency: boolean;
  canReparent: boolean;
  canEdit: boolean;
  isMenuOpen: boolean;
  routeStyle?: TEdgeRouteStyle;
  onToggleMenu: (edgeId: string) => void;
  onSelectAction: (params: {
    sourceIssueId: string;
    targetIssueId: string;
    action: TEdgeRelationAction;
  }) => Promise<void>;
};

export type TRelationFlowEdge = Edge<TRelationEdgeData, "relation">;

export function RelationEdge(props: EdgeProps<TRelationFlowEdge>) {
  const { id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, style, markerEnd, data } = props;
  const { t } = useTranslation();

  const routeStyle = data?.routeStyle ?? "bezier";
  let edgePath: string;
  let labelX: number;
  let labelY: number;

  if (routeStyle === "right-arc") {
    const dy = Math.abs(targetY - sourceY);
    const bulge = Math.min(RIGHT_ARC_MAX_BULGE, Math.max(RIGHT_ARC_MIN_BULGE, dy * RIGHT_ARC_RATIO));
    const ctrlX = Math.max(sourceX, targetX) + bulge;
    edgePath = `M ${sourceX} ${sourceY} C ${ctrlX} ${sourceY}, ${ctrlX} ${targetY}, ${targetX} ${targetY}`;
    // Cubic bezier midpoint at t=0.5
    labelX = 0.125 * sourceX + 0.375 * ctrlX + 0.375 * ctrlX + 0.125 * targetX;
    labelY = (sourceY + targetY) / 2;
  } else if (routeStyle === "bottom-arc") {
    const dx = Math.abs(targetX - sourceX);
    const bulge = Math.min(BOTTOM_ARC_MAX_BULGE, Math.max(BOTTOM_ARC_MIN_BULGE, dx * BOTTOM_ARC_RATIO));
    const ctrlY = Math.max(sourceY, targetY) + bulge;
    edgePath = `M ${sourceX} ${sourceY} C ${sourceX} ${ctrlY}, ${targetX} ${ctrlY}, ${targetX} ${targetY}`;
    labelX = (sourceX + targetX) / 2;
    labelY = 0.125 * sourceY + 0.375 * ctrlY + 0.375 * ctrlY + 0.125 * targetY;
  } else {
    [edgePath, labelX, labelY] = getBezierPath({
      sourceX,
      sourceY,
      sourcePosition,
      targetX,
      targetY,
      targetPosition,
    });
  }

  if (!data) {
    return <BaseEdge id={id} path={edgePath} style={style} markerEnd={markerEnd} />;
  }

  const {
    sourceIssueId,
    targetIssueId,
    isParentChild,
    isDependency,
    isDependencyCompleted,
    canSetDependency,
    canReparent,
    canEdit,
    isMenuOpen,
    onToggleMenu,
    onSelectAction,
  } = data;

  const currentMode = getMindMapEdgeMode(isParentChild, isDependency);

  const triggerAction = (action: TEdgeRelationAction) => {
    if (action === currentMode) {
      onToggleMenu(id);
      return;
    }
    void onSelectAction({ sourceIssueId, targetIssueId, action });
  };

  return (
    <>
      <BaseEdge id={id} path={edgePath} style={style} markerEnd={markerEnd} />

      <EdgeLabelRenderer>
        <div
          role="presentation"
          style={{
            position: "absolute",
            transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
            pointerEvents: "all",
            zIndex: isMenuOpen ? 60 : 20,
          }}
          className="nodrag nopan"
          onMouseDown={(e) => e.stopPropagation()}
        >
          <div className="relative flex items-center justify-center">
            <button
              type="button"
              disabled={!canEdit}
              aria-label={
                isDependency ? t("issue.mind_map.edge_badge_dependency") : t("issue.mind_map.edge_badge_sub_item")
              }
              title={isDependency ? t("issue.mind_map.edge_badge_dependency") : t("issue.mind_map.edge_badge_sub_item")}
              onClick={(e) => {
                e.stopPropagation();
                if (canEdit) onToggleMenu(id);
              }}
              className={cn(
                "shadow-xs flex size-[22px] items-center justify-center rounded-full border transition-all",
                isDependency
                  ? isDependencyCompleted
                    ? "border-success-subtle bg-layer-1 text-success-primary hover:border-success-strong"
                    : "border-danger-subtle bg-layer-1 text-danger-primary hover:border-danger-strong"
                  : isMenuOpen
                    ? "border-accent-strong bg-layer-1 text-accent-primary"
                    : "border-subtle bg-layer-1/95 text-tertiary opacity-80 hover:border-accent-strong hover:text-accent-primary hover:opacity-100",
                !canEdit && "cursor-default"
              )}
            >
              {isDependency ? (
                <BlockingOutline className="size-3 shrink-0" />
              ) : (
                <SubWorkItemsOutline className="size-3 shrink-0" />
              )}
            </button>

            {isMenuOpen && canEdit && (
              <div
                role="menu"
                tabIndex={-1}
                onClick={(e) => e.stopPropagation()}
                onKeyDown={(e) => e.stopPropagation()}
                className="shadow-lg absolute top-7 left-1/2 z-50 w-56 -translate-x-1/2 rounded-lg border border-subtle bg-layer-1 p-1.5"
              >
                <div className="px-2 py-1 text-[10px] font-semibold text-tertiary">
                  {t("issue.mind_map.edge_menu_title")}
                </div>

                {/* Option 1: Sub-work item */}
                <button
                  type="button"
                  disabled={!isParentChild && !canReparent}
                  onClick={() => triggerAction("sub_only")}
                  className={cn(
                    "flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-caption-xs-medium transition-colors",
                    currentMode === "sub_only"
                      ? "bg-accent-primary/10 text-accent-primary"
                      : "text-primary hover:bg-layer-2",
                    !isParentChild && !canReparent && "cursor-not-allowed opacity-45"
                  )}
                >
                  <span className="flex items-center gap-1.5">
                    <SubWorkItemsOutline className="size-3.5 shrink-0" />
                    <span>{t("issue.mind_map.edge_option_sub_only")}</span>
                  </span>
                  {currentMode === "sub_only" && <TickOutline className="size-3.5 shrink-0" />}
                </button>

                {/* Option 2: Prerequisite dependency (same level, complete A before B) */}
                <button
                  type="button"
                  disabled={!isDependency && !canSetDependency}
                  onClick={() => triggerAction("dep_only")}
                  className={cn(
                    "flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-caption-xs-medium transition-colors",
                    currentMode === "dep_only"
                      ? "bg-danger-subtle/40 text-danger-primary"
                      : "text-primary hover:bg-layer-2",
                    !isDependency && !canSetDependency && "cursor-not-allowed opacity-45"
                  )}
                >
                  <span className="flex items-center gap-1.5">
                    <BlockingOutline className="size-3.5 shrink-0 text-danger-primary" />
                    <span>{t("issue.mind_map.edge_option_dep_only")}</span>
                  </span>
                  {currentMode === "dep_only" && <TickOutline className="size-3.5 shrink-0" />}
                </button>

                {/* Option 3: Remove standalone dependency */}
                {!isParentChild && isDependency && (
                  <>
                    <div className="my-1 h-px bg-layer-3" />
                    <button
                      type="button"
                      onClick={() => triggerAction("remove_dep")}
                      className="flex w-full items-center gap-1.5 rounded-md px-2 py-1.5 text-left text-caption-xs-medium text-danger-primary transition-colors hover:bg-danger-subtle/40"
                    >
                      <DeleteOutline className="size-3.5 shrink-0" />
                      <span>{t("issue.mind_map.edge_option_remove_dep")}</span>
                    </button>
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      </EdgeLabelRenderer>
    </>
  );
}
