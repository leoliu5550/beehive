/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { Handle, Position } from "@xyflow/react";
import type { Node, NodeProps } from "@xyflow/react";
import { AddOutline, ChevronRightOutline, DeleteOutline, LinkOutline, SidePeekOutline } from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { PriorityIcon, StateGroupIcon } from "@plane/blocks/icons";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { IssueBlockedBadge } from "@/components/issues/dependency-badge";
import type { TWorkItemNodeData } from "../types";

export type TWorkItemFlowNode = Node<TWorkItemNodeData, "work_item">;

export function WorkItemNode({ data }: NodeProps<TWorkItemFlowNode>) {
  const {
    treeNode,
    issue,
    state,
    projectIdentifier,
    displayProperties,
    canEdit,
    isSelected,
    isEditing,
    isCollapsed,
    isDropTarget,
    isInvalidDropTarget,
    callbacks,
  } = data;
  const { t } = useTranslation();

  const [draftName, setDraftName] = useState(issue.name);
  const inputRef = useRef<HTMLInputElement>(null);
  const isCancellingRef = useRef(false);

  useEffect(() => {
    setDraftName(issue.name);
  }, [issue.name]);

  useEffect(() => {
    if (isEditing) {
      isCancellingRef.current = false;
      setDraftName(issue.name);
      requestAnimationFrame(() => {
        inputRef.current?.focus();
        inputRef.current?.select();
      });
    }
  }, [isEditing, issue.name]);

  const handleCommit = async () => {
    if (isCancellingRef.current) return;
    const trimmed = draftName.trim();
    if (!trimmed || trimmed === issue.name) {
      callbacks.onCancelRename();
      return;
    }
    await callbacks.onCommitRename(treeNode, trimmed);
  };

  const showKey = displayProperties?.key !== false;
  const showState = displayProperties?.state !== false;
  const showPriority = displayProperties?.priority !== false;
  const showAssignee = displayProperties?.assignee !== false;
  const showSubCount = displayProperties?.sub_issue_count !== false;

  const issueKey = projectIdentifier && issue.sequence_id ? `${projectIdentifier}-${issue.sequence_id}` : "";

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
        "group shadow-xs relative flex h-16 w-[260px] flex-col justify-center gap-1 rounded-lg border px-3 py-2 transition-all",
        "bg-layer-1 text-primary",
        isInvalidDropTarget
          ? "border-danger-strong bg-danger-subtle/30"
          : isDropTarget
            ? "ring-accent-primary/30 border-accent-strong bg-accent-primary/10 ring-2"
            : isSelected
              ? "ring-accent-primary/20 border-accent-strong ring-2"
              : "border-subtle hover:border-strong"
      )}
    >
      {isDropTarget && (
        <div className="shadow-sm pointer-events-none absolute -top-6 right-1 z-20 rounded-full border border-accent-subtle bg-layer-1 px-2 py-0.5 text-[10px] font-medium whitespace-nowrap text-accent-primary">
          {t("issue.mind_map.drop_sub_item_hint")}
        </div>
      )}
      {/* Top row: state + title + actions */}
      <div className="flex items-center gap-1.5">
        {showState && state && (
          <span className="shrink-0" title={state.name}>
            <StateGroupIcon stateGroup={state.group} color={state.color} size="sm" />
          </span>
        )}

        <div className="min-w-0 flex-1">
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
                  setDraftName(issue.name);
                  callbacks.onCancelRename();
                }
              }}
              className="nodrag nopan w-full rounded bg-surface-1 px-1.5 py-0.5 text-body-xs-medium text-primary ring-1 ring-accent-strong outline-none select-text"
            />
          ) : (
            <div className="truncate text-body-xs-medium text-primary" title={issue.name}>
              {issue.name}
            </div>
          )}
        </div>

        <div
          className={cn(
            "nodrag nopan flex shrink-0 items-center gap-0.5 transition-opacity",
            isSelected ? "opacity-100" : "opacity-0 group-hover:opacity-100"
          )}
        >
          <Tooltip label={t("issue.mind_map.open_details")} side="top">
            <button
              type="button"
              aria-label={t("issue.mind_map.open_details")}
              onClick={(e) => {
                e.stopPropagation();
                callbacks.onOpenWorkItemPeek(issue);
              }}
              className="flex size-5 items-center justify-center rounded text-tertiary hover:bg-layer-2 hover:text-primary"
            >
              <SidePeekOutline className="size-3.5" />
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
                    callbacks.onRequestDeleteIssue(issue);
                  }}
                  className="flex size-5 items-center justify-center rounded text-tertiary hover:bg-danger-subtle hover:text-danger-primary"
                >
                  <DeleteOutline className="size-3.5" />
                </button>
              </Tooltip>

              <Tooltip label={t("issue.mind_map.add_sub_work_item")} side="top">
                <button
                  type="button"
                  aria-label={t("issue.mind_map.add_sub_work_item")}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                  }}
                  onClick={(e) => {
                    e.stopPropagation();
                    callbacks.onStartAddWorkItem({
                      parentNodeId: treeNode.id,
                      moduleId: treeNode.moduleId,
                      parentIssueId: issue.id,
                    });
                  }}
                  className="flex size-5 items-center justify-center rounded bg-accent-primary/15 text-accent-primary hover:bg-accent-primary hover:text-on-color"
                >
                  <AddOutline className="size-3.5" />
                </button>
              </Tooltip>
            </>
          )}
        </div>
      </div>

      {/* Bottom meta row: key, priority, multi-module indicator, assignees, collapse pill */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5 text-[11px] text-tertiary">
          {showKey && issueKey && <span className="font-mono">{issueKey}</span>}
          {showPriority && issue.priority && issue.priority !== "none" && (
            <PriorityIcon priority={issue.priority} className="size-3 shrink-0" />
          )}
          <IssueBlockedBadge issue={issue} compact />
          {treeNode.multiModuleCount > 1 && (
            <Tooltip
              label={t("issue.mind_map.multi_module_tooltip", { count: treeNode.multiModuleCount })}
              side="bottom"
            >
              <span className="inline-flex items-center gap-0.5 rounded bg-surface-2 px-1 py-0.5 text-[10px] text-secondary">
                <LinkOutline className="size-2.5" />
                <span>{treeNode.multiModuleCount}</span>
              </span>
            </Tooltip>
          )}
        </div>

        <div className="nodrag nopan flex shrink-0 items-center gap-1.5">
          {showAssignee && issue.assignee_ids && issue.assignee_ids.length > 0 && (
            <ButtonAvatars showTooltip={false} userIds={issue.assignee_ids} size="xs" max={2} />
          )}

          {showSubCount && treeNode.totalDescendantCount > 0 && (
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
                  "flex h-4 min-w-4 items-center justify-center gap-0.5 rounded-full border px-1 text-[10px] font-medium transition-colors",
                  isCollapsed
                    ? "border-accent-strong bg-accent-primary/15 text-accent-primary"
                    : "border-subtle bg-surface-1 text-tertiary hover:border-strong hover:text-primary"
                )}
              >
                <span>{treeNode.totalDescendantCount}</span>
                <ChevronRightOutline className={cn("size-2.5 transition-transform", !isCollapsed && "rotate-180")} />
              </button>
            </Tooltip>
          )}
        </div>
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
      {/* Dedicated handles for non-crossing dependency arrows */}
      <Handle
        id="dep-top-source"
        type="source"
        position={Position.Top}
        className="!h-1 !w-1 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
      <Handle
        id="dep-top-target"
        type="target"
        position={Position.Top}
        className="!h-1 !w-1 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
      <Handle
        id="dep-bottom-source"
        type="source"
        position={Position.Bottom}
        className="!h-1 !w-1 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
      <Handle
        id="dep-bottom-target"
        type="target"
        position={Position.Bottom}
        className="!h-1 !w-1 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
      <Handle
        id="dep-right-source"
        type="source"
        position={Position.Right}
        className="!h-1 !w-1 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
      <Handle
        id="dep-right-target"
        type="target"
        position={Position.Right}
        className="!h-1 !w-1 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
    </div>
  );
}
