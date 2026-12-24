/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId, useState } from "react";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Switch } from "@makeplane/propel/components/switch";
import {
  AddOutline,
  ClockOutline,
  EditOutline,
  NewTabOutline,
  SyncOutline,
  TimeTrackingOutline,
  WorkItemsOutline,
} from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { formatGitlabDuration } from "@plane/services";
import type { TGitlabWorkItemPayload } from "@plane/types";
// components
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { IssueDetailSidebarGroup } from "@/components/issues/issue-detail/sidebar-group";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { getGitlabErrorMessage, gitlabService, useGitlabWorkItem, useGitlabWorkItemSync } from "@/hooks/use-gitlab";
// local imports
import { GitlabDurationForm, parseEstimate, parseTimeToAdd } from "./duration-form";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  disabled: boolean;
};

/** Whether a work item syncs with GitLab, its issue there and the time tracking. Renders nothing in a project that does not sync. */
export function GitlabWorkItemProperties(props: Props) {
  const { workspaceSlug, projectId, issueId, disabled } = props;
  // states
  const [openForm, setOpenForm] = useState<"estimate" | "time_spent" | null>(null);
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
  const [isSwitching, setIsSwitching] = useState(false);
  const statusId = useId();
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const {
    activity: { fetchActivities },
  } = useIssueDetail();
  // fetching
  const { data: sync, mutate: mutateSync } = useGitlabWorkItemSync(workspaceSlug, projectId, issueId);
  const { data: gitlabIssue, mutate } = useGitlabWorkItem(
    workspaceSlug,
    projectId,
    issueId,
    // the server has to know first that it syncs again
    Boolean(sync?.enabled && sync.url) && !isSwitching
  );

  if (!sync) return null;

  // derived values
  const canSwitch = !disabled && sync.can_change;
  const status = sync.enabled
    ? !sync.is_linked && canSwitch && t("issue.gitlab.pending")
    : t("issue.gitlab.only_in_beehive");

  const closeForm = () => setOpenForm(null);

  const save = async (data: TGitlabWorkItemPayload) => {
    const saved = await gitlabService.updateWorkItem(workspaceSlug, projectId, issueId, data);
    await mutate(saved, { revalidate: false });
    closeForm();
  };

  const switchSync = async (enabled: boolean) => {
    closeForm();
    setIsSwitching(true);
    try {
      await mutateSync(gitlabService.updateWorkItemSync(workspaceSlug, projectId, issueId, enabled), {
        optimisticData: { ...sync, enabled },
        rollbackOnError: true,
        revalidate: false,
      });
      fetchActivities(workspaceSlug, projectId, issueId).catch(() => undefined);
    } catch (error) {
      setToast({
        type: "error",
        title: t("issue.gitlab.sync_error"),
        message: getGitlabErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsSwitching(false);
    }
  };

  const handleSwitch = (enabled: boolean) => {
    // not disabled meanwhile, which would take the focus away
    if (isSwitching) return;
    if (!enabled && sync.is_linked) setIsConfirmOpen(true);
    else void switchSync(enabled);
  };

  const formatTime = (seconds: number) => (seconds ? formatGitlabDuration(seconds) : t("common.none"));

  return (
    <>
      <ConfirmDialog
        variant="warning"
        isOpen={isConfirmOpen}
        handleClose={() => setIsConfirmOpen(false)}
        handleSubmit={() => {
          setIsConfirmOpen(false);
          void switchSync(false);
        }}
        isSubmitting={false}
        title={t("issue.gitlab.stop.title")}
        content={t("issue.gitlab.stop.description")}
        primaryButtonText={{ default: t("project_settings.gitlab.stop.button") }}
      />
      <div className="w-full border-t border-subtle" />

      {/* i18n-ignore: product name */}
      <IssueDetailSidebarGroup label="GitLab">
        <SidebarPropertyListItem icon={SyncOutline} label={t("issue.gitlab.sync")} childrenClassName="gap-2 pl-2.5">
          <Switch
            size="sm"
            checked={sync.enabled}
            onCheckedChange={handleSwitch}
            disabled={!canSwitch}
            aria-label={t("issue.gitlab.sync")}
            aria-describedby={status ? statusId : undefined}
          />
          {status && (
            <span id={statusId} className="min-w-0 text-body-xs-regular text-secondary">
              {status}
            </span>
          )}
        </SidebarPropertyListItem>

        {sync.url && (
          <SidebarPropertyListItem icon={WorkItemsOutline} label={t("issue.gitlab.issue")} childrenClassName="pl-2.5">
            <a
              href={sync.url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 text-body-xs-medium text-accent-primary hover:text-accent-secondary"
            >
              {t("issue.gitlab.open")}
              <NewTabOutline className="size-3.5 shrink-0" />
            </a>
          </SidebarPropertyListItem>
        )}

        {gitlabIssue && (
          <>
            <SidebarPropertyListItem
              icon={TimeTrackingOutline}
              label={t("issue.gitlab.time_estimate")}
              childrenClassName="pl-2.5"
            >
              <span className="text-body-xs-regular text-primary">{formatTime(gitlabIssue.time_estimate)}</span>
              {!disabled && openForm !== "estimate" && (
                <IconButton
                  variant="ghost"
                  size="sm"
                  aria-label={t("issue.gitlab.edit_estimate")}
                  icon={<Icon icon={EditOutline} />}
                  onClick={() => setOpenForm("estimate")}
                />
              )}
            </SidebarPropertyListItem>
            {!disabled && openForm === "estimate" && (
              <GitlabDurationForm
                name="gitlab-time-estimate"
                label={t("issue.gitlab.edit_estimate")}
                hint={t("issue.gitlab.estimate_hint")}
                submitLabel={t("save")}
                defaultValue={gitlabIssue.time_estimate ? formatGitlabDuration(gitlabIssue.time_estimate) : ""}
                parse={parseEstimate}
                onSubmit={(seconds) => save({ time_estimate: seconds })}
                onCancel={closeForm}
              />
            )}

            <SidebarPropertyListItem
              icon={ClockOutline}
              label={t("issue.gitlab.time_spent")}
              childrenClassName="pl-2.5"
            >
              <span className="text-body-xs-regular text-primary">{formatTime(gitlabIssue.time_spent)}</span>
              {!disabled && openForm !== "time_spent" && (
                <IconButton
                  variant="ghost"
                  size="sm"
                  aria-label={t("issue.gitlab.add_time_spent")}
                  icon={<Icon icon={AddOutline} />}
                  onClick={() => setOpenForm("time_spent")}
                />
              )}
            </SidebarPropertyListItem>
            {!disabled && openForm === "time_spent" && (
              <GitlabDurationForm
                name="gitlab-time-spent"
                label={t("issue.gitlab.add_time_spent")}
                hint={t("issue.gitlab.time_spent_hint")}
                submitLabel={t("add")}
                parse={parseTimeToAdd}
                onSubmit={(seconds) => save({ add_time_spent: seconds })}
                onCancel={closeForm}
              />
            )}
          </>
        )}
      </IssueDetailSidebarGroup>
    </>
  );
}
