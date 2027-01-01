/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { Handle, Position } from "@xyflow/react";
import type { Node, NodeProps } from "@xyflow/react";
import { AddOutline, ChevronRightOutline, DeleteOutline, ModuleOutline, NewTabOutline } from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
import type { TModuleNodeData } from "../types";

export type TModuleFlowNode = Node<TModuleNodeData, "module">;

export function ModuleNode({ data }: NodeProps<TModuleFlowNode>) {
  const { treeNode, moduleData, canEdit, isSelected, isEditing, isCollapsed, isDropTarget, callbacks } = data;
  const { t } = useTranslation();

  const [draftName, setDraftName] = useState(moduleData.name);
  const inputRef = useRef<HTMLInputElement>(null);
  const isCancellingRef = useRef(false);

  useEffect(() => {
    setDraftName(moduleData.name);
  }, [moduleData.name]);

  useEffect(() => {
    if (isEditing) {
      isCancellingRef.current = false;
      setDraftName(moduleData.name);
      requestAnimationFrame(() => {
        inputRef.current?.focus();
        inputRef.current?.select();
      });
    }
  }, [isEditing, moduleData.name]);

  const handleCommit = async () => {
    if (isCancellingRef.current) return;
    const trimmed = draftName.trim();
    if (!trimmed || trimmed === moduleData.name) {
      callbacks.onCancelRename();
      return;
    }
    await callbacks.onCommitRename(treeNode, trimmed);
  };

  return (
    <div
      role="treeitem"
      aria-selected={isSelected}
      tabIndex={-1}
      onClick={() => callbacks.onSelectNode(treeNode.id)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          callbacks.onSelectNode(treeNode.id);
        }
      }}
      onDoubleClick={(e) => {
        e.stopPropagation();
        if (canEdit) callbacks.onStartRename(treeNode.id);
      }}
      className={cn(
        "group shadow-xs relative flex h-[62px] w-[236px] items-center gap-2 rounded-lg border px-3 transition-all",
        "border-label-purple-border bg-label-purple-bg text-primary",
        isDropTarget
          ? "ring-accent-primary/35 border-accent-strong ring-2"
          : isSelected
            ? "ring-2 ring-label-purple-icon/40"
            : "hover:brightness-98"
      )}
    >
      <span aria-hidden="true" className="h-9 w-1 shrink-0 rounded-full bg-label-purple-icon" />

      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <div className="flex items-center gap-1 text-[10px] font-semibold text-label-purple-text">
          <ModuleOutline className="size-3 shrink-0" />
          <span>{t("issue.mind_map.badge_module")}</span>
        </div>

        {isEditing ? (
          <input
            ref={inputRef}
            type="text"
            value={draftName}
            placeholder={t("issue.mind_map.rename_placeholder")}
            onChange={(e) => setDraftName(e.target.value)}
            onBlur={() => {
              void handleCommit();
            }}
            onKeyDown={(e) => {
              e.stopPropagation();
              if (e.nativeEvent.isComposing) return;
              if (e.key === "Enter") {
                e.preventDefault();
                void handleCommit();
              } else if (e.key === "Escape") {
                e.preventDefault();
                isCancellingRef.current = true;
                setDraftName(moduleData.name);
                callbacks.onCancelRename();
              }
            }}
            className="nodrag nopan w-full rounded bg-layer-1 px-1.5 py-0.5 text-body-xs-medium text-primary ring-1 ring-label-purple-icon outline-none select-text"
          />
        ) : (
          <div className="truncate text-body-xs-semibold text-primary" title={moduleData.name}>
            {moduleData.name}
          </div>
        )}
      </div>

      <div className="nodrag nopan flex shrink-0 items-center gap-0.5">
        <div
          className={cn(
            "flex items-center gap-0.5 transition-opacity",
            isSelected ? "opacity-100" : "opacity-0 group-hover:opacity-100"
          )}
        >
          <Tooltip label={t("issue.mind_map.open_module")} side="top">
            <button
              type="button"
              aria-label={t("issue.mind_map.open_module")}
              onClick={(e) => {
                e.stopPropagation();
                callbacks.onOpenModule(moduleData.id);
              }}
              className="flex size-5 items-center justify-center rounded text-label-purple-text/80 hover:bg-layer-1/70 hover:text-label-purple-text"
            >
              <NewTabOutline className="size-3.5" />
            </button>
          </Tooltip>

          {canEdit && (
            <>
              <Tooltip label={t("issue.mind_map.delete_node")} side="top">
                <button
                  type="button"
                  aria-label={t("issue.mind_map.delete_node")}
                  onClick={(e) => {
                    e.stopPropagation();
                    callbacks.onRequestDeleteModule(moduleData);
                  }}
                  className="flex size-5 items-center justify-center rounded text-label-purple-text/80 hover:bg-danger-subtle hover:text-danger-primary"
                >
                  <DeleteOutline className="size-3.5" />
                </button>
              </Tooltip>

              <Tooltip label={t("issue.mind_map.add_work_item")} side="top">
                <button
                  type="button"
                  aria-label={t("issue.mind_map.add_work_item")}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                  }}
                  onClick={(e) => {
                    e.stopPropagation();
                    callbacks.onStartAddWorkItem({
                      parentNodeId: treeNode.id,
                      moduleId: moduleData.id,
                      parentIssueId: null,
                    });
                  }}
                  className="flex size-5 items-center justify-center rounded bg-label-purple-icon text-on-color transition-opacity hover:opacity-90"
                >
                  <AddOutline className="size-3.5" />
                </button>
              </Tooltip>
            </>
          )}
        </div>

        {treeNode.totalDescendantCount > 0 && (
          <Tooltip
            label={isCollapsed ? t("issue.mind_map.expand_branch") : t("issue.mind_map.collapse_branch")}
            side="right"
          >
            <button
              type="button"
              aria-label={isCollapsed ? t("issue.mind_map.expand_branch") : t("issue.mind_map.collapse_branch")}
              onClick={(e) => {
                e.stopPropagation();
                callbacks.onToggleCollapse(treeNode.id);
              }}
              className={cn(
                "ml-0.5 flex h-5 min-w-5 items-center justify-center gap-0.5 rounded-full border px-1 text-[10px] font-medium transition-colors",
                isCollapsed
                  ? "border-label-purple-icon bg-label-purple-icon text-on-color"
                  : "border-label-purple-border bg-layer-1/80 text-label-purple-text hover:bg-layer-1"
              )}
            >
              <span>{treeNode.totalDescendantCount}</span>
              <ChevronRightOutline className={cn("size-2.5 transition-transform", !isCollapsed && "rotate-180")} />
            </button>
          </Tooltip>
        )}
      </div>

      <Handle
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
    </div>
  );
}
