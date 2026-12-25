/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { countMyWorkItems, getLedProjects } from "@plane/services";
// components
import { usePlanningFormat } from "@/components/planning/use-planning-format";
import { useIsInNoProject } from "@/components/project/no-joined-projects";
// hooks
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useMyWorkItems, useProjectsOverview } from "@/hooks/use-planning";

/** What the home page shows about work and projects, and to whom. Call it in an observer. */
export const useHomeOverview = (workspaceSlug: string) => {
  // store hooks
  const { data: currentUser } = useUser();
  const { allowPermissions, hasRight } = useUserPermissions();
  // hooks
  const format = usePlanningFormat();
  const isInNoProject = useIsInNoProject();
  // derived values
  const canSeeNumbers = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    workspaceSlug
  );
  const canSeeCompany = canSeeNumbers && hasRight(workspaceSlug, "projects.overview");
  // data
  const myWork = useMyWorkItems(workspaceSlug);
  const overview = useProjectsOverview(workspaceSlug, canSeeNumbers);

  const ledProjects = overview.data
    ? getLedProjects(overview.data.projects, currentUser?.id, format.compareNames)
    : undefined;
  const isKnown = !!myWork.data && (!canSeeNumbers || !!overview.data);
  const hasContent =
    (!!myWork.data && countMyWorkItems(myWork.data) > 0) ||
    !!ledProjects?.length ||
    (canSeeCompany && !!overview.data?.projects.length);

  return {
    /** Nobody has work items without being in a project. */
    hasMyWork: !isInNoProject,
    myWork,
    canSeeCompany,
    overview,
    ledProjects,
    /** Whether everything is loaded and there is nothing to show yet. */
    isEmpty: isKnown && !hasContent,
  };
};
