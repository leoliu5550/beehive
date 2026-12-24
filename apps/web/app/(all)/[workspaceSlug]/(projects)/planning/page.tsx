/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { PlanningOverviewRoot } from "@/components/planning/overview/root";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import type { Route } from "./+types/page";

function PlanningOverviewPage({ params }: Route.ComponentProps) {
  // router
  const { workspaceSlug } = params;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentWorkspace } = useWorkspace();
  // derived values
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace.name} - ${t("sidebar.team_overview")}` : undefined;

  if (!isAdmin) return workspaceUserInfo ? <NotAuthorizedView className="h-auto" /> : null;

  return (
    <>
      <PageHead title={pageTitle} />
      <PlanningOverviewRoot workspaceSlug={workspaceSlug} />
    </>
  );
}

export default observer(PlanningOverviewPage);
