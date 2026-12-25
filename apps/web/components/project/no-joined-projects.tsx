/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import type { ActionButton } from "@plane/blocks/empty-state";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { useTranslation } from "@plane/i18n";
import { getNoProjectHint } from "@plane/services";
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";

const KEY = "workspace_projects.empty_state.not_joined";

/** Whether one is in no project. Not before the projects are loaded, or when that failed. Call it in an observer. */
export const useIsInNoProject = (): boolean => {
  const { fetchStatus, isInitializingProjects, joinedProjectIds } = useProject();
  return !!fetchStatus && !isInitializingProjects && joinedProjectIds.length === 0;
};

/** What to tell somebody who is in no project, and what this person can do about it. Call it in an observer. */
export const useNoJoinedProjects = () => {
  // router
  const { workspaceSlug } = useParams();
  const router = useAppRouter();
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { toggleCreateProjectModal } = useCommandPalette();
  const { hasRight, workspaceInfoBySlug } = useUserPermissions();
  // derived values
  const slug = workspaceSlug?.toString() ?? "";
  const overviewAction: ActionButton | undefined = hasRight(slug, "projects.overview")
    ? { label: t(`${KEY}.open_overview`), onClick: () => router.push(`/${slug}/projects-overview`), variant: "primary" }
    : undefined;
  const actions: ActionButton[] = overviewAction ? [overviewAction] : [];
  if (hasRight(slug, "projects.create"))
    actions.push({
      label: t("create_project"),
      onClick: () => toggleCreateProjectModal(true),
      variant: overviewAction ? "secondary" : "primary",
    });

  return {
    title: t(`${KEY}.title`),
    description: t(`${KEY}.${getNoProjectHint(workspaceInfoBySlug(slug))}`),
    overviewAction,
    actions,
  };
};

/** Instead of a page that shows the projects one is in, or what is in them. */
export const NoJoinedProjectsEmptyState = observer(function NoJoinedProjectsEmptyState() {
  const { title, description, actions } = useNoJoinedProjects();
  return (
    <EmptyStateDetailed
      title={title}
      description={description}
      actions={actions}
      assetKey="project"
      assetClassName="size-40"
    />
  );
});
