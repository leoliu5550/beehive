/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { Switch } from "@makeplane/propel/components/switch";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TGitlabProjectSync } from "@plane/types";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// hooks
import { getGitlabErrorMessage, gitlabService } from "@/hooks/use-gitlab";

type Props = {
  workspaceSlug: string;
  projectId: string;
  sync: TGitlabProjectSync;
  onSaved: (sync: TGitlabProjectSync) => Promise<unknown>;
};

/** Whether new work items sync unless their creator chooses otherwise. Saved at once. */
export function GitlabNewItemsDefault(props: Props) {
  const { workspaceSlug, projectId, sync, onSaved } = props;
  // states
  /** What is being saved, shown before the server has answered. */
  const [pending, setPending] = useState<boolean | null>(null);
  // plane hooks
  const { t } = useTranslation();

  const handleChange = async (value: boolean) => {
    // not disabled meanwhile, which would take the focus away
    if (pending !== null) return;
    setPending(value);
    try {
      await onSaved(await gitlabService.updateNewItemsDefault(workspaceSlug, projectId, value));
    } catch (error) {
      setToast({
        type: "error",
        title: t("project_settings.gitlab.toast.save_error"),
        message: getGitlabErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setPending(null);
    }
  };

  return (
    <SettingsBoxedControlItem
      title={t("project_settings.gitlab.new_items.label")}
      description={t("project_settings.gitlab.new_items.description")}
      control={
        <Switch
          size="sm"
          checked={pending ?? sync.sync_new_items_by_default}
          onCheckedChange={(value) => void handleChange(value)}
          aria-label={t("project_settings.gitlab.new_items.label")}
        />
      }
    />
  );
}
