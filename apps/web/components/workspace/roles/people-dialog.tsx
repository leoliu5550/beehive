/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { WORKSPACE_MEMBERS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { getRoleName, hasCustomRole } from "@plane/services";
import type { TWorkspaceRole } from "@plane/types";
import { getFullName } from "@plane/utils";
// components
import { DirectoryInfoDialog } from "@/components/directory/info-dialog";
import { PeopleList } from "@/components/directory/people-list";
// hooks
import { useMember } from "@/hooks/store/use-member";

const KEY = "workspace_settings.settings.directory.people";

type Props = {
  workspaceSlug: string;
  role: TWorkspaceRole;
  onClose: () => void;
};

/** Who has a role of the company. */
export const RolePeopleDialog = observer(function RolePeopleDialog(props: Props) {
  const { workspaceSlug, role, onClose } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const {
    workspace: { fetchWorkspaceMembers, workspaceMemberIds, getWorkspaceMemberDetails },
  } = useMember();
  // data
  const { data, error, isValidating, mutate } = useSWR(
    WORKSPACE_MEMBERS(workspaceSlug),
    () => fetchWorkspaceMembers(workspaceSlug),
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );
  // derived values
  const people = (workspaceMemberIds ?? []).flatMap((memberId) => {
    const details = getWorkspaceMemberDetails(memberId);
    if (!details || !hasCustomRole(details, role.id)) return [];
    const { member } = details;
    return [{ key: memberId, name: getFullName(member), email: member.email, avatarUrl: member.avatar_url }];
  });

  return (
    <DirectoryInfoDialog
      title={t(`${KEY}.role_title`, { role: getRoleName(role, t) })}
      description={data && t("workspace_settings.settings.roles.people", { count: people.length })}
      isLoading={!data}
      error={data || isValidating ? undefined : error}
      errorTitle={t(`${KEY}.load_error`)}
      onRetry={() => void mutate()}
      onClose={onClose}
    >
      <PeopleList people={people} empty={t(`${KEY}.role_empty`)} />
    </DirectoryInfoDialog>
  );
});
