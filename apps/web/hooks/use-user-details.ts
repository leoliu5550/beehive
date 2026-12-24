/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { SITE_SHORT_NAME } from "@plane/constants";
import type { IUserLite, TIssue } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";

/**
 * Details of a user who may not be a member of the workspace, such as the GitLab bot: the member store
 * when it knows them, otherwise what the API sent along.
 */
export const useUserDetails = (userId: string | null | undefined, detail: IUserLite | null | undefined) => {
  const { getUserDetails } = useMember();
  return (userId ? getUserDetails(userId) : undefined) ?? detail ?? undefined;
};

/** The name to show for the creator of a work item, or `undefined` when nobody knows them. */
export const useWorkItemCreatorName = (issue: TIssue | undefined) => {
  const name = useUserDetails(issue?.created_by, issue?.created_by_detail)?.display_name;
  return name?.includes("-intake") ? SITE_SHORT_NAME : name || undefined;
};
