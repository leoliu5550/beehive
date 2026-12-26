/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
import { useForm, Controller, useFieldArray } from "react-hook-form";
// plane imports
import { EUserPermissions, PROJECT_ROLE_DETAILS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { getAssignableProjectRoles } from "@plane/services";
import { Button } from "@makeplane/propel/components/button";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { AddOutline, ChevronDownOutline, CloseOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { Select } from "@plane/blocks/select";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
// components
import { MemberSelect } from "@/components/dropdowns/member/member-select";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions } from "@/hooks/store/user";
import { usePermissionErrorMessage } from "@/hooks/use-workspace-roles";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: () => void;
  projectId: string;
  workspaceSlug: string;
};

type member = {
  role: EUserPermissions;
  member_id: string;
  is_system_engineer?: boolean;
};

type FormValues = {
  members: member[];
};

type TRoleOption = {
  key: EUserPermissions;
  label: string;
};

const defaultValues: FormValues = {
  members: [
    {
      role: 5,
      member_id: "",
    },
  ],
};

export const SendProjectInvitationModal = observer(function SendProjectInvitationModal(props: Props) {
  const { isOpen, onClose, onSuccess, projectId, workspaceSlug } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { getProjectAbilities, isDirectoryProject } = useUserPermissions();
  const {
    project: { getProjectMemberDetails, bulkAddMembersToProject },
    workspace: { workspaceMemberIds, getWorkspaceMemberDetails },
  } = useMember();
  // hooks
  const getErrorMessage = usePermissionErrorMessage();
  // form info
  const {
    formState: { errors, isSubmitting },
    watch,
    setValue,
    reset,
    handleSubmit,
    control,
  } = useForm<FormValues>();
  const { fields, append, remove } = useFieldArray({
    control,
    name: "members",
  });
  // derived values
  const { canManageLeads, canManageEngineers } = getProjectAbilities(workspaceSlug, projectId);
  /** The roles this person can get from this user, the highest first. */
  const getRoleOptions = (memberId: string): TRoleOption[] => {
    const workspaceRole = Number(getWorkspaceMemberDetails(memberId)?.role ?? EUserPermissions.MEMBER);
    return getAssignableProjectRoles(canManageLeads)
      .filter((role) => {
        if (workspaceRole === EUserPermissions.GUEST) return Number(role) === EUserPermissions.GUEST;
        // a platform admin who is in a project always leads it
        if (workspaceRole === EUserPermissions.ADMIN) return Number(role) === EUserPermissions.ADMIN;
        return true;
      })
      .map((role) => ({ key: role as number as EUserPermissions, label: t(PROJECT_ROLE_DETAILS[role].i18n_title) }));
  };

  const canNameEngineer = (memberId: string, role: EUserPermissions) =>
    canManageEngineers && !!memberId && Number(role) >= EUserPermissions.MEMBER;

  const uninvitedPeople =
    workspaceMemberIds?.filter((userId) => {
      if (!getWorkspaceMemberDetails(userId)?.member) return false;
      const projectMemberDetails = getProjectMemberDetails(userId, projectId);
      const isInvited = projectMemberDetails?.member.id && projectMemberDetails?.original_role;
      return !isInvited && getRoleOptions(userId).length > 0;
    }) ?? [];

  const onSubmit = async (formData: FormValues) => {
    if (!workspaceSlug || !projectId || isSubmitting) return;

    const members = formData.members.map(({ member_id, role, is_system_engineer }) => ({
      member_id,
      role,
      is_system_engineer: (canNameEngineer(member_id, role) && is_system_engineer) || undefined,
    }));

    try {
      await bulkAddMembersToProject(workspaceSlug.toString(), projectId.toString(), { members });
      if (onSuccess) onSuccess();
      onClose();
      setToast({
        title: "Success!",
        type: "success",
        message: "Members added successfully.",
      });
    } catch (error) {
      setToast({ type: "error", title: t("toast.error"), message: getErrorMessage(error) });
    } finally {
      reset(defaultValues);
    }
  };

  const handleClose = () => {
    onClose();

    const timeout = setTimeout(() => {
      reset(defaultValues);
      clearTimeout(timeout);
    }, 500);
  };

  const appendField = () => {
    append({
      role: 5,
      member_id: "",
    });
  };

  useEffect(() => {
    if (fields.length === 0) {
      append([
        {
          role: 5,
          member_id: "",
        },
      ]);
    }
  }, [fields, append]);

  const handleMemberChange = (index: number, memberId: string, onChange: (val: string) => void) => {
    onChange(memberId);
    // start with the role that the person has in the workspace, or else the highest one that can be given
    const options = getRoleOptions(memberId);
    const workspaceRole = Number(getWorkspaceMemberDetails(memberId)?.role ?? EUserPermissions.GUEST);
    const role = options.find(({ key }) => Number(key) === workspaceRole) ?? options[0];
    setValue(`members.${index}.role`, role.key);
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      <DialogContent size="md">
        <form onSubmit={handleSubmit(onSubmit)} className="flex min-h-0 flex-1 flex-col">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{t("project_settings.members.invite_members.title")}</DialogTitle>
                <DialogDescription>
                  {isDirectoryProject(workspaceSlug, projectId)
                    ? t("workspace_settings.settings.directory.project.added_by_hand")
                    : t("project_settings.members.invite_members.sub_heading")}
                </DialogDescription>
              </DialogHeading>
            </DialogHeader>
            <DialogBody>
              <div className="space-y-4">
                {fields.map((field, index) => (
                  <div
                    key={field.id}
                    className="group mb-1 flex w-full items-start justify-between gap-x-4 text-body-xs-regular"
                  >
                    <div className="flex w-full grow flex-col gap-1">
                      <Controller
                        control={control}
                        name={`members.${index}.member_id`}
                        rules={{ required: "Please select a member" }}
                        render={({ field: { value, onChange } }) => (
                          <MemberSelect
                            value={value || null}
                            onChange={(val: string) => handleMemberChange(index, val, onChange)}
                            variant="select-lg"
                            memberIds={uninvitedPeople}
                            placeholder={t("project_settings.members.choose_member")}
                          />
                        )}
                      />
                      {errors.members && errors.members[index]?.member_id && (
                        <span className="px-1 text-body-xs-regular text-danger-primary">
                          {errors.members[index]?.member_id?.message}
                        </span>
                      )}
                      {canNameEngineer(watch(`members.${index}.member_id`), watch(`members.${index}.role`)) && (
                        <Controller
                          control={control}
                          name={`members.${index}.is_system_engineer`}
                          render={({ field: { value, onChange } }) => (
                            <CheckboxField
                              size="md"
                              label={t("project_role_details.system_engineer.title")}
                              description={t("project_role_details.system_engineer.description")}
                              checked={!!value}
                              onCheckedChange={onChange}
                            />
                          )}
                        />
                      )}
                    </div>

                    <div className="flex shrink-0 items-center justify-between gap-2">
                      <div className="flex flex-col gap-1">
                        <Controller
                          name={`members.${index}.role`}
                          control={control}
                          rules={{ required: "Select Role" }}
                          render={({ field: { value, onChange } }) => {
                            const roleOptions = getRoleOptions(watch(`members.${index}.member_id`));
                            return (
                              <div className="w-32">
                                <Select<TRoleOption>
                                  getValues={() => roleOptions}
                                  value={roleOptions.find((role) => role.key === value) ?? null}
                                  onChange={(key) => onChange(parseInt(key))}
                                  getOptionValue={(role) => String(role.key)}
                                  getOptionLabel={(role) => role.label}
                                  placeholder="Select role"
                                  showSearch={false}
                                  pinSelected={false}
                                >
                                  <Select.Trigger<TRoleOption>
                                    variant="pill-md"
                                    appendIcon={<ChevronDownOutline />}
                                    tooltip={{ emptyContent: "Select role" }}
                                  >
                                    <span className="min-w-0 grow truncate text-left capitalize">
                                      {t(PROJECT_ROLE_DETAILS[value].i18n_title)}
                                    </span>
                                  </Select.Trigger>
                                </Select>
                              </div>
                            );
                          }}
                        />
                        {errors.members && errors.members[index]?.role && (
                          <span className="px-1 text-body-xs-regular text-danger-primary">
                            {errors.members[index]?.role?.message}
                          </span>
                        )}
                      </div>

                      {fields.length > 1 && (
                        <div className="flex-item flex w-6">
                          <button
                            type="button"
                            aria-label={t("remove")}
                            className="place-items-center self-center rounded-sm"
                            onClick={() => remove(index)}
                          >
                            <CloseOutline className="h-4 w-4 text-secondary" />
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <div className="flex w-full items-center justify-between gap-2">
              <button
                type="button"
                className="flex items-center gap-2 bg-transparent py-2 pr-3 text-body-xs-medium text-accent-primary outline-accent-strong"
                onClick={appendField}
              >
                <AddOutline className="h-4 w-4" />
                {t("common.add_more")}
              </button>
              <div className="flex items-center gap-2">
                <Button variant="secondary" size="md" stretch="auto" label={t("cancel")} onClick={handleClose} />
                <Button
                  variant="primary"
                  size="md"
                  stretch="auto"
                  type="submit"
                  label={
                    isSubmitting
                      ? `${fields && fields.length > 1 ? `${t("add_members")}...` : `${t("add_member")}...`}`
                      : `${fields && fields.length > 1 ? t("add_members") : t("add_member")}`
                  }
                  loading={isSubmitting}
                />
              </div>
            </div>
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
});
