/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { Controller, useForm } from "react-hook-form";
import { Avatar } from "@makeplane/propel/components/avatar";
import { Checkbox } from "@makeplane/propel/components/checkbox";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { ChevronDownOutline, MoreHorizontalOutline, TickOutline, UserMinusOutline } from "@makeplane/propel/icons";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Select } from "@plane/blocks/select";
import { setToast } from "@plane/blocks/toast";
import { EUserPermissions, PROJECT_ROLE_DETAILS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { getAssignableProjectRoles } from "@plane/services";
import type { IUser, IWorkspaceMember, TProjectMembership } from "@plane/types";
import { EUserProjectRoles } from "@plane/types";
import { getFileURL, getFullName } from "@plane/utils";
// components
import { DirectoryManagedRole } from "@/components/directory/managed-role";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { usePermissionErrorMessage } from "@/hooks/use-workspace-roles";

export interface RowData extends Pick<
  TProjectMembership,
  "original_role" | "is_system_engineer" | "is_from_directory" | "directory_groups"
> {
  member: IWorkspaceMember;
}

type NameProps = {
  rowData: RowData;
  workspaceSlug: string;
  canManageLeads: boolean;
  currentUser: IUser | undefined;
  setRemoveMemberModal: (rowData: RowData) => void;
};

type TRoleOption = {
  key: string;
  label: string;
};

type AccountTypeProps = {
  rowData: RowData;
  currentProjectRole: EUserPermissions | undefined;
  workspaceSlug: string;
  projectId: string;
};

export function NameColumn(props: NameProps) {
  const { rowData, workspaceSlug, canManageLeads, currentUser, setRemoveMemberModal } = props;
  // plane hooks
  const { t } = useTranslation();
  // derived values
  const { avatar_url, display_name, email, id } = rowData.member;
  const fullName = getFullName(rowData.member);

  return (
    <div className="group relative">
      <div className="flex w-44 items-center gap-2">
        <div className="flex min-w-0 flex-1 items-center gap-x-2 gap-y-2 overflow-hidden">
          <Link href={`/${workspaceSlug}/profile/${id}`} className="flex shrink-0">
            <Avatar size="sm" src={getFileURL(avatar_url ?? "")} alt={display_name || email} />
          </Link>
          <span className="truncate" title={fullName}>
            {fullName}
          </span>
        </div>
        {!rowData.is_from_directory && (canManageLeads || id === currentUser?.id) && (
          <Menu>
            <div className="opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100 has-[[data-popup-open]]:opacity-100">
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
            </div>
            <MenuContent side="bottom" align="end">
              <MenuItem
                variant="danger"
                icon={<Icon icon={UserMinusOutline} />}
                label={rowData.member?.id === currentUser?.id ? t("leave") : t("remove")}
                onClick={() => setRemoveMemberModal(rowData)}
              />
            </MenuContent>
          </Menu>
        )}
      </div>
    </div>
  );
}

export const AccountTypeColumn = observer(function AccountTypeColumn(props: AccountTypeProps) {
  const { rowData, projectId, workspaceSlug } = props;
  // states
  /** Giving up the own lead is confirmed first, as not everybody can take it back. */
  const [unconfirmed, setUnconfirmed] = useState<TRoleOption | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const {
    project: { updateMemberRole },
    workspace: { getWorkspaceMemberDetails },
  } = useMember();
  const { data: currentUser } = useUser();
  const { getProjectAbilities } = useUserPermissions();
  // hooks
  const getErrorMessage = usePermissionErrorMessage();
  // form info
  const {
    control,
    formState: { errors },
  } = useForm();
  // derived values
  const roleLabel = t(PROJECT_ROLE_DETAILS[rowData.original_role ?? EUserPermissions.GUEST].i18n_title);
  const isOwnLead = currentUser?.id === rowData.member.id && rowData.original_role === EUserProjectRoles.ADMIN;
  const { canManageLeads, canManageEngineers } = getProjectAbilities(workspaceSlug, projectId);
  const isWorkspaceGuest =
    (getWorkspaceMemberDetails(rowData.member.id)?.role as EUserPermissions | undefined) === EUserPermissions.GUEST;
  const roleOptions: TRoleOption[] = getAssignableProjectRoles(canManageLeads)
    .filter((role) => !isWorkspaceGuest || Number(role) === EUserPermissions.GUEST)
    .map((role) => ({ key: String(role), label: t(PROJECT_ROLE_DETAILS[role].i18n_title) }));

  const save = async (option: TRoleOption) => {
    setIsSaving(true);
    try {
      await updateMemberRole(workspaceSlug, projectId, rowData.member.id, Number(option.key) as EUserProjectRoles);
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

  if (rowData.is_from_directory) return <DirectoryManagedRole role={roleLabel} groups={rowData.directory_groups} />;

  return (
    <>
      {/* Not in the branch below: the store takes the lead away while it is still being saved. */}
      <ConfirmDialog
        variant="warning"
        isOpen={!!unconfirmed}
        handleClose={() => setUnconfirmed(null)}
        handleSubmit={async () => {
          if (unconfirmed) await save(unconfirmed);
        }}
        isSubmitting={isSaving}
        title={t("project_settings.members.step_down.title")}
        // Who creates projects keeps the say about the roles
        content={t(
          `project_settings.members.step_down.${canManageEngineers ? "description_can_undo" : "description"}`,
          {
            role: unconfirmed?.label ?? "",
          }
        )}
        primaryButtonText={{ default: t("confirm"), loading: t("saving") }}
      />
      {canManageLeads ? (
        <Controller
          name="role"
          control={control}
          rules={{ required: "Role is required." }}
          render={() => (
            <div className="w-40">
              <Select<TRoleOption>
                getValues={() => roleOptions}
                value={roleOptions.find((option) => option.key === String(rowData.original_role)) ?? null}
                onChange={(value) => {
                  const option = roleOptions.find((role) => role.key === value);
                  if (!option || value === String(rowData.original_role)) return;
                  if (isOwnLead) setUnconfirmed(option);
                  else void save(option);
                }}
                getOptionValue={(option) => option.key}
                getOptionLabel={(option) => option.label}
                placeholder={t("role")}
                showSearch={false}
                pinSelected={false}
              >
                <Select.Trigger<TRoleOption>
                  variant="select-ghost-md"
                  appendIcon={null}
                  className={errors.role ? "border border-danger-strong" : undefined}
                >
                  <span className="min-w-0 grow truncate text-left">{roleLabel}</span>
                  {/* The built-in arrow of the ghost look only shows on hover; without one a role looks fixed. */}
                  <Icon icon={<ChevronDownOutline aria-hidden="true" />} size="md" />
                </Select.Trigger>
              </Select>
            </div>
          )}
        />
      ) : (
        <div className="flex w-40">
          <span>{roleLabel}</span>
        </div>
      )}
    </>
  );
});

type EngineerProps = Omit<AccountTypeProps, "currentProjectRole">;

/** Marks the system engineers of the project. Who may name them changes it here, everybody else reads it. */
export const SystemEngineerColumn = observer(function SystemEngineerColumn(props: EngineerProps) {
  const { rowData, projectId, workspaceSlug } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const {
    project: { updateSystemEngineer },
  } = useMember();
  const { getProjectAbilities } = useUserPermissions();
  // states
  const [isSaving, setIsSaving] = useState(false);
  // hooks
  const getErrorMessage = usePermissionErrorMessage();
  // derived values
  const { canManageEngineers } = getProjectAbilities(workspaceSlug, projectId);
  const canBeEngineer = Number(rowData.original_role) >= EUserPermissions.MEMBER;
  const title = t("project_role_details.system_engineer.title");

  const handleChange = async (isSystemEngineer: boolean) => {
    setIsSaving(true);
    try {
      await updateSystemEngineer(workspaceSlug, projectId, rowData.member.id, isSystemEngineer);
    } catch (err) {
      setToast({ type: "error", title: t("toast.error"), message: getErrorMessage(err) });
    } finally {
      setIsSaving(false);
    }
  };

  if (canManageEngineers && canBeEngineer && !rowData.is_from_directory)
    return (
      <Checkbox
        aria-label={`${title}: ${rowData.member.display_name}`}
        checked={rowData.is_system_engineer}
        disabled={isSaving}
        onCheckedChange={(checked) => void handleChange(checked)}
      />
    );
  if (rowData.is_system_engineer)
    return <TickOutline className="size-4 text-secondary" role="img" aria-label={title} />;
  return null;
});
