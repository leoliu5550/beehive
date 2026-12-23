/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import {
  AddOutline,
  ClockOutline,
  EditOutline,
  NewTabOutline,
  TimeTrackingOutline,
  WorkItemsOutline,
} from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { formatGitlabDuration } from "@plane/services";
import type { TGitlabWorkItemPayload } from "@plane/types";
// components
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { IssueDetailSidebarGroup } from "@/components/issues/issue-detail/sidebar-group";
// hooks
import { gitlabService, useGitlabWorkItem } from "@/hooks/use-gitlab";
// local imports
import { GitlabDurationForm, parseEstimate, parseTimeToAdd } from "./duration-form";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  disabled: boolean;
};

/** The GitLab issue of a work item and its time tracking. Renders nothing unless there is one. */
export function GitlabWorkItemProperties(props: Props) {
  const { workspaceSlug, projectId, issueId, disabled } = props;
  // states
  const [openForm, setOpenForm] = useState<"estimate" | "time_spent" | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // fetching
  const { data: gitlabIssue, mutate } = useGitlabWorkItem(workspaceSlug, projectId, issueId);

  if (!gitlabIssue) return null;

  const closeForm = () => setOpenForm(null);

  const save = async (data: TGitlabWorkItemPayload) => {
    const saved = await gitlabService.updateWorkItem(workspaceSlug, projectId, issueId, data);
    await mutate(saved, { revalidate: false });
    closeForm();
  };

  const formatTime = (seconds: number) => (seconds ? formatGitlabDuration(seconds) : t("common.none"));

  return (
    <>
      <div className="w-full border-t border-subtle" />

      {/* i18n-ignore: product name */}
      <IssueDetailSidebarGroup label="GitLab">
        <SidebarPropertyListItem icon={WorkItemsOutline} label={t("issue.gitlab.issue")} childrenClassName="pl-2.5">
          <a
            href={gitlabIssue.web_url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 text-body-xs-medium text-accent-primary hover:text-accent-secondary"
          >
            {t("issue.gitlab.open")}
            <NewTabOutline className="size-3.5 shrink-0" />
          </a>
        </SidebarPropertyListItem>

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

        <SidebarPropertyListItem icon={ClockOutline} label={t("issue.gitlab.time_spent")} childrenClassName="pl-2.5">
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
      </IssueDetailSidebarGroup>
    </>
  );
}
