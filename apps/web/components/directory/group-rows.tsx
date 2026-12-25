/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Badge } from "@makeplane/propel/components/badge";
import { ComboboxField } from "@makeplane/propel/components/combobox-field";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { AddOutline, CloseOutline, GroupOutline } from "@makeplane/propel/icons";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TDirectoryGroup, TDirectoryGroupLite } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import useDebounce from "@/hooks/use-debounce";
import { directoryService } from "@/hooks/use-directory";
import { usePermissionErrorMessage } from "@/hooks/use-workspace-roles";
// local imports
import { DirectoryGroupPeopleDialog } from "./group-people-dialog";
import { PeopleButton } from "./people-button";

const getGroupId = (group: TDirectoryGroupLite) => group.id;
const getGroupName = (group: TDirectoryGroupLite) => group.name;
// groups of different places can have the same name
const getGroupProps = (group: TDirectoryGroupLite) => ({ title: group.dn });

type TPickerProps = {
  workspaceSlug: string;
  /** Names the role for a screen reader. */
  label: string;
  selected: TDirectoryGroup[];
  onAdd: (group: TDirectoryGroupLite) => void;
  disabled?: boolean;
};

/** Adds a group. The Active Directory does the searching, since it can hold thousands. */
function DirectoryGroupPicker(props: TPickerProps) {
  const { workspaceSlug, label, selected, onAdd, disabled } = props;
  // states
  const [query, setQuery] = useState("");
  const search = useDebounce(query.trim(), 300);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const getErrorMessage = usePermissionErrorMessage();
  // data
  const { data, error, isLoading } = useSWR(
    ["DIRECTORY_GROUPS", workspaceSlug, search],
    () => directoryService.searchGroups(workspaceSlug, search),
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );
  // derived values
  const isSearching = isLoading || search !== query.trim();
  const offered = isSearching ? [] : (data ?? []).filter((group) => !selected.some(({ id }) => id === group.id));

  const getEmptyText = () => {
    if (isSearching) return t("project_settings.gitlab.source.searching");
    return error ? getErrorMessage(error) : t("common.search.no_matching_results");
  };

  return (
    <ComboboxField<string, TDirectoryGroupLite>
      aria-label={`${t("workspace_settings.settings.directory.add_group")}: ${label}`}
      variant="pill"
      size="sm"
      icon={<Icon icon={AddOutline} />}
      items={offered}
      filteredItems={offered}
      getItemValue={getGroupId}
      getItemLabel={getGroupName}
      getItemProps={getGroupProps}
      // a chosen group becomes a chip, so that the picker is always free for the next one
      value={null}
      onValueChange={(id) => {
        const group = offered.find((item) => item.id === id);
        if (group) onAdd(group);
      }}
      onInputValueChange={setQuery}
      placeholder={t("workspace_settings.settings.directory.add_group")}
      searchLabel={t("workspace_settings.settings.directory.search_groups")}
      empty={getEmptyText()}
      disabled={disabled}
    />
  );
}

type TChipProps = {
  group: TDirectoryGroup;
  /** Without it, the user may not see who is in the group. */
  onOpenPeople?: () => void;
  onRemove?: () => void;
};

function DirectoryGroupChip(props: TChipProps) {
  const { group, onOpenPeople, onRemove } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <li
      title={group.dn}
      className={cn(
        "flex max-w-full min-w-0 items-center gap-1.5 rounded-md border border-subtle bg-layer-1 py-1 pl-2 text-body-xs-regular text-primary",
        onRemove ? "pr-1" : "pr-2"
      )}
    >
      <GroupOutline className="size-3.5 shrink-0 text-icon-tertiary" aria-hidden />
      <span className="min-w-0 truncate">{group.name}</span>
      {group.error ? (
        <Badge size="sm" variant="danger" label={t("workspace_settings.settings.directory.group_gone")} />
      ) : onOpenPeople ? (
        <PeopleButton count={group.member_count} name={group.name} onClick={onOpenPeople} />
      ) : (
        group.member_count !== null && (
          <span className="shrink-0 text-tertiary">
            {t("workspace_settings.settings.roles.people", { count: group.member_count })}
          </span>
        )
      )}
      {onRemove && (
        // set apart, so that nobody who wants to see the people removes the group
        <span className="ml-1 flex shrink-0 border-l border-subtle pl-1">
          <IconButton
            variant="ghost"
            size="sm"
            aria-label={`${t("remove")}: ${group.name}`}
            icon={<Icon icon={CloseOutline} />}
            onClick={onRemove}
          />
        </span>
      )}
    </li>
  );
}

export type TDirectoryRow = {
  key: string;
  title: string;
  description?: string;
  groups: TDirectoryGroup[];
};

type Props = {
  workspaceSlug: string;
  /** The project that the groups are for. Left out for those of the workspace. */
  projectId?: string;
  rows: TDirectoryRow[];
  /** Without it, the groups can only be read. */
  onChange?: (key: string, groups: TDirectoryGroup[]) => void;
  disabled?: boolean;
};

/** One row per role, with the groups of the Active Directory whose people get it. */
export const DirectoryGroupRows = observer(function DirectoryGroupRows(props: Props) {
  const { workspaceSlug, projectId, rows, onChange, disabled } = props;
  // states
  const [opened, setOpened] = useState<TDirectoryGroup | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  // derived values
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  // others may only ask for the saved groups of a project, and only those come with a number
  const canOpenPeople = (group: TDirectoryGroup) => isAdmin || (!!projectId && group.member_count !== null);

  return (
    <>
      {opened && (
        <DirectoryGroupPeopleDialog
          workspaceSlug={workspaceSlug}
          group={opened}
          projectId={isAdmin ? undefined : projectId}
          onClose={() => setOpened(null)}
        />
      )}
      <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle bg-layer-2">
        {rows.map(({ key, title, description, groups }) => (
          <li key={key} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-start sm:gap-6">
            <div className="flex shrink-0 flex-col gap-0.5 sm:w-48 sm:py-1">
              <p className="text-body-sm-medium break-words text-primary">{title}</p>
              {description && <p className="text-caption-md-regular text-tertiary">{description}</p>}
            </div>
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
              {groups.length > 0 && (
                <ul className="contents" aria-label={title}>
                  {groups.map((group) => (
                    <DirectoryGroupChip
                      key={group.id}
                      group={group}
                      onOpenPeople={canOpenPeople(group) ? () => setOpened(group) : undefined}
                      onRemove={
                        onChange && !disabled
                          ? () =>
                              onChange(
                                key,
                                groups.filter(({ id }) => id !== group.id)
                              )
                          : undefined
                      }
                    />
                  ))}
                </ul>
              )}
              {onChange ? (
                <DirectoryGroupPicker
                  workspaceSlug={workspaceSlug}
                  label={title}
                  selected={groups}
                  onAdd={(group) => onChange(key, [...groups, { ...group, member_count: null, error: null }])}
                  disabled={disabled}
                />
              ) : (
                groups.length === 0 && (
                  <p className="text-body-xs-regular text-tertiary sm:py-1">
                    {t("workspace_settings.settings.directory.no_groups")}
                  </p>
                )
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
});
