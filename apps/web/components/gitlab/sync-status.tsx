/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { Gitlab } from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TGitlabProjectSync } from "@plane/types";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// hooks
import { useDateTimeFormat } from "@/hooks/use-date-time-format";
import { getGitlabErrorMessage, gitlabService } from "@/hooks/use-gitlab";

type Props = {
  workspaceSlug: string;
  projectId: string;
  sync: TGitlabProjectSync;
  /** Without it, the sync can only be started, not stopped. */
  onStopped?: () => void;
};

export function GitlabSyncStatus(props: Props) {
  const { workspaceSlug, projectId, sync, onStopped } = props;
  // states
  const [isRunning, setIsRunning] = useState(false);
  const [isStopOpen, setIsStopOpen] = useState(false);
  const [isStopping, setIsStopping] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const formatDateTime = useDateTimeFormat();
  // derived values
  const lastSynced = sync.last_synced_at
    ? t("project_settings.gitlab.status.last_synced", {
        time: formatDateTime(sync.last_synced_at),
      })
    : t("project_settings.gitlab.status.never_synced");

  const handleRun = async () => {
    setIsRunning(true);
    try {
      await gitlabService.runProjectSync(workspaceSlug, projectId);
      setToast({
        type: "success",
        title: t("project_settings.gitlab.toast.started"),
        message: t("project_settings.gitlab.toast.started_message"),
      });
    } catch (error) {
      setToast({
        type: "error",
        title: t("project_settings.gitlab.toast.run_error"),
        message: getGitlabErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsRunning(false);
    }
  };

  const handleStop = async () => {
    setIsStopping(true);
    try {
      await gitlabService.stopProjectSync(workspaceSlug, projectId);
      onStopped?.();
      setIsStopOpen(false);
      setToast({ type: "success", title: t("project_settings.gitlab.toast.stopped") });
    } catch (error) {
      setToast({
        type: "error",
        title: t("project_settings.gitlab.toast.stop_error"),
        message: getGitlabErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsStopping(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <ConfirmDialog
        isOpen={isStopOpen}
        handleClose={() => setIsStopOpen(false)}
        handleSubmit={handleStop}
        isSubmitting={isStopping}
        title={t("project_settings.gitlab.stop.title")}
        content={t("project_settings.gitlab.stop.description")}
        primaryButtonText={{
          default: t("project_settings.gitlab.stop.button"),
          loading: t("project_settings.gitlab.stop.loading"),
        }}
      />
      <SettingsBoxedControlItem
        icon={<Gitlab className="size-5" />}
        title={sync.source_path}
        titleAccessory={
          <Badge
            size="sm"
            variant={sync.is_active ? "success" : "neutral"}
            label={
              sync.is_active ? t("project_settings.gitlab.status.active") : t("project_settings.gitlab.status.stopped")
            }
          />
        }
        description={lastSynced}
        control={
          sync.is_active ? (
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                label={t("project_settings.gitlab.run")}
                loading={isRunning}
                onClick={() => void handleRun()}
              />
              {onStopped && (
                <Button
                  variant="danger-outline"
                  size="md"
                  stretch="auto"
                  label={t("project_settings.gitlab.stop.button")}
                  onClick={() => setIsStopOpen(true)}
                />
              )}
            </div>
          ) : undefined
        }
      />
      {sync.last_error && (
        <Banner
          placement="inline"
          variant="danger"
          title={t("project_settings.gitlab.status.last_error")}
          description={sync.last_error}
        />
      )}
    </div>
  );
}
