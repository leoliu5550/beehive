/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TGitlabProjectSync, TGitlabSource, TGitlabSourceType } from "@plane/types";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { getGitlabErrorMessage, gitlabService } from "@/hooks/use-gitlab";

export type TGitlabSelectedSource = Pick<TGitlabSource, "id" | "full_path">;

type Params = {
  workspaceSlug: string;
  projectId: string;
  /** The saved mapping, `null` when the project was never linked. */
  sync: TGitlabProjectSync | null;
  onSaved: (sync: TGitlabProjectSync) => void;
};

/** State of the "what does this project sync with" form, shared by the settings page and project creation. */
export const useGitlabSyncForm = (params: Params) => {
  const { workspaceSlug, projectId, sync, onSaved } = params;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  // states
  const [sourceType, setSourceType] = useState<TGitlabSourceType>(sync?.source_type ?? "project");
  const [source, setSource] = useState<TGitlabSelectedSource | null>(
    sync ? { id: sync.source_id, full_path: sync.source_path } : null
  );
  const [defaultProjectId, setDefaultProjectId] = useState<number | null>(sync?.default_gitlab_project_id ?? null);
  const [includeConfidential, setIncludeConfidential] = useState(sync?.include_confidential ?? false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // data
  const isGroup = sourceType === "group";
  const groupId = isGroup ? source?.id : undefined;
  const {
    data: groupProjects,
    error: groupProjectsError,
    isLoading: isLoadingGroupProjects,
  } = useSWR(
    groupId ? `GITLAB_GROUP_PROJECTS_${workspaceSlug}_${groupId}` : null,
    groupId ? () => gitlabService.getGroupProjects(workspaceSlug, groupId) : null
  );
  // derived values
  // the connection sees the groups of all projects, so a project admin must not search or pick among them
  const canChooseSource = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  const canIncludeConfidential = canChooseSource || Boolean(sync?.include_confidential);
  // a saved default can have left the group since
  const defaultProject = groupProjects?.find((project) => project.id === defaultProjectId) ?? null;
  const isSourceChanged = Boolean(sync) && (sourceType !== sync?.source_type || source?.id !== sync?.source_id);
  const hasChanges =
    !sync?.is_active ||
    isSourceChanged ||
    includeConfidential !== sync.include_confidential ||
    (isGroup && defaultProjectId !== sync.default_gitlab_project_id);
  const canSubmit = Boolean(source) && (!isGroup || Boolean(defaultProject)) && hasChanges && !isSubmitting;

  const changeSourceType = (type: TGitlabSourceType) => {
    setSourceType(type);
    setSource(null);
    setDefaultProjectId(null);
  };

  const changeSource = (value: TGitlabSelectedSource | null) => {
    setSource(value);
    setDefaultProjectId(null);
  };

  const submit = async () => {
    if (!source || !canSubmit) return;
    setIsSubmitting(true);
    try {
      const saved = await gitlabService.saveProjectSync(workspaceSlug, projectId, {
        source_type: sourceType,
        source_id: source.id,
        ...(defaultProject && { default_gitlab_project_id: defaultProject.id }),
        include_confidential: includeConfidential,
        is_active: true,
      });
      setToast({
        type: "success",
        title: t("project_settings.gitlab.toast.started"),
        message: t("project_settings.gitlab.toast.started_message"),
      });
      onSaved(saved);
    } catch (error) {
      setToast({
        type: "error",
        title: t("project_settings.gitlab.toast.save_error"),
        message: getGitlabErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return {
    workspaceSlug,
    canChooseSource,
    /** Only a workspace admin may switch confidential issues on. Switching them off is up to the project. */
    canIncludeConfidential,
    sourceType,
    changeSourceType,
    source,
    changeSource,
    groupProjects,
    groupProjectsError,
    isLoadingGroupProjects,
    defaultProject,
    setDefaultProjectId,
    includeConfidential,
    setIncludeConfidential,
    /** Whether saving moves an existing mapping to another GitLab project or group. */
    isSourceChanged,
    canSubmit,
    isSubmitting,
    submit,
  };
};

export type TGitlabSyncForm = ReturnType<typeof useGitlabSyncForm>;
