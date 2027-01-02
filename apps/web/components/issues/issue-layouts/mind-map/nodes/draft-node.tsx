/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { Handle, Position } from "@xyflow/react";
import type { Node, NodeProps } from "@xyflow/react";
import { CloseOutline, ModuleOutline, TickOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { useTranslation } from "@plane/i18n";
import { Spinner } from "@plane/blocks/spinner";
import { cn, isImeKeyEvent } from "@plane/utils";
import type { TDraftNodeData } from "../types";

export type TDraftFlowNode = Node<TDraftNodeData, "draft">;

export function DraftNode({ data }: NodeProps<TDraftFlowNode>) {
  const { draftKind, isSubWorkItem, canToggleKind, isSubmitting, callbacks } = data;
  const { t } = useTranslation();

  const [value, setValue] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const handledRef = useRef(false);
  const isTogglingRef = useRef(false);

  useEffect(() => {
    handledRef.current = false;
    const timer = requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
    return () => cancelAnimationFrame(timer);
  }, []);

  const submit = async () => {
    if (handledRef.current || isSubmitting || isTogglingRef.current) return;
    const trimmed = value.trim();
    if (!trimmed) {
      handledRef.current = true;
      callbacks.onCancelDraft();
      return;
    }
    handledRef.current = true;
    await callbacks.onCommitDraft(trimmed);
  };

  const cancel = () => {
    if (handledRef.current || isSubmitting) return;
    handledRef.current = true;
    callbacks.onCancelDraft();
  };

  const handleToggleKind = () => {
    if (!canToggleKind || isSubmitting) return;
    isTogglingRef.current = true;
    callbacks.onToggleDraftKind();
    requestAnimationFrame(() => {
      isTogglingRef.current = false;
      inputRef.current?.focus();
    });
  };

  const isModule = draftKind === "module";
  const hasText = value.trim().length > 0;
  const placeholder = isModule ? t("issue.mind_map.module_placeholder") : t("issue.mind_map.work_item_placeholder");
  const badgeLabel = isModule
    ? t("issue.mind_map.badge_module")
    : isSubWorkItem
      ? t("issue.mind_map.badge_sub_work_item")
      : t("issue.mind_map.badge_work_item");

  return (
    <div
      className={cn(
        "nodrag nopan shadow-sm flex h-[72px] w-[268px] flex-col justify-center gap-1.5 rounded-lg border-2 border-dashed px-3 py-2 transition-colors",
        isModule ? "border-label-purple-icon bg-label-purple-bg" : "border-accent-strong bg-layer-1"
      )}
    >
      {/* Clear type header (+ clickable switcher when under Project root) + explicit cancel button */}
      <div className="flex items-center justify-between gap-1.5">
        {canToggleKind ? (
          <div className="inline-flex items-center rounded-md border border-subtle bg-surface-1 p-0.5 text-[10px] font-semibold">
            <button
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => {
                if (!isModule) handleToggleKind();
              }}
              className={cn(
                "inline-flex items-center gap-1 rounded px-1.5 py-0.5 transition-colors",
                isModule ? "bg-label-purple-icon text-on-color" : "text-tertiary hover:text-primary"
              )}
            >
              <ModuleOutline className="size-2.5" />
              <span>{t("issue.mind_map.badge_module")}</span>
            </button>
            <button
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => {
                if (isModule) handleToggleKind();
              }}
              className={cn(
                "inline-flex items-center gap-1 rounded px-1.5 py-0.5 transition-colors",
                !isModule ? "bg-accent-primary text-on-color" : "text-tertiary hover:text-primary"
              )}
            >
              <WorkItemsOutline className="size-2.5" />
              <span>{t("issue.mind_map.badge_work_item")}</span>
            </button>
          </div>
        ) : (
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-semibold",
              isModule ? "bg-label-purple-icon text-on-color" : "bg-accent-primary/15 text-accent-primary"
            )}
          >
            {isModule ? <ModuleOutline className="size-2.5" /> : <WorkItemsOutline className="size-2.5" />}
            <span>{badgeLabel}</span>
          </span>
        )}

        <div className="flex items-center gap-1">
          {canToggleKind && (
            <span className="text-[10px] text-tertiary">
              {/* i18n-ignore: keyboard shortcut key name */}
              Tab
            </span>
          )}
          <Tooltip label={t("issue.mind_map.hint_cancel")} side="top">
            <button
              type="button"
              aria-label={t("issue.mind_map.hint_cancel")}
              disabled={isSubmitting}
              onMouseDown={(e) => e.preventDefault()}
              onClick={(e) => {
                e.stopPropagation();
                cancel();
              }}
              className="flex size-5 items-center justify-center rounded text-tertiary transition-colors hover:bg-layer-2 hover:text-primary"
            >
              <CloseOutline className="size-3.5" />
            </button>
          </Tooltip>
        </div>
      </div>

      {/* Title input + confirm button */}
      <div className="flex items-center gap-1.5">
        {isSubmitting && <Spinner className="size-3.5 shrink-0" />}
        <input
          ref={inputRef}
          type="text"
          value={value}
          disabled={isSubmitting}
          placeholder={placeholder}
          onChange={(e) => setValue(e.target.value)}
          onBlur={() => {
            if (!isTogglingRef.current && value.trim() === "") {
              cancel();
            }
          }}
          onKeyDown={(e) => {
            e.stopPropagation();
            if (isImeKeyEvent(e.nativeEvent)) return;
            if (e.key === "Tab") {
              e.preventDefault();
              if (canToggleKind) handleToggleKind();
            } else if (e.key === "Enter") {
              e.preventDefault();
              void submit();
            } else if (e.key === "Escape") {
              e.preventDefault();
              cancel();
            }
          }}
          className="min-w-0 flex-1 bg-transparent text-body-xs-medium text-primary select-text placeholder:text-placeholder focus:outline-none"
        />
        {hasText && !isSubmitting && (
          <Tooltip label={t("issue.mind_map.hint_confirm")} side="right">
            <button
              type="button"
              aria-label={t("issue.mind_map.hint_confirm")}
              onMouseDown={(e) => e.preventDefault()}
              onClick={(e) => {
                e.stopPropagation();
                void submit();
              }}
              className={cn(
                "flex size-5 shrink-0 items-center justify-center rounded text-on-color transition-opacity hover:opacity-90",
                isModule ? "bg-label-purple-icon" : "bg-accent-primary"
              )}
            >
              <TickOutline className="size-3.5" />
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
    </div>
  );
}
