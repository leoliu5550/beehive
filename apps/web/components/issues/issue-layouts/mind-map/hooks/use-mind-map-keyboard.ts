/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import type { IModule, TIssue } from "@plane/types";
import type { TMindMapDirection, TMindMapLayoutResult, TMindMapTreeNode } from "@plane/utils";
import { findNextMindMapNode } from "@plane/utils";
import type { TMindMapCallbacks } from "../types";

const INTERACTIVE_EDITABLE_SELECTOR =
  'input, textarea, select, [contenteditable="true"], .ProseMirror, [role="textbox"], [role="searchbox"], [role="combobox"], [role="listbox"], [role="menu"], [role="menuitem"]';

const OVERLAY_DIALOG_SELECTOR = '[role="dialog"], [role="alertdialog"]';

function isInteractiveInputTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  const tag = target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
  return Boolean(target.closest(INTERACTIVE_EDITABLE_SELECTOR));
}

export type TUseMindMapKeyboardParams = {
  containerRef: React.RefObject<HTMLDivElement | null>;
  layout: TMindMapLayoutResult;
  selectedNodeId: string | null;
  activeDraftNode: TMindMapTreeNode | null;
  editingNodeId: string | null;
  openEdgeMenuId: string | null;
  isPeekOpen: boolean;
  canEdit: boolean;
  showModules: boolean;
  issuesMap: Record<string, TIssue>;
  moduleMap: Record<string, IModule>;
  callbacks: TMindMapCallbacks;
  onCloseEdgeMenu: () => void;
  onCloseShortcuts: () => void;
};

/**
 * Manages Mind Map keyboard navigation and shortcuts while isolating
 * IssuePeekOverview, modals, dropdown menus, and controls outside the canvas.
 */
export function useMindMapKeyboard(params: TUseMindMapKeyboardParams) {
  const {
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
    onCloseEdgeMenu,
    onCloseShortcuts,
  } = params;

  useEffect(() => {
    const handleWindowKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing) return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;

      // Never intercept keys while IssuePeekOverview or any modal/dialog is open
      if (isPeekOpen || document.querySelector(OVERLAY_DIALOG_SELECTOR)) return;

      const stop = () => {
        event.preventDefault();
        event.stopPropagation();
        event.stopImmediatePropagation();
      };

      // Escape cancels open edge menu, active draft, inline rename, or shortcut popover
      if (event.key === "Escape") {
        if (openEdgeMenuId) {
          stop();
          onCloseEdgeMenu();
          return;
        }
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
        onCloseShortcuts();
        return;
      }

      if (isInteractiveInputTarget(event.target)) return;

      // Do not hijack any keys when focus is inside a control outside the Mind Map canvas
      // (e.g. sidebar, header, menus, or popovers)
      const target = event.target instanceof HTMLElement ? event.target : null;
      const isOutsideCanvas =
        Boolean(target) &&
        Boolean(containerRef.current) &&
        !containerRef.current!.contains(target) &&
        target !== document.body &&
        target !== document.documentElement;
      if (isOutsideCanvas) return;

      // Fallback cleanly to root if the previously selected node was deleted or collapsed
      const activeTreeNode = (selectedNodeId ? layout.treeNodeMap.get(selectedNodeId) : undefined) ?? layout.root;
      const activeId = activeTreeNode.id;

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
        } else if (activeTreeNode.kind === "module" && showModules) {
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
    isPeekOpen,
    containerRef,
    selectedNodeId,
    layout,
    canEdit,
    showModules,
    issuesMap,
    moduleMap,
    callbacks,
    onCloseEdgeMenu,
    onCloseShortcuts,
  ]);
}
