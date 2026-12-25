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
  groupId: string;
  id: string;
  /** What is selected, for screen readers. */
  label: string;
  selectionHelpers: TSelectionHelper;
};

export const MultipleSelectEntityAction = observer(function MultipleSelectEntityAction(props: Props) {
  const { className, disabled = false, groupId, id, label, selectionHelpers } = props;
  // store hooks
  const { isSelectionActive } = useMultipleSelectStore();
  // derived values
  const isSelected = selectionHelpers.getIsEntitySelected(id);

  if (selectionHelpers.isSelectionDisabled) return null;

  return (
    <span
      className={cn(
        "pointer-events-none inline-flex opacity-0 transition-opacity group-hover/list-block:pointer-events-auto group-hover/list-block:opacity-100 focus-within:pointer-events-auto focus-within:opacity-100",
        { "pointer-events-auto opacity-100": isSelected || isSelectionActive },
        className
      )}
      data-entity-group-id={groupId}
      data-entity-id={id}
    >
      <Checkbox
        checked={isSelected}
        disabled={disabled}
        aria-label={label}
        onClick={(e) => {
          e.stopPropagation();
          selectionHelpers.handleEntityClick(e, id, groupId);
        }}
      />
    </span>
  );
});
