/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { usePathname } from "next/navigation";
import { Outlet } from "react-router";
// plane imports
import { PROJECT_SETTINGS } from "@plane/constants";
// components
import { getProjectActivePath } from "@/components/settings/helper";
import { SettingsMobileNav } from "@/components/settings/mobile/nav";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
// layouts
import { ProjectAuthWrapper } from "@/layouts/auth-layout/project-wrapper";
// types
import type { Route } from "./+types/layout";
import { ProjectSettingsSidebarRoot } from "@/components/settings/project/sidebar";

function ProjectDetailSettingsLayout({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  // router
  const pathname = usePathname();
  // store hooks
  const { canManageDirectoryGroups, getProjectRoleByWorkspaceSlugAndProjectId } = useUserPermissions();
  // derived values
  // the groups of a project are also chosen by those who are not in it, and could not join it
  const isOutsider =
    canManageDirectoryGroups(workspaceSlug) && !getProjectRoleByWorkspaceSlugAndProjectId(workspaceSlug, projectId);
  const isMembersPage = pathname.replace(/\/$/, "").endsWith(`/${projectId}${PROJECT_SETTINGS.members.href}`);

  return (
    <>
      <SettingsMobileNav
        hamburgerContent={(props) => <ProjectSettingsSidebarRoot {...props} projectId={projectId} />}
        activePath={getProjectActivePath(pathname) || ""}
      />
      <div className="inset-y-0 flex min-h-0 w-full flex-1 flex-row">
        <div className="relative flex size-full">
          <div className="hidden h-full shrink-0 md:block">
            <ProjectSettingsSidebarRoot projectId={projectId} />
          </div>
          {isOutsider && isMembersPage ? (
            <Outlet />
          ) : (
            <ProjectAuthWrapper workspaceSlug={workspaceSlug} projectId={projectId}>
              <Outlet />
            </ProjectAuthWrapper>
          )}
        </div>
      </div>
    </>
  );
}

export default observer(ProjectDetailSettingsLayout);
