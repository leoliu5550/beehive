/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
import useSWRInfinite from "swr/infinite";
// plane imports
import { useTranslation } from "@plane/i18n";
import { getDirectoryErrorText, getMemberRoleName, isLastLeadError } from "@plane/services";
import type { TWorkspaceChangeTopic } from "@plane/types";
import { EUserWorkspaceRoles } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions } from "@/hooks/store/user";
// services
import { WorkspaceRoleService } from "@/services/workspace-role.service";

export const workspaceRoleService = new WorkspaceRoleService();

/** The custom roles of the workspace. Guests may not read them. */
export const useWorkspaceRoles = (workspaceSlug: string | undefined) => {
  const { getWorkspaceRoleByWorkspaceSlug } = useUserPermissions();
  const role = getWorkspaceRoleByWorkspaceSlug(workspaceSlug ?? "");
  return useSWR(
    workspaceSlug && role && role >= EUserWorkspaceRoles.MEMBER ? `WORKSPACE_ROLES_${workspaceSlug}` : null,
    workspaceSlug ? () => workspaceRoleService.list(workspaceSlug) : null,
    { shouldRetryOnError: false }
  );
};

/** The guests of the workspace, who cannot lead a project. Call it in an observer. */
export const useWorkspaceGuestIds = (): string[] => {
  const {
    workspace: { workspaceMemberIds, getWorkspaceMemberDetails },
  } = useMember();
  return (workspaceMemberIds ?? []).filter(
    (memberId) => Number(getWorkspaceMemberDetails(memberId)?.role) === EUserWorkspaceRoles.GUEST
  );
};

/** Names what somebody is in the workspace, by the base role and the id of the custom role. */
export const useMemberRoleName = (workspaceSlug: string | undefined) => {
  const { t } = useTranslation();
  const { data: roles } = useWorkspaceRoles(workspaceSlug);
  return (role: number, customRoleId?: string | null): string =>
    getMemberRoleName(role, customRoleId ? roles?.find(({ id }) => id === customRoleId) : null, t);
};

/** The log of the roles, or of the GitLab settings of a project, newest first, one page after the other. */
export const useWorkspaceChanges = (workspaceSlug: string, topic: TWorkspaceChangeTopic, projectId?: string) =>
  useSWRInfinite(
    (index, previous: Awaited<ReturnType<WorkspaceRoleService["listChanges"]>> | null) => {
      if (previous && !previous.next_page_results) return null;
      const cursor = index === 0 ? undefined : previous?.next_cursor;
      return ["WORKSPACE_CHANGES", workspaceSlug, topic, projectId, cursor] as const;
    },
    ([, slug, kind, project, cursor]) => workspaceRoleService.listChanges(slug, kind, project, cursor),
    { shouldRetryOnError: false }
  );

type TPermissionError = {
  code?: string;
  error?: string | string[];
  member_count?: number;
  /** The projects that would lose their last lead. Only told to a platform admin. */
  projects?: string[];
};

/** Why the server refused to change a role, a member or a lead, in words that say what to do. */
export const usePermissionErrorMessage = () => {
  const { t } = useTranslation();
  return (err: unknown): string => {
    const error = err as TPermissionError | undefined;
    if (isLastLeadError(error))
      return error?.projects?.length
        ? t("project_settings.members.last_lead_of", {
            projects: error.projects.join(t("workspace_settings.changes.separator")),
          })
        : t("project_settings.members.last_lead");
    if (error?.code === "LAST_ADMIN") return t("workspace_settings.settings.members.last_admin");
    if (error?.code === "ROLE_NAME_TAKEN") return t("workspace_settings.settings.roles.name_taken");
    if (error?.code === "ROLE_IN_USE" && error.member_count === 0)
      return t("workspace_settings.settings.directory.errors.role_has_groups");
    if (error?.code === "ROLE_IN_USE")
      return t("workspace_settings.settings.roles.in_use", { count: error.member_count ?? 1 });
    const directoryError = getDirectoryErrorText(error, t);
    if (directoryError) return directoryError;
    const message = Array.isArray(error?.error) ? error.error[0] : error?.error;
    return message || t("something_went_wrong_please_try_again");
  };
};
