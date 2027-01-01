/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TMindMapTreeNode } from "@plane/utils";
import { cn } from "@plane/utils";

type TShortcutHintItem = {
  keyCap: string;
  label: string;
  accent?: "purple";
};

type TMindMapShortcutBarProps = {
  activeDraftNode: TMindMapTreeNode | null;
  activeSelectedNode: TMindMapTreeNode;
  isDraftUnderProjectRoot: boolean;
  showModules: boolean;
};

export function MindMapShortcutBar({
  activeDraftNode,
  activeSelectedNode,
  isDraftUnderProjectRoot,
  showModules,
}: TMindMapShortcutBarProps) {
  const { t } = useTranslation();

  const hints: TShortcutHintItem[] = [];

  if (activeDraftNode) {
    if (isDraftUnderProjectRoot && showModules) {
      hints.push({ keyCap: "Tab", label: t("issue.mind_map.switch_draft_type_hint") }); // i18n-ignore: keyboard shortcut key name
    }
    hints.push(
      { keyCap: "Enter", label: t("issue.mind_map.hint_confirm") }, // i18n-ignore: keyboard shortcut key name
      { keyCap: "Esc", label: t("issue.mind_map.hint_cancel") } // i18n-ignore: keyboard shortcut key name
    );
  } else if (activeSelectedNode.kind === "project") {
    if (showModules) {
      hints.push({ keyCap: "M", label: t("issue.mind_map.add_module"), accent: "purple" }); // i18n-ignore: keyboard shortcut key name
    }
    hints.push({ keyCap: "Tab", label: t("issue.mind_map.add_work_item") }); // i18n-ignore: keyboard shortcut key name
  } else if (activeSelectedNode.kind === "module") {
    hints.push({ keyCap: "Tab", label: t("issue.mind_map.hint_add_work_item_in_module") }); // i18n-ignore: keyboard shortcut key name
    if (showModules) {
      hints.push({ keyCap: "Enter", label: t("issue.mind_map.hint_add_sibling_module"), accent: "purple" }); // i18n-ignore: keyboard shortcut key name
    }
    hints.push({ keyCap: "F2", label: t("issue.mind_map.shortcut_rename") }); // i18n-ignore: keyboard shortcut key name
  } else {
    hints.push(
      { keyCap: "Tab", label: t("issue.mind_map.add_sub_work_item") }, // i18n-ignore: keyboard shortcut key name
      { keyCap: "Enter", label: t("issue.mind_map.hint_add_sibling_work_item") }, // i18n-ignore: keyboard shortcut key name
      { keyCap: "F2", label: t("issue.mind_map.shortcut_rename") } // i18n-ignore: keyboard shortcut key name
    );
  }

  return (
    <div className="shadow-sm mb-1 flex flex-wrap items-center justify-center gap-2 rounded-full border border-subtle bg-layer-1/95 px-3.5 py-1.5 text-caption-xs-regular text-secondary backdrop-blur-xs">
      {activeDraftNode && (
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
      )}

      {hints.map((item) => (
        <span
          key={`${item.keyCap}-${item.label}`}
          className={cn("inline-flex items-center gap-1", item.accent === "purple" && "text-label-purple-text")}
        >
          <kbd
            className={cn(
              "font-mono rounded border px-1 py-0.5 text-[10px]",
              item.accent === "purple" ? "border-label-purple-border bg-label-purple-bg" : "border-subtle bg-surface-1"
            )}
          >
            {item.keyCap}
          </kbd>
          <span>{item.label}</span>
        </span>
      ))}
    </div>
  );
}
