/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useState } from "react";
import Link from "next/link";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import {
  ChevronDownOutline,
  DeactivatedUserOutline,
  DeleteOutline,
  GroupOutline,
  MoreHorizontalOutline,
} from "@makeplane/propel/icons";
import { Avatar } from "@makeplane/propel/components/avatar";
import { Badge } from "@makeplane/propel/components/badge";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import type { IUser, IWorkspaceMember } from "@plane/types";
// plane ui
import { Select } from "@plane/blocks/select";
// helpers
import { getFileURL, getFullName } from "@plane/utils";
// components
import { DirectoryManagedRole } from "@/components/directory/managed-role";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useMemberRoleName, usePermissionErrorMessage, useWorkspaceRoles } from "@/hooks/use-workspace-roles";
import type { TWorkspaceMemberRole } from "@/store/member/workspace/workspace-member.store";
// local imports
import { MemberAccessDialog } from "./member-access-dialog";

export interface RowData {
  member: IWorkspaceMember;
  role: EUserPermissions;
  is_active: boolean;
  custom_role?: string | null;
  custom_roles?: string[];
  is_from_directory?: boolean;
  directory_groups?: string[];
}

type NameProps = {
  rowData: RowData;
  workspaceSlug: string;
  isAdmin: boolean;
  currentUser: IUser | undefined;
  setRemoveMemberModal: (rowData: RowData) => void;
};

/** The key is the number of a fixed role, or the id of a custom one. */
type TRoleOption = { key: string; label: string; value: TWorkspaceMemberRole };

type AccountTypeProps = {
  rowData: RowData;
  workspaceSlug: string;
};

export function NameColumn(props: NameProps) {
  const { rowData, workspaceSlug, isAdmin, currentUser, setRemoveMemberModal } = props;
  // states
  const [isAccessOpen, setIsAccessOpen] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // derived values
  const { avatar_url, display_name, email, id } = rowData.member;
  const isSuspended = rowData.is_active === false;
  const canRemove = !rowData.is_from_directory && (isAdmin || id === currentUser?.id);

  return (
    <div className="group relative">
      {isAccessOpen && (
        <MemberAccessDialog
          workspaceSlug={workspaceSlug}
          userId={id}
          name={getFullName(rowData.member)}
          onClose={() => setIsAccessOpen(false)}
        />
      )}
      <div className="flex w-72 items-center justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 flex-1 items-center gap-x-2 gap-y-2 overflow-hidden">
          {isSuspended ? (
            <span className="flex shrink-0 rounded-full bg-layer-1">
              <DeactivatedUserOutline className="size-6 text-placeholder" />
            </span>
          ) : (
            <Link href={`/${workspaceSlug}/profile/${id}`} className="flex shrink-0">
              <Avatar size="sm" src={getFileURL(avatar_url ?? "")} alt={display_name || email} />
            </Link>
          )}
          <span className="truncate">{getFullName(rowData.member)}</span>
        </div>

        {!isSuspended && (isAdmin || canRemove) && (
          <div className="opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100 has-[[data-popup-open]]:opacity-100 pointer-coarse:opacity-100">
            <Menu>
              <MenuTrigger
                render={
                  <IconButton
                    variant="ghost"
                    size="sm"
                    aria-label={t("aria_labels.common.more_actions")}
                    icon={<Icon icon={MoreHorizontalOutline} />}
                  />
                }
              />
              <MenuContent side="bottom" align="end">
                {isAdmin && (
                  <MenuItem
                    icon={<Icon icon={GroupOutline} />}
                    label={t("workspace_settings.settings.directory.access.action")}
                    onClick={() => setIsAccessOpen(true)}
                  />
                )}
                {canRemove && (
                  <MenuItem
                    icon={<Icon icon={DeleteOutline} />}
                    label={id === currentUser?.id ? t("leave") : t("remove")}
                    onClick={() => setRemoveMemberModal(rowData)}
                  />
                )}
              </MenuContent>
            </Menu>
          </div>
        )}
      </div>
    </div>
  );
}

