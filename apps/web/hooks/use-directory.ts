/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import useSWRInfinite from "swr/infinite";
// plane imports
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import {
  areMappingsEqual,
  DIRECTORY_PROJECT_ROLES,
  getDirectoryPayload,
  getDirectoryProjectRoleName,
  isLeadGroupMissing,
} from "@plane/services";
import type { TDirectoryGroup, TDirectoryMapping, TDirectoryProjectRole, TDirectoryRunsPage } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { usePermissionErrorMessage } from "@/hooks/use-workspace-roles";
// services
import { DirectoryService } from "@/services/directory.service";

export const directoryService = new DirectoryService();

/** The state of the sync and the groups of the workspace. Polled, since syncs run in the background. */
export const useDirectory = (workspaceSlug: string) =>
  useSWR(["DIRECTORY", workspaceSlug], () => directoryService.retrieve(workspaceSlug), {
    shouldRetryOnError: false,
    refreshInterval: (directory) => (directory?.status === "running" ? 2000 : 30000),
  });

/** The history of the sync, newest first, one page after the other. A new `lastRunId` loads it again. */
export const useDirectoryRuns = (workspaceSlug: string, lastRunId: string | undefined) =>
  useSWRInfinite(
    (index, previous: TDirectoryRunsPage | null) => {
      if (previous && !previous.next_page_results) return null;
      return ["DIRECTORY_RUNS", workspaceSlug, lastRunId, index === 0 ? undefined : previous?.next_cursor] as const;
    },
    ([, slug, , cursor]) => directoryService.listRuns(slug, cursor),
    { shouldRetryOnError: false, keepPreviousData: true }
  );

/** The people of a group, which the Active Directory is asked for. */
export const useDirectoryGroupPeople = (workspaceSlug: string, groupId: string, projectId: string | undefined) =>
  useSWR(
    ["DIRECTORY_GROUP_PEOPLE", workspaceSlug, groupId, projectId],
    () => directoryService.listGroupPeople(workspaceSlug, groupId, projectId),
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );

/** What somebody is in the workspace and its projects, and which groups gave it. */
export const useMemberAccess = (workspaceSlug: string, userId: string) =>
  useSWR(["MEMBER_ACCESS", workspaceSlug, userId], () => directoryService.retrieveMemberAccess(workspaceSlug, userId), {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
  });

/** The groups of a project, and its name. Nothing is requested without a project. */
export const useProjectDirectory = (workspaceSlug: string | undefined, projectId: string | null) =>
  useSWR(
    workspaceSlug && projectId ? ["PROJECT_DIRECTORY", workspaceSlug, projectId] : null,
    workspaceSlug && projectId ? () => directoryService.retrieveProject(workspaceSlug, projectId) : null,
    { shouldRetryOnError: false }
  );

/** When to look again after groups of a project were saved: the sync runs in the background and has no state here. */
const SYNC_CHECKS = [0, 3000, 10000];

/** Loads again who is in the project, and what the user is in it. */
const useProjectRefresh = (workspaceSlug: string, projectId: string) => {
  // store hooks
  const { fetchPartialProjects } = useProject();
  const { fetchUserProjectPermissions, getProjectRoleByWorkspaceSlugAndProjectId } = useUserPermissions();
  const {
    project: { fetchProjectMembers },
  } = useMember();

  const refresh = async () => {
    try {
      await Promise.all([fetchPartialProjects(workspaceSlug), fetchUserProjectPermissions(workspaceSlug)]);
      // the members are only told to who is in the project
      if (getProjectRoleByWorkspaceSlugAndProjectId(workspaceSlug, projectId))
        await fetchProjectMembers(workspaceSlug, projectId, true);
    } catch (error) {
      console.error("The project could not be loaded again", error);
    }
  };

  return () => SYNC_CHECKS.forEach((delay) => setTimeout(() => void refresh(), delay));
};

/** The groups that say who is in a project, and what is changed of them until it is saved. */
export const useProjectDirectoryForm = (workspaceSlug: string, projectId: string) => {
  // states
  const [draft, setDraft] = useState<TDirectoryMapping<TDirectoryProjectRole>[] | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  /** Why the groups could not be saved, until they are changed. */
  const [saveError, setSaveError] = useState<string | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const getErrorMessage = usePermissionErrorMessage();
  const refreshProject = useProjectRefresh(workspaceSlug, projectId);
  // data
  const { data, error, mutate } = useProjectDirectory(workspaceSlug, projectId);
  // derived values
  const saved = data?.mappings ?? [];
  const mappings = draft ?? saved;
  const rows = DIRECTORY_PROJECT_ROLES.map((role) => ({
    key: role,
    title: getDirectoryProjectRoleName(role, t),
    description: role === "engineer" ? t("project_role_details.system_engineer.description") : undefined,
    groups: mappings.find((mapping) => mapping.role === role)?.groups ?? [],
  }));
  const hasGroups = mappings.some(({ groups }) => groups.length > 0);

  const change = (key: string, groups: TDirectoryGroup[]) => {
    setSaveError(null);
    setDraft(rows.map((row) => ({ role: row.key, groups: row.key === key ? groups : row.groups })));
  };

  /** Whether it was saved. */
  const save = async (): Promise<boolean> => {
    setIsSaving(true);
    setSaveError(null);
    try {
      const response = await directoryService.updateProject(workspaceSlug, projectId, getDirectoryPayload(mappings));
      await mutate({ ...data, ...response }, { revalidate: false });
      setDraft(null);
      refreshProject();
      setToast({ type: "success", title: t("workspace_settings.settings.directory.saved") });
      return true;
    } catch (err) {
      setSaveError(getErrorMessage(err));
      return false;
    } finally {
      setIsSaving(false);
    }
  };

  return {
    rows,
    hasGroups,
    isLoading: !data && !error,
    error: data ? undefined : (error as unknown),
    retry: () => void mutate(),
    isDirty: draft !== null && !areMappingsEqual(draft, saved, (role) => role),
    isLeadMissing: isLeadGroupMissing(mappings),
    isSaving,
    saveError,
    change,
    discard: () => {
      setSaveError(null);
      setDraft(null);
    },
    save,
  };
};
