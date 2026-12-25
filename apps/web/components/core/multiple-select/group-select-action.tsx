/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { Checkbox } from "@makeplane/propel/components/checkbox";
import { cn } from "@plane/utils";
// hooks
import { useMultipleSelectStore } from "@/hooks/store/use-multiple-select-store";
import type { TSelectionHelper } from "@/hooks/use-multiple-select";

type Props = {
  className?: string;
  disabled?: boolean;
  groupID: string;
  /** What is selected, for screen readers. */
  label: string;
  selectionHelpers: TSelectionHelper;
};

export const MultipleSelectGroupAction = observer(function MultipleSelectGroupAction(props: Props) {
  const { className, disabled = false, groupID, label, selectionHelpers } = props;
  // store hooks
  const { isSelectionActive } = useMultipleSelectStore();
  // derived values
  const groupSelectionStatus = selectionHelpers.isGroupSelected(groupID);

  if (selectionHelpers.isSelectionDisabled) return null;

  return (
    <span
      className={cn(
        "pointer-events-none inline-flex size-3.5 opacity-0 group-focus-within/list-header:pointer-events-auto group-focus-within/list-header:opacity-100 group-hover/list-header:pointer-events-auto group-hover/list-header:opacity-100",
        { "pointer-events-auto opacity-100": groupSelectionStatus !== "empty" || isSelectionActive },
        className
      )}
    >
      <Checkbox
        checked={groupSelectionStatus === "complete"}
        indeterminate={groupSelectionStatus === "partial"}
        disabled={disabled}
        aria-label={label}
        onCheckedChange={() => selectionHelpers.handleGroupClick(groupID)}
      />
    </span>
  );
});