export const AccountTypeColumn = observer(function AccountTypeColumn(props: AccountTypeProps) {
  const { rowData, workspaceSlug } = props;
  // states
  /** Making somebody platform admin, or taking that away, is confirmed first. */
  const [unconfirmed, setUnconfirmed] = useState<TRoleOption | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  const {
    workspace: { updateMember },
  } = useMember();
  const { data: currentUser } = useUser();
  // hooks
  const { data: customRoles } = useWorkspaceRoles(workspaceSlug);
  const getMemberRoleName = useMemberRoleName(workspaceSlug);
  const getErrorMessage = usePermissionErrorMessage();
  // derived values
  const isCurrentUser = currentUser?.id === rowData.member.id;
  const isAdminRole = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const isRoleNonEditable = isCurrentUser || !isAdminRole;
  const isSuspended = rowData.is_active === false;
  const roleName = getMemberRoleName(rowData.role, rowData.custom_role);
  const getFixedOption = (role: EUserPermissions): TRoleOption => ({
    key: String(role),
    label: getMemberRoleName(role),
    value: { role, custom_role: null },
  });
  const roleOptions: TRoleOption[] = [
    getFixedOption(EUserPermissions.ADMIN),
    ...(customRoles ?? []).map((role) => ({
      key: role.id,
      label: getMemberRoleName(EUserPermissions.MEMBER, role.id),
      value: { role: EUserPermissions.MEMBER, custom_role: role.id },
    })),
    getFixedOption(EUserPermissions.MEMBER),
    getFixedOption(EUserPermissions.GUEST),
  ];
  const isMadeAdmin = unconfirmed?.value.role === EUserPermissions.ADMIN;

  const save = async (option: TRoleOption) => {
    setIsSaving(true);
    try {
      await updateMember(workspaceSlug, rowData.member.id, option.value);
    } catch (error) {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.members.role_error"),
        message: getErrorMessage(error),
      });
    } finally {
      setIsSaving(false);
      setUnconfirmed(null);
    }
  };

  if (isSuspended)
    return (
      <div className="flex w-40">
        <Badge variant="neutral" size="sm" label="Suspended" />
      </div>
    );
  if (rowData.is_from_directory) {
    const customRoleIds = rowData.custom_roles ?? [];
    const names =
      customRoleIds.length > 0 ? customRoleIds.map((id) => getMemberRoleName(rowData.role, id)) : [roleName];
    return (
      <DirectoryManagedRole
        role={names.join(t("workspace_settings.changes.separator"))}
        groups={rowData.directory_groups}
      />
    );
  }
  if (isRoleNonEditable) return <div className="w-40 truncate">{roleName}</div>;

  return (
    <div className="w-40">
      <ConfirmDialog
        variant="warning"
        isOpen={!!unconfirmed}
        handleClose={() => setUnconfirmed(null)}
        handleSubmit={async () => {
          if (unconfirmed) await save(unconfirmed);
        }}
        isSubmitting={isSaving}
        title={t(`workspace_settings.settings.members.${isMadeAdmin ? "make_admin" : "remove_admin"}.title`, {
          name: rowData.member.display_name ?? "",
        })}
        content={t(`workspace_settings.settings.members.${isMadeAdmin ? "make_admin" : "remove_admin"}.description`, {
          name: rowData.member.display_name ?? "",
          role: unconfirmed?.label ?? "",
        })}
        primaryButtonText={{ default: t("confirm"), loading: t("saving") }}
      />
      <Select<TRoleOption>
        value={roleOptions.find(({ key }) => key === (rowData.custom_role ?? String(rowData.role))) ?? null}
        onChange={(key) => {
          const option = roleOptions.find((role) => role.key === key);
          if (!option || key === (rowData.custom_role ?? String(rowData.role))) return;
          if ([option.value.role, rowData.role].includes(EUserPermissions.ADMIN)) setUnconfirmed(option);
          else void save(option);
        }}
        getValues={() => roleOptions}
        getOptionValue={(role) => role.key}
        getOptionLabel={(role) => role.label}
        showSearch={false}
        pinSelected={false}
        disabled={isSaving}
      >
        <Select.Trigger<TRoleOption> variant="select-ghost-md" appendIcon={null}>
          <span className="min-w-0 flex-1 truncate text-left">{roleName}</span>
          {/* The built-in arrow of the ghost look only shows on hover; without one a role looks fixed. */}
          <Icon icon={<ChevronDownOutline aria-hidden="true" />} size="md" />
        </Select.Trigger>
      </Select>
    </div>
  );
});
