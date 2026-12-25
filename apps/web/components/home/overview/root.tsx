/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { ProjectItemsDialog } from "@/components/planning/projects/items-dialog";
import type { TOpenedProjectItems } from "@/components/planning/projects/values";
// local imports
import { HomeCompany } from "./company";
import { HomeMyWork } from "./my-work";
import { HomeProjectList } from "./project-list";
import { HomeSection } from "./section";
import { useHomeOverview } from "./use-home-overview";

type Props = {
  workspaceSlug: string;
};

/** The top of the home page: own work, own projects and the company, each only for those it concerns. */
export const HomeOverview = observer(function HomeOverview(props: Props) {
  const { workspaceSlug } = props;
  // states
  const [openedItems, setOpenedItems] = useState<TOpenedProjectItems | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const { hasMyWork, myWork, canSeeCompany, overview, ledProjects } = useHomeOverview(workspaceSlug);
  // derived values
  const hasLedProjects = !!ledProjects && ledProjects.length > 0;

  if (!hasMyWork && !hasLedProjects && !canSeeCompany) return null;
  return (
    <div className="mb-10 flex flex-col gap-8">
      {hasMyWork && <HomeMyWork workspaceSlug={workspaceSlug} myWork={myWork} />}
      {hasLedProjects && (
        <HomeSection title={t("home.my_projects.title")}>
          <div className="rounded-lg border border-subtle p-3">
            <HomeProjectList
              workspaceSlug={workspaceSlug}
              projects={ledProjects}
              kinds={["overdue", "due_this_week", "unassigned"]}
              onOpenItems={setOpenedItems}
            />
          </div>
        </HomeSection>
      )}
      {canSeeCompany && <HomeCompany workspaceSlug={workspaceSlug} overview={overview} onOpenItems={setOpenedItems} />}
      {openedItems && overview.data && (
        <ProjectItemsDialog
          {...openedItems}
          workspaceSlug={workspaceSlug}
          dates={overview.data}
          onClose={() => setOpenedItems(null)}
        />
      )}
    </div>
  );
});
