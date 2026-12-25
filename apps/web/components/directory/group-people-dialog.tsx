/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import { getGroupPeopleSummary, getGroupPersonNotes, sortGroupPeople } from "@plane/services";
import type { TDirectoryGroupLite } from "@plane/types";
// hooks
import { useDirectoryGroupPeople } from "@/hooks/use-directory";
// local imports
import { DirectoryInfoDialog } from "./info-dialog";
import { PeopleList } from "./people-list";

const KEY = "workspace_settings.settings.directory.people";

type Props = {
  workspaceSlug: string;
  group: TDirectoryGroupLite;
  /** For those who may only see the groups of a project. */
  projectId?: string;
  onClose: () => void;
};

/** Who is in a group of the Active Directory. */
export function DirectoryGroupPeopleDialog(props: Props) {
  const { workspaceSlug, group, projectId, onClose } = props;
  // plane hooks
  const { t } = useTranslation();
  // data
  const { data, error, isValidating, mutate } = useDirectoryGroupPeople(workspaceSlug, group.id, projectId);
  // derived values
  const unlisted = data ? data.count - data.people.length : 0;

  return (
    <DirectoryInfoDialog
      title={t(`${KEY}.group_title`, { group: group.name })}
      description={data && `${getGroupPeopleSummary(data, t)} · ${t(`${KEY}.group_description`)}`}
      isLoading={!data}
      error={data || isValidating ? undefined : error}
      errorTitle={t(`${KEY}.load_error`)}
      onRetry={() => void mutate()}
      onClose={onClose}
    >
      <div className="flex flex-col gap-3">
        <PeopleList
          people={sortGroupPeople(data?.people ?? []).map((person) => ({
            key: `${person.user_id} ${person.email} ${person.name}`,
            name: person.name,
            email: person.email,
            avatarUrl: person.avatar_url,
            notes: getGroupPersonNotes(person, t),
          }))}
          empty={t(`${KEY}.group_empty`)}
        />
        {unlisted > 0 && (
          <p className="text-body-xs-regular text-tertiary">{t(`${KEY}.unlisted`, { count: unlisted })}</p>
        )}
      </div>
    </DirectoryInfoDialog>
  );
}
