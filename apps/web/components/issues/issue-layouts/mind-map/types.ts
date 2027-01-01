/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IIssueDisplayProperties, IModule, IState, TIssue, TProject } from "@plane/types";
import type { TMindMapTreeNode } from "@plane/utils";

export type TMindMapCallbacks = {
  onSelectNode: (nodeId: string) => void;
  onStartAddModule: (insertAfterNodeId?: string | null) => void;
  onStartAddWorkItem: (params: {
    parentNodeId: string;
    moduleId: string | null;
    parentIssueId: string | null;
    insertAfterNodeId?: string | null;
  }) => void;
  onStartRename: (nodeId: string) => void;
  onCancelRename: () => void;
  onCommitRename: (node: TMindMapTreeNode, nextName: string) => Promise<void>;
  onCommitDraft: (name: string) => Promise<void>;
  onCancelDraft: () => void;
  onToggleDraftKind: () => void;
  onToggleCollapse: (nodeId: string) => void;
  onOpenWorkItemPeek: (issue: TIssue) => void;
  onOpenModule: (moduleId: string) => void;
  onRequestDeleteIssue: (issue: TIssue) => void;
  onRequestDeleteModule: (moduleData: IModule) => void;
};

export type TProjectRootNodeData = {
  treeNode: TMindMapTreeNode;
  project: TProject;
  showModules: boolean;
  canEdit: boolean;
  isSelected: boolean;
  isDropTarget: boolean;
  totalWorkItemCount: number;
  moduleCount: number;
  callbacks: TMindMapCallbacks;
};

export type TModuleNodeData = {
  treeNode: TMindMapTreeNode;
  moduleData: IModule;
  canEdit: boolean;
  isSelected: boolean;
  isEditing: boolean;
  isCollapsed: boolean;
  isDropTarget: boolean;
  callbacks: TMindMapCallbacks;
};

export type TWorkItemNodeData = {
  treeNode: TMindMapTreeNode;
  issue: TIssue;
  state: IState | undefined;
  projectIdentifier: string;
  displayProperties: IIssueDisplayProperties | undefined;
  canEdit: boolean;
  isSelected: boolean;
  isEditing: boolean;
  isCollapsed: boolean;
  isDropTarget: boolean;
  isInvalidDropTarget: boolean;
  callbacks: TMindMapCallbacks;
};

export type TDraftNodeData = {
  treeNode: TMindMapTreeNode;
  draftKind: "module" | "work_item";
  isSubWorkItem: boolean;
  canToggleKind: boolean;
  isSubmitting: boolean;
  callbacks: TMindMapCallbacks;
};
