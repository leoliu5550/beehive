/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane package imports
import { useTranslation } from "@plane/i18n";
import { Tabs, TabsList, TabsPanel } from "@makeplane/propel/components/tabs";
// components
import AnalyticsFilterActions from "@/components/analytics/analytics-filter-actions";
import { PageHead } from "@/components/core/page-title";
import { UnderlineTabLink } from "@/components/navigation/underline-tab-link";
import { NoJoinedProjectsEmptyState, useIsInNoProject } from "@/components/project/no-joined-projects";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useAnalyticsTabs } from "@/components/analytics/use-analytics-tabs";
import type { Route } from "./+types/page";

function AnalyticsPage({ params }: Route.ComponentProps) {
  const { tabId } = params;

  // plane imports
  const { t } = useTranslation();

  // store hooks
  const { workspaceProjectIds } = useProject();
  // hooks
  const isInNoProject = useIsInNoProject();
  const { currentWorkspace } = useWorkspace();

  const pageTitle = currentWorkspace?.name
    ? t(`workspace_analytics.page_label`, { workspace: currentWorkspace?.name })
    : undefined;

  const workspaceSlug = params.workspaceSlug;
  const ANALYTICS_TABS = useAnalyticsTabs(workspaceSlug.toString());

  // the route owns the selected tab; each tab is a link to its route
  const selectedTab = tabId || ANALYTICS_TABS[0]?.key;

  return (
    <>
      <PageHead title={pageTitle} />
      {workspaceProjectIds && (
        <>
          {!isInNoProject ? (
            <div className="flex h-full overflow-hidden">
              <Tabs variant="underline" layout="fill" value={selectedTab}>
                <div className="flex h-full w-full flex-col">
                  <div className="flex w-full items-center justify-between gap-4 overflow-hidden border-b border-subtle-1 bg-surface-1 px-page-x py-2">
                    {/* pulls the underline onto the header's bottom border */}
                    <div className="-mb-2">
                      <TabsList>
                        {ANALYTICS_TABS.map((tab) => (
                          <UnderlineTabLink
                            key={tab.key}
                            value={tab.key}
                            disabled={tab.isDisabled}
                            label={tab.label}
                            to={`/${workspaceSlug}/analytics/${tab.key}`}
                          />
                        ))}
                      </TabsList>
                    </div>

                    <div className="shrink-0">
                      <AnalyticsFilterActions />
                    </div>
                  </div>
                  {/* Grid wrapper: Propel's TabsPanel omits className, so the single mounted panel
                      gets its fill height from a one-row grid instead. */}
                  <div className="grid min-h-0 w-full flex-1 grid-rows-1 overflow-x-hidden overflow-y-auto">
                    {ANALYTICS_TABS.map((tab) => (
                      <TabsPanel key={tab.key} value={tab.key}>
                        <tab.content />
                      </TabsPanel>
                    ))}
                  </div>
                </div>
              </Tabs>
            </div>
          ) : (
            <NoJoinedProjectsEmptyState />
          )}
        </>
      )}
    </>
  );
}

export default observer(AnalyticsPage);
