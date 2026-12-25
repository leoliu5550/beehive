/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Gitlab } from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { getGitlabTokenOwner } from "@plane/services";
import type { TGitlabConnection } from "@plane/types";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// hooks
import { getGitlabErrorMessage, gitlabService } from "@/hooks/use-gitlab";
// local imports
import { GitlabConnectionForm } from "./connection-form";

type Props = {
  workspaceSlug: string;
  projectId: string;
  connection: TGitlabConnection;
  isReadOnly: boolean;
  onChanged: (connection: TGitlabConnection | null) => void;
};

/** The GitLab server that a project is connected to. */
export function GitlabConnectionSettings(props: Props) {
  const { workspaceSlug, projectId, connection, isReadOnly, onChanged } = props;
  // states
  const [isEditing, setIsEditing] = useState(false);
  const [isDisconnectOpen, setIsDisconnectOpen] = useState(false);
  const [isDisconnecting, setIsDisconnecting] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // derived values
  const tokenOwner = getGitlabTokenOwner(connection.gitlab_username);

  const handleDisconnect = async () => {
    setIsDisconnecting(true);
    try {
      await gitlabService.deleteConnection(workspaceSlug, projectId);
      setToast({ type: "success", title: t("project_settings.gitlab.connection.toast.disconnected") });
      onChanged(null);
    } catch (err) {
      setToast({
        type: "error",
        title: t("project_settings.gitlab.connection.toast.disconnect_error"),
        message: getGitlabErrorMessage(err) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsDisconnecting(false);
    }
  };

  return (
    <>
      <ConfirmDialog
        isOpen={isDisconnectOpen}
        handleClose={() => setIsDisconnectOpen(false)}
        handleSubmit={handleDisconnect}
        isSubmitting={isDisconnecting}
        title={t("project_settings.gitlab.connection.disconnect.title")}
        content={t("project_settings.gitlab.connection.disconnect.description")}
        primaryButtonText={{
          default: t("project_settings.gitlab.connection.disconnect.button"),
          loading: t("project_settings.gitlab.connection.disconnect.loading"),
        }}
      />
      <SettingsBoxedControlItem
        icon={<Gitlab className="size-5" />}
        title={connection.url}
        description={
          tokenOwner
            ? t(`project_settings.gitlab.connection.connected_with.${tokenOwner}`)
            : t("project_settings.gitlab.connection.connected_as", { username: connection.gitlab_username })
        }
        control={
          isReadOnly ? undefined : (
            <div className="flex items-center gap-2">
              {!isEditing && (
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  label={t("project_settings.gitlab.connection.edit")}
                  onClick={() => setIsEditing(true)}
                />
              )}
              <Button
                variant="danger-outline"
                size="md"
                stretch="auto"
                label={t("project_settings.gitlab.connection.disconnect.button")}
                onClick={() => setIsDisconnectOpen(true)}
              />
            </div>
          )
        }
        footer={
          isEditing ? (
            <GitlabConnectionForm
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              connection={connection}
              onSaved={(saved) => {
                setIsEditing(false);
                onChanged(saved);
              }}
              onCancel={() => setIsEditing(false)}
            />
          ) : undefined
        }
      />
    </>
  );
}
