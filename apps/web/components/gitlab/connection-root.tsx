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
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// hooks
import { getGitlabErrorMessage, gitlabService, useGitlabConnection } from "@/hooks/use-gitlab";
// local imports
import { GitlabConnectionForm } from "./connection-form";
import { GitlabLoadError } from "./load-error";

type Props = {
  workspaceSlug: string;
};

export function GitlabConnectionRoot(props: Props) {
  const { workspaceSlug } = props;
  // states
  const [isEditing, setIsEditing] = useState(false);
  const [isDisconnectOpen, setIsDisconnectOpen] = useState(false);
  const [isDisconnecting, setIsDisconnecting] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // data
  const { data: connection, error, mutate } = useGitlabConnection(workspaceSlug);

  const handleDisconnect = async () => {
    setIsDisconnecting(true);
    try {
      await gitlabService.deleteConnection(workspaceSlug);
      void mutate(null, { revalidate: false });
      setIsEditing(false);
      setIsDisconnectOpen(false);
      setToast({ type: "success", title: t("workspace_settings.settings.gitlab.toast.disconnected") });
    } catch (err) {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.gitlab.toast.disconnect_error"),
        message: getGitlabErrorMessage(err) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsDisconnecting(false);
    }
  };

  if (connection === undefined) {
    if (error)
      return (
        <GitlabLoadError
          title={t("workspace_settings.settings.gitlab.load_error")}
          error={error}
          onRetry={() => void mutate()}
        />
      );
    return (
      <Loader>
        <Loader.Item height="72px" />
      </Loader>
    );
  }

  if (!connection)
    return (
      <GitlabConnectionForm
        workspaceSlug={workspaceSlug}
        connection={null}
        onSaved={(saved) => void mutate(saved, { revalidate: false })}
      />
    );

  return (
    <>
      <ConfirmDialog
        isOpen={isDisconnectOpen}
        handleClose={() => setIsDisconnectOpen(false)}
        handleSubmit={handleDisconnect}
        isSubmitting={isDisconnecting}
        title={t("workspace_settings.settings.gitlab.disconnect.title")}
        content={t("workspace_settings.settings.gitlab.disconnect.description")}
        primaryButtonText={{
          default: t("workspace_settings.settings.gitlab.disconnect.button"),
          loading: t("workspace_settings.settings.gitlab.disconnect.loading"),
        }}
      />
      <SettingsBoxedControlItem
        icon={<Gitlab className="size-5" />}
        title={connection.url}
        description={t("workspace_settings.settings.gitlab.connected_as", { username: connection.gitlab_username })}
        control={
          <div className="flex items-center gap-2">
            {!isEditing && (
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                label={t("workspace_settings.settings.gitlab.edit")}
                onClick={() => setIsEditing(true)}
              />
            )}
            <Button
              variant="danger-outline"
              size="md"
              stretch="auto"
              label={t("workspace_settings.settings.gitlab.disconnect.button")}
              onClick={() => setIsDisconnectOpen(true)}
            />
          </div>
        }
        footer={
          isEditing ? (
            <GitlabConnectionForm
              workspaceSlug={workspaceSlug}
              connection={connection}
              onSaved={(saved) => {
                void mutate(saved, { revalidate: false });
                setIsEditing(false);
              }}
              onCancel={() => setIsEditing(false)}
            />
          ) : undefined
        }
      />
    </>
  );
}
