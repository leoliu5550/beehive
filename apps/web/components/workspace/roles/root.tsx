/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { Badge } from "@makeplane/propel/components/badge";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { TickOutline } from "@makeplane/propel/icons";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { ROLE_DETAILS, WORKSPACE_RIGHTS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { getRoleName } from "@plane/services";
import type { TWorkspaceRole } from "@plane/types";
import { EUserWorkspaceRoles } from "@plane/types";
// components
import { PeopleButton } from "@/components/directory/people-button";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { usePermissionErrorMessage, useWorkspaceRoles, workspaceRoleService } from "@/hooks/use-workspace-roles";
// local imports
import { RolePeopleDialog } from "./people-dialog";
import { WorkspaceRoleDialog } from "./role-dialog";

const FIXED_ROLES = [EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER, EUserWorkspaceRoles.GUEST];

type Props = {
  workspaceSlug: string;
  /** Otherwise the roles can only be read. */
  canEdit: boolean;
  onChanged: () => void;
};

/** The roles of the company: the fixed ones, and those with rights to choose. */
export const WorkspaceRolesRoot = observer(function WorkspaceRolesRoot(props: Props) {
  const { workspaceSlug, canEdit, onChanged } = props;
  // states
  /** The role in the dialog, `null` for a new one. */
  const [edited, setEdited] = useState<TWorkspaceRole | null | undefined>();
  /** The role whose people are shown. */
  const [opened, setOpened] = useState<TWorkspaceRole | null>(null);
  const [deleted, setDeleted] = useState<TWorkspaceRole | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const getErrorMessage = usePermissionErrorMessage();
  // store hooks
  const { workspaceInfoBySlug } = useUserPermissions();
  // derived values
  const isDirectoryEnabled = !!workspaceInfoBySlug(workspaceSlug)?.directory_enabled;
  // data
  const { data: roles, error, mutate } = useWorkspaceRoles(workspaceSlug);

  const groupsDecide = t("workspace_settings.settings.directory.groups_decide_projects");

  const refresh = () => {
    void mutate();
    onChanged();
  };

  const handleDelete = async () => {
    if (!deleted) return;
    setIsDeleting(true);
    try {
      await workspaceRoleService.remove(workspaceSlug, deleted.id);
      setToast({ type: "success", title: t("workspace_settings.settings.roles.deleted") });
      refresh();
    } catch (err) {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.roles.delete_error"),
        message: getErrorMessage(err),
      });
      void mutate();
    } finally {
      setIsDeleting(false);
      setDeleted(null);
    }
  };

  const renderRole = (role: TWorkspaceRole) => {
    const name = getRoleName(role, t);
    return (
      <li key={role.id} className="flex flex-col gap-3 px-4 py-4">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex min-w-0 flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              <h5 className="text-body-sm-semibold break-words text-primary">{name}</h5>
              {role.member_count > 0 ? (
                <PeopleButton count={role.member_count} name={name} onClick={() => setOpened(role)} />
              ) : (
                <Badge
                  size="sm"
                  variant="neutral"
                  label={t("workspace_settings.settings.roles.people", { count: role.member_count })}
                />
              )}
            </div>
            {role.description && <p className="text-body-xs-regular break-words text-secondary">{role.description}</p>}
          </div>
          {canEdit && (
            <div className="flex shrink-0 items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                stretch="auto"
                label={t("edit")}
                aria-label={`${t("edit")}: ${name}`}
                onClick={() => setEdited(role)}
              />
              <Button
                variant="danger-outline"
                size="sm"
                stretch="auto"
                label={t("delete")}
                aria-label={`${t("delete")}: ${name}`}
                onClick={() => setDeleted(role)}
              />
            </div>
          )}
        </div>
        {role.rights.length === 0 ? (
          <p className="text-body-xs-regular text-tertiary">{t("workspace_settings.settings.roles.no_rights")}</p>
        ) : (
          <ul
            className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2"
            aria-label={t("workspace_settings.settings.roles.rights_label")}
          >
            {role.rights.map((right) => (
              <li key={right} className="flex items-start gap-2 text-body-xs-regular text-secondary">
                <TickOutline className="mt-0.5 size-3.5 shrink-0 text-tertiary" aria-hidden />
                <span className="min-w-0">
                  {WORKSPACE_RIGHTS[right] ? t(WORKSPACE_RIGHTS[right].i18n_title) : right}
                  {right === "projects.join" && isDirectoryEnabled && (
                    <span className="block text-tertiary">{groupsDecide}</span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </li>
    );
  };

  const renderRoles = () => {
    if (!roles && error)
      return (
        <Banner
          placement="inline"
          variant="danger"
          title={t("workspace_settings.settings.roles.load_error")}
          actions={
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              label={t("common.retry")}
              onClick={() => void mutate()}
            />
          }
        />
      );
    if (!roles)
      return (
        <Loader>
          <Loader.Item height="200px" />
        </Loader>
      );
    if (roles.length === 0)
      return <p className="text-body-sm-regular text-tertiary">{t("workspace_settings.settings.roles.empty")}</p>;
    return (
      <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle bg-layer-2">
        {roles.map(renderRole)}
      </ul>
    );
  };

  const isDeletedInUse = !!deleted && deleted.member_count > 0;

  return (
    <>
      {edited !== undefined && (
        <WorkspaceRoleDialog
          workspaceSlug={workspaceSlug}
          isDirectoryEnabled={isDirectoryEnabled}
          role={edited}
          onSaved={refresh}
          onClose={() => setEdited(undefined)}
        />
      )}
      {opened && <RolePeopleDialog workspaceSlug={workspaceSlug} role={opened} onClose={() => setOpened(null)} />}
      <ConfirmDialog
        isOpen={!!deleted}
        handleClose={() => setDeleted(null)}
        handleSubmit={handleDelete}
        isSubmitting={isDeleting}
        isDisabled={isDeletedInUse}
        title={t("workspace_settings.settings.roles.delete_title", { role: deleted ? getRoleName(deleted, t) : "" })}
        content={
          isDeletedInUse
            ? t("workspace_settings.settings.roles.in_use", { count: deleted.member_count })
            : t("workspace_settings.settings.roles.delete_description")
        }
      />
      <section className="flex flex-col gap-4">
        <SettingsHeading
          variant="h5"
          title={t("workspace_settings.settings.roles.fixed")}
          description={t("workspace_settings.settings.roles.fixed_description")}
        />
        <dl className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
          {FIXED_ROLES.map((role) => (
            <div key={role} className="flex flex-col gap-1 px-4 py-3">
              <dt className="text-body-sm-semibold text-primary">{t(ROLE_DETAILS[role].i18n_title)}</dt>
              <dd className="text-body-xs-regular text-secondary">{t(ROLE_DETAILS[role].i18n_description)}</dd>
              {role === EUserWorkspaceRoles.ADMIN && isDirectoryEnabled && (
                <dd className="text-body-xs-regular text-secondary">{groupsDecide}</dd>
              )}
            </div>
          ))}
        </dl>
      </section>
      <section className="flex flex-col gap-4">
        <SettingsHeading
          variant="h5"
          title={t("workspace_settings.settings.roles.custom")}
          description={t("workspace_settings.settings.roles.custom_description")}
          control={
            canEdit ? (
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label={t("workspace_settings.settings.roles.create")}
                onClick={() => setEdited(null)}
              />
            ) : undefined
          }
        />
        {renderRoles()}
      </section>
    </>
  );
});
