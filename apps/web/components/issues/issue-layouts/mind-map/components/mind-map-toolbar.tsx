/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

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
import { cn } from "@plane/utils";

type TMindMapToolbarProps = {
  showModules: boolean;
  showShortcuts: boolean;
  showAllDependencies: boolean;
  crossDependencyCount: number;
  onZoomOut: () => void;
  onZoomIn: () => void;
  onFitView: () => void;
  onExpandAll: () => void;
  onCollapseAll: () => void;
  onToggleDependencies: () => void;
  onToggleShortcuts: () => void;
};

export function MindMapToolbar({
  showModules,
  showShortcuts,
  showAllDependencies,
  crossDependencyCount,
  onZoomOut,
  onZoomIn,
  onFitView,
  onExpandAll,
  onCollapseAll,
  onToggleDependencies,
  onToggleShortcuts,
}: TMindMapToolbarProps) {
  const { t } = useTranslation();

  const shortcutItems: { label: string; keyCap: string }[] = [
    { label: t("issue.mind_map.shortcut_add_child"), keyCap: "Tab" }, // i18n-ignore: keyboard shortcut key name
    { label: t("issue.mind_map.shortcut_add_sibling"), keyCap: "Enter" }, // i18n-ignore: keyboard shortcut key name
    ...(showModules
      ? [{ label: t("issue.mind_map.shortcut_add_module"), keyCap: "M" }] // i18n-ignore: keyboard shortcut key name
      : []),
    { label: t("issue.mind_map.shortcut_rename"), keyCap: "F2" }, // i18n-ignore: keyboard shortcut key name
    { label: t("issue.mind_map.shortcut_toggle_collapse"), keyCap: "Space" }, // i18n-ignore: keyboard shortcut key name
    { label: t("issue.mind_map.shortcut_navigate"), keyCap: "↑ ↓ ← →" }, // i18n-ignore: keyboard shortcut arrow glyphs
    { label: t("issue.mind_map.shortcut_delete"), keyCap: "Del" }, // i18n-ignore: keyboard shortcut key name
  ];

  const dependencyTooltip = showAllDependencies
    ? t("issue.mind_map.focus_dependencies_only")
    : t("issue.mind_map.show_all_dependencies");

  return (
    <div className="shadow-sm flex items-center gap-1 rounded-lg border border-subtle bg-layer-1/95 p-1 backdrop-blur-xs">
      <Tooltip label={t("issue.mind_map.zoom_out")} side="top">
        <button
          type="button"
          aria-label={t("issue.mind_map.zoom_out")}
          onClick={onZoomOut}
          className="flex size-7 items-center justify-center rounded-md text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
        >
          <MinusOutline className="size-4" />
        </button>
      </Tooltip>

      <Tooltip label={t("issue.mind_map.zoom_in")} side="top">
        <button
          type="button"
          aria-label={t("issue.mind_map.zoom_in")}
          onClick={onZoomIn}
          className="flex size-7 items-center justify-center rounded-md text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
        >
          <AddOutline className="size-4" />
        </button>
      </Tooltip>

      <Tooltip label={t("issue.mind_map.fit_view")} side="top">
        <button
          type="button"
          aria-label={t("issue.mind_map.fit_view")}
          onClick={onFitView}
          className="flex h-7 items-center justify-center rounded-md px-2 text-caption-sm-medium text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
        >
          {t("issue.mind_map.fit_view")}
        </button>
      </Tooltip>

      <span aria-hidden="true" className="mx-0.5 h-4 w-px bg-layer-3" />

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

      <Tooltip label={dependencyTooltip} side="top">
        <button
          type="button"
          aria-label={dependencyTooltip}
          aria-pressed={showAllDependencies}
          onClick={onToggleDependencies}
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

      <span aria-hidden="true" className="mx-0.5 h-4 w-px bg-layer-3" />

      <div className="relative">
        <Tooltip label={t("issue.mind_map.shortcuts_title")} side="top">
          <button
            type="button"
            aria-label={t("issue.mind_map.shortcuts_title")}
            aria-expanded={showShortcuts}
            onClick={onToggleShortcuts}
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
            <div className="mb-2 text-caption-sm-semibold text-primary">{t("issue.mind_map.shortcuts_title")}</div>
            <dl className="space-y-1.5 text-caption-xs-regular text-secondary">
              {shortcutItems.map((item) => (
                <div key={item.keyCap} className="flex items-center justify-between gap-2">
                  <dt>{item.label}</dt>
                  <dd className="font-mono rounded border border-subtle bg-surface-1 px-1.5 py-0.5 text-[10px]">
                    {item.keyCap}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        )}
      </div>
    </div>
  );
}
