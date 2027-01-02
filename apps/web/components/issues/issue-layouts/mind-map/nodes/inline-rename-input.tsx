/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { cn, isImeKeyEvent } from "@plane/utils";

type TInlineRenameInputProps = {
  initialValue: string;
  placeholder: string;
  className?: string;
  onCommit: (nextValue: string) => Promise<void> | void;
  onCancel: () => void;
};

/**
 * Shared inline rename input with IME safety and double-submit protection
 * (prevents Enter + unmount blur from firing duplicate PATCH calls).
 */
export function InlineRenameInput({
  initialValue,
  placeholder,
  className,
  onCommit,
  onCancel,
}: TInlineRenameInputProps) {
  const [draftName, setDraftName] = useState(initialValue);
  const inputRef = useRef<HTMLInputElement>(null);
  const settledRef = useRef(false);

  useEffect(() => {
    settledRef.current = false;
    setDraftName(initialValue);
    const frame = requestAnimationFrame(() => {
      inputRef.current?.focus();
      inputRef.current?.select();
    });
    return () => cancelAnimationFrame(frame);
  }, [initialValue]);

  const handleCommit = async () => {
    if (settledRef.current) return;
    settledRef.current = true;
    const trimmed = draftName.trim();
    if (!trimmed || trimmed === initialValue) {
      onCancel();
      return;
    }
    await onCommit(trimmed);
  };

  const handleCancel = () => {
    if (settledRef.current) return;
    settledRef.current = true;
    setDraftName(initialValue);
    onCancel();
  };

  return (
    <input
      ref={inputRef}
      type="text"
      value={draftName}
      placeholder={placeholder}
      onChange={(e) => setDraftName(e.target.value)}
      onBlur={() => {
        void handleCommit();
      }}
      onKeyDown={(e) => {
        e.stopPropagation();
        if (isImeKeyEvent(e.nativeEvent)) return;
        if (e.key === "Enter") {
          e.preventDefault();
          void handleCommit();
        } else if (e.key === "Escape") {
          e.preventDefault();
          handleCancel();
        }
      }}
      className={cn(
        "nodrag nopan w-full rounded px-1.5 py-0.5 text-body-xs-medium text-primary ring-1 outline-none select-text",
        className
      )}
    />
  );
}
