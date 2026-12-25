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
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { WorkspaceSettingsPageHeader } from "@/components/settings/workspace/page-header";
import { WorkspaceChangesLog } from "@/components/workspace/changes-log";
import { WorkspaceRolesRoot } from "@/components/workspace/roles/root";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
import { useWorkspaceChanges } from "@/hooks/use-workspace-roles";
// local imports
import type { Route } from "./+types/page";

// who may open this page is checked by the layout
function RolesWorkspaceSettingsPage({ params }: Route.ComponentProps) {
  // router
  const { workspaceSlug } = params;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  const { currentWorkspace } = useWorkspace();
  // data
  const { mutate: refreshLog } = useWorkspaceChanges(workspaceSlug, "roles");
  // derived values
  const title = t("workspace_settings.settings.roles.title");

  return (
    <SettingsContentWrapper header={<WorkspaceSettingsPageHeader setting="roles" />}>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined} />
      <div className="flex w-full flex-col gap-10">
        <SettingsHeading title={title} description={t("workspace_settings.settings.roles.description")} />
        <WorkspaceRolesRoot
          workspaceSlug={workspaceSlug}
          canEdit={allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug)}
          onChanged={() => void refreshLog()}
        />
        <WorkspaceChangesLog
          workspaceSlug={workspaceSlug}
          topic="roles"
          description={t("workspace_settings.settings.roles.log_description")}
        />
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(RolesWorkspaceSettingsPage);
