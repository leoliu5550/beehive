/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { CalendarOutline, DueDateOutline, StartDateOutline } from "@makeplane/propel/icons";
// plane imports
import type { TStateGroups } from "@plane/types";
import { cn, renderFormattedDate } from "@plane/utils";
// hooks
import { useDueDateStatus } from "@/hooks/use-due-date-status";

type Props = {
  startDate: string | null;
  stateGroup: TStateGroups;
  targetDate: string | null;
};

export function WorkItemPreviewCardDate(props: Props) {
  const { startDate, stateGroup, targetDate } = props;
  // derived values
  const isDateRangeEnabled = Boolean(startDate && targetDate);
  const { className: dueDateClassName, text: dueDateStatus } = useDueDateStatus(targetDate, stateGroup);

  if (!startDate && !targetDate) return null;

  return (
    <div className="h-full rounded-sm px-1 text-caption-sm-regular text-secondary">
      {isDateRangeEnabled ? (
        <div className={cn("flex h-full items-center gap-1", dueDateClassName)}>
          <CalendarOutline className="size-3 shrink-0" />
          <span>
            {renderFormattedDate(startDate)} - {renderFormattedDate(targetDate)}
          </span>
          {dueDateStatus && <span>· {dueDateStatus}</span>}
        </div>
      ) : startDate ? (
        <div className="flex h-full items-center gap-1">
          <StartDateOutline className="size-3 shrink-0" />
          <span>{renderFormattedDate(startDate)}</span>
        </div>
      ) : (
        <div className={cn("flex h-full items-center gap-1", dueDateClassName)}>
          <DueDateOutline className="size-3 shrink-0" />
          <span>{renderFormattedDate(targetDate)}</span>
          {dueDateStatus && <span>· {dueDateStatus}</span>}
        </div>
      )}
    </div>
  );
}
