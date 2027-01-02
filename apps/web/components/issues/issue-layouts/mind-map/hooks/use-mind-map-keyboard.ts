/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef } from "react";
import type { IModule, TIssue } from "@plane/types";
import type { TMindMapDirection, TMindMapLayoutResult, TMindMapTreeNode } from "@plane/utils";
import {
  findNextMindMapNode,
  getMindMapSiblingParentIssueId,
  getVisibleMindMapNode,
  isImeKeyEvent,
} from "@plane/utils";
import { KEY_SEQUENCE_TIMEOUT_MS } from "@/components/power-k/core/shortcut-handler";
import { usePowerK } from "@/hooks/store/use-power-k";
import type { TMindMapCallbacks } from "../types";

const INTERACTIVE_EDITABLE_SELECTOR =
  'input, textarea, select, [contenteditable="true"], .ProseMirror, [role="textbox"], [role="searchbox"], [role="combobox"], [role="listbox"], [role="menu"], [role="menuitem"]';

/** Controls that Enter, Space and Tab belong to while they have the focus */
export const FOCUSABLE_CONTROL_SELECTOR = 'button, a[href], [role="button"]';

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
  const { commandRegistry } = usePowerK();
  // The last plain key, as it may have started an app-wide sequence such as "g", then "m"
  const lastKeyRef = useRef<{ key: string; time: number } | null>(null);

  useEffect(() => {
    const isKeySequencePending = (previous: { key: string; time: number } | null) =>
      previous !== null &&
      performance.now() - previous.time < KEY_SEQUENCE_TIMEOUT_MS &&
      commandRegistry.getAllCommands().some((command) => command.keySequence?.toLowerCase().startsWith(previous.key));

    const handleWindowKeyDown = (event: KeyboardEvent) => {
      // Like the app-wide shortcuts, a repeated key neither starts nor ends a sequence
      const previousKey = lastKeyRef.current;
      if (!event.repeat) {
        const isPlainCharacter =
          event.key.length === 1 && !event.metaKey && !event.ctrlKey && !event.altKey && !event.shiftKey;
        lastKeyRef.current =
          isPlainCharacter && !isImeKeyEvent(event) && !isInteractiveInputTarget(event.target)
            ? { key: event.key.toLowerCase(), time: performance.now() }
            : null;
      }

      if (isImeKeyEvent(event)) return;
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

      // A focused button or link in the canvas (toolbar, load more, card actions, edge badge) keeps its own keys
      if (
        (event.key === "Enter" || event.key === " " || event.key === "Tab") &&
        target?.closest(FOCUSABLE_CONTROL_SELECTOR)
      )
        return;

      // The selected node may be deleted, or hidden in a collapsed branch: act on what is highlighted instead
      const activeTreeNode = getVisibleMindMapNode(selectedNodeId, layout);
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
        if (!event.shiftKey && isKeySequencePending(previousKey)) return;
        stop();
        callbacks.onStartAddModule(activeTreeNode.kind === "module" ? activeTreeNode.id : null);
        return;
      }

      if (event.key === "Tab") {
        if (event.shiftKey) {
          // Elsewhere Shift+Tab moves the focus back, out of the canvas
          if (activeTreeNode.kind === "project" && showModules) {
            stop();
            callbacks.onStartAddModule();
          }
          return;
        }
        stop();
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
            parentIssueId: getMindMapSiblingParentIssueId(activeTreeNode, layout),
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
    commandRegistry,
  ]);
}
