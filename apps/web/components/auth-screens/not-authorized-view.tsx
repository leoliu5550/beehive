/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React from "react";
import { observer } from "mobx-react";
// plane imports
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// layouts
import DefaultLayout from "@/layouts/default-layout";

type Props = {
  actionButton?: React.ReactNode;
  /** @deprecated Every section now shares the same no-access illustration; kept so callers need no change. */
  section?: "settings" | "general";
  /** @deprecated Every section now shares the same no-access illustration; kept so callers need no change. */
  isProjectView?: boolean;
  className?: string;
};

export const NotAuthorizedView = observer(function NotAuthorizedView(props: Props) {
  const { actionButton, className } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <DefaultLayout className={cn("bg-surface-1", className)}>
      <EmptyStateDetailed
        align="center"
        assetKey="no-access"
        assetClassName="size-40"
        title={t("you_do_not_have_the_permission_to_access_this_page")}
        customButton={actionButton}
      />
    </DefaultLayout>
  );
});
