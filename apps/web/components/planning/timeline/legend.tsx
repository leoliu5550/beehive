/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { WorkItemsOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";

/** Tells bookings from work items, and how both count together. */
export function TimelineLegend() {
  // plane hooks
  const { t } = useTranslation();

  return (
    <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-b border-subtle px-page-x py-2 text-body-xs-regular text-secondary">
      <span className="flex items-center gap-1.5">
        <span className="h-4 w-6 rounded-sm border border-accent-subtle bg-accent-subtle" aria-hidden />
        {t("planning.work_items.booking")}
      </span>
      <span className="flex items-center gap-1.5">
        <span
          className="flex h-4 w-6 items-center justify-center rounded-sm border border-l-4 border-strong bg-surface-1"
          aria-hidden
        >
          <Icon icon={WorkItemsOutline} tint="secondary" />
        </span>
        {t("planning.work_items.item")}
      </span>
      <span className="text-tertiary">{t("planning.work_items.larger_counts")}</span>
    </div>
  );
}
