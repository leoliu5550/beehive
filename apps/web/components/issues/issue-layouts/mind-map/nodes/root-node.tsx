/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { Handle, Position } from "@xyflow/react";
import type { Node, NodeProps } from "@xyflow/react";
import { AddOutline, ModuleOutline, ProjectsOutline } from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
import type { TProjectRootNodeData } from "../types";

export type TProjectRootFlowNode = Node<TProjectRootNodeData, "project">;

export const ProjectRootNode = observer(function ProjectRootNode({ data }: NodeProps<TProjectRootFlowNode>) {
  const { treeNode, project, showModules, canEdit, isSelected, isDropTarget, totalWorkItemCount, callbacks } = data;
  const { t } = useTranslation();

  return (
    <div
      role="treeitem"
      aria-selected={isSelected}
      tabIndex={-1}
      onClick={() => callbacks.onSelectNode(treeNode.id)}
      onKeyDown={(e) => {
        if (e.target !== e.currentTarget) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          callbacks.onSelectNode(treeNode.id);
        }
      }}
      className={cn(
        "group shadow-sm relative flex h-14 w-[224px] items-center justify-between gap-2 rounded-xl border-2 px-3.5 transition-all",
        "bg-layer-1 text-primary",
        isDropTarget
          ? "ring-accent-primary/30 border-accent-strong bg-accent-primary/10 ring-2"
          : isSelected
            ? "ring-accent-primary/20 border-accent-strong ring-2"
            : "border-strong hover:border-accent-subtle"
      )}
    >
      <div className="flex min-w-0 flex-1 items-center gap-2.5">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-accent-primary/15 text-accent-primary">
          <ProjectsOutline className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-body-sm-semibold text-primary" title={project.name}>
            {project.name}
          </div>
          <div className="flex items-center gap-1.5 text-caption-xs-regular text-tertiary">
            <span>{project.identifier}</span>
            <span>·</span>
            <span>{totalWorkItemCount}</span>
          </div>
        </div>
      </div>

      {canEdit && (
        <div className="nodrag nopan flex shrink-0 items-center gap-1">
          {showModules && (
            <Tooltip label={t("issue.mind_map.add_module")} side="top">
              <button
                type="button"
                aria-label={t("issue.mind_map.add_module")}
                onMouseDown={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                }}
                onClick={(e) => {
                  e.stopPropagation();
                  callbacks.onStartAddModule();
                }}
                className="flex size-6 items-center justify-center rounded-md border border-label-purple-border bg-label-purple-bg text-label-purple-text transition-opacity hover:opacity-85"
              >
                <ModuleOutline className="size-3.5" />
              </button>
            </Tooltip>
          )}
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
                  moduleId: null,
                  parentIssueId: null,
                });
              }}
              className="flex size-6 items-center justify-center rounded-md bg-accent-primary text-on-color transition-opacity hover:opacity-90"
            >
              <AddOutline className="size-3.5" />
            </button>
          </Tooltip>
        </div>
      )}

      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-0 !bg-transparent !opacity-0"
        isConnectable={false}
      />
    </div>
  );
});
