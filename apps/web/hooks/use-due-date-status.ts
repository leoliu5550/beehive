/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TStateGroups } from "@plane/types";
import { getIssueDaysOverdue, getIssueDueDateClassName } from "@plane/utils";

/** How a due date looks and what it says about itself: "Overdue by 3 days" in crimson, so that colour is not all there is. */
export const useDueDateStatus = (
  date: string | null | undefined,
  stateGroup: TStateGroups | undefined
): { className: string; text: string | undefined } => {
  const { t } = useTranslation();
  const days = getIssueDaysOverdue(date, stateGroup);
  const text =
    days === undefined
      ? undefined
      : days === 0
        ? t("issue.due_date_status.today")
        : t("issue.due_date_status.overdue", { count: days });
  return { className: getIssueDueDateClassName(date ?? null, stateGroup), text };
};
