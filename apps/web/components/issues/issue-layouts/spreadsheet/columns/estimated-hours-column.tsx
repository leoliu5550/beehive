/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import type { TIssue } from "@plane/types";
// components
import { EstimatedHoursSelect } from "@/components/issues/hours/estimated-hours-select";

type Props = {
  issue: TIssue;
  onClose: () => void;
  onChange: (issue: TIssue, data: Partial<TIssue>, updates: any) => void;
  disabled: boolean;
};

export const SpreadsheetEstimatedHoursColumn = observer(function SpreadsheetEstimatedHoursColumn(props: Props) {
  const { issue, onChange, disabled, onClose } = props;

  return (
    <div className="h-11 border-b-[0.5px] border-subtle">
      <EstimatedHoursSelect
        value={issue.estimated_hours}
        onChange={(hours) =>
          onChange(issue, { estimated_hours: hours }, { changed_property: "estimated_hours", change_details: hours })
        }
        disabled={disabled}
        // `.clickable` is what the table's keyboard navigation clicks on Enter / Space in a focused cell.
        className="clickable h-full w-full"
        onClose={onClose}
        variant="table-cell"
        showTooltip={false}
      />
    </div>
  );
});
