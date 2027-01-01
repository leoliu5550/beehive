/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EIssuesStoreType } from "@plane/types";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { BaseMindMapRoot } from "@/components/issues/issue-layouts/mind-map";
import { IssuePeekOverview } from "@/components/issues/peek-overview";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { IssuesStoreContext } from "@/hooks/use-issue-layout-store";
// local imports
import type { Route } from "./+types/page";

function ProjectMindMapPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const { t } = useTranslation();
  const { allowPermissions } = useUserPermissions();
  const { getProjectById } = useProject();
  const { issuesFilter } = useIssues(EIssuesStoreType.PROJECT);

  const projectName = getProjectById(projectId)?.name;
  const canView = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER, EUserPermissions.GUEST],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );

  useSWR(
    canView && workspaceSlug && projectId ? `PROJECT_MIND_MAP_FILTERS_${workspaceSlug}_${projectId}` : null,
    async () => {
      if (workspaceSlug && projectId) {
        await issuesFilter?.fetchFilters(workspaceSlug, projectId);
      }
    },
    { revalidateIfStale: false, revalidateOnFocus: false }
  );

  if (!canView) return <NotAuthorizedView className="h-auto" />;

  return (
    <>
      <PageHead title={projectName ? `${projectName} - ${t("sidebar.mind_map")}` : undefined} />
      <IssuesStoreContext.Provider value={EIssuesStoreType.PROJECT}>
        <div className="relative flex h-full w-full flex-col overflow-hidden bg-surface-1">
          <BaseMindMapRoot key={projectId} />
          <IssuePeekOverview />
        </div>
      </IssuesStoreContext.Provider>
    </>
  );
}

export default observer(ProjectMindMapPage);
