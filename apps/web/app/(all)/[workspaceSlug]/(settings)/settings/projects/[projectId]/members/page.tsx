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
import { ProjectDirectorySection } from "@/components/project/directory-groups";
import { ProjectMemberList } from "@/components/project/member-list";
import { ProjectSettingsMemberDefaults } from "@/components/project/project-settings-member-defaults";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useProjectDirectory } from "@/hooks/use-directory";
// local imports
import type { Route } from "./+types/page";
import { MembersProjectSettingsHeader } from "./header";

function MembersSettingsPage({ params }: Route.ComponentProps) {
  // router
  const { workspaceSlug, projectId } = params;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { currentProjectDetails } = useProject();
  const { workspaceUserInfo, allowPermissions, canManageDirectoryGroups, workspaceInfoBySlug } = useUserPermissions();
  // derived values
  const isProjectMemberOrAdmin = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT
  );
  const canManageGroups = canManageDirectoryGroups(workspaceSlug);
  const isAuthorized = isProjectMemberOrAdmin || canManageGroups;
  // data
  // who is not in the project may not know it from the list of projects
  const { data: directory } = useProjectDirectory(
    workspaceSlug,
    !isProjectMemberOrAdmin && canManageGroups ? projectId : null
  );
  const projectName = currentProjectDetails?.name ?? directory?.project?.name;
  const pageTitle = projectName ? `${projectName} - Members` : undefined;

  if (workspaceUserInfo && !isAuthorized) {
    return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<MembersProjectSettingsHeader />} hugging>
      <PageHead title={pageTitle} />
      <SettingsHeading title={t("common.members")} description={isProjectMemberOrAdmin ? undefined : projectName} />
      {isProjectMemberOrAdmin && <ProjectSettingsMemberDefaults projectId={projectId} workspaceSlug={workspaceSlug} />}
      {workspaceInfoBySlug(workspaceSlug)?.directory_enabled && (
        <ProjectDirectorySection key={projectId} projectId={projectId} workspaceSlug={workspaceSlug} />
      )}
      {isProjectMemberOrAdmin && <ProjectMemberList projectId={projectId} workspaceSlug={workspaceSlug} />}
    </SettingsContentWrapper>
  );
}

export default observer(MembersSettingsPage);
