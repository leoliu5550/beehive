/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import {
  ClockOutline,
  CompletedAtOutline,
  CreatedAtOutline,
  CyclesOutline,
  EstimateOutline,
  LabelsOutline,
  ModuleOutline,
  ParentOutline,
  UpdatedAtOutline,
  UserOutline,
} from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { calculateTimeAgo, cn, renderFormattedDate } from "@plane/utils";
// components
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { EstimateSelect } from "@/components/dropdowns/estimate/estimate-select";
import { GitlabWorkItemProperties } from "@/components/gitlab/work-item-properties";
import { EstimatedHoursSelect } from "@/components/issues/hours/estimated-hours-select";
import { WorkItemHoursDetails } from "@/components/issues/hours/hours-details";
import { IssueParentSelectRoot } from "@/components/issues/parent-select-root";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useWorkItemCreatorName } from "@/hooks/use-user-details";
import { useSuggestTargetDate } from "@/hooks/use-suggest-target-date";
// local imports
import { IssueCycleSelect } from "./cycle-select";
import { IssueLabel } from "./label";
import { IssueModuleSelect } from "./module-select";
import type { TIssueOperations } from "./root";
import { IssueDetailSidebarGroup } from "./sidebar-group";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  issueOperations: TIssueOperations;
  disabled: boolean;
  /** Show "Updated <time ago>" beside the Properties title (detail page). */
  showUpdatedMeta?: boolean;
};

const AUDIT_DATE_FORMAT = "MMM d, yyyy h:mma";

const formatAuditDate = (date: string | null | undefined) =>
  date ? renderFormattedDate(new Date(date), AUDIT_DATE_FORMAT) : undefined;

/**
 * Work item properties shared by the detail page sidebar and the peek overview: grouped into
 * collapsible "Details" and "Project structure" sections, followed by created/updated metadata.
 */
export const IssueDetailSidebarSections = observer(function IssueDetailSidebarSections(props: Props) {
  const { workspaceSlug, projectId, issueId, issueOperations, disabled, showUpdatedMeta = false } = props;
  // hooks
  const { t } = useTranslation();
  const { getProjectById } = useProject();
  const { getStateById } = useProjectState();
  const { areEstimateEnabledByProjectId } = useProjectEstimates();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const getSuggestedTargetDate = useSuggestTargetDate(workspaceSlug);
  // derived values
  const issue = getIssueById(issueId);
  const stateGroup = getStateById(issue?.state_id)?.group;
  const isDone = !!issue?.archived_at || stateGroup === "completed" || stateGroup === "cancelled";
  const createdByName = useWorkItemCreatorName(issue);
  if (!issue) return null;

  const projectDetails = getProjectById(issue.project_id);
  const hasProjectStructureProperties = !!projectDetails?.cycle_view || !!projectDetails?.module_view;

  const auditRows = [
    createdByName ? { key: "created_by", icon: UserOutline, text: `${t("common.created_by")} ${createdByName}` } : null,
    formatAuditDate(issue.created_at)
      ? {
          key: "created_on",
          icon: CreatedAtOutline,
          text: `${t("common.created_on")} ${formatAuditDate(issue.created_at)}`,
        }
      : null,
    formatAuditDate(issue.updated_at)
      ? {
          key: "updated_on",
          icon: UpdatedAtOutline,
          text: `${t("common.updated_on")} ${formatAuditDate(issue.updated_at)}`,
        }
      : null,
    formatAuditDate(issue.completed_at)
      ? {
          key: "completed_on",
          icon: CompletedAtOutline,
          text: `${t("common.completed_on")} ${formatAuditDate(issue.completed_at)}`,
        }
      : null,
  ].filter((row) => row !== null);

  return (
    <div className="flex w-full flex-col gap-5">
      <div className="flex w-full items-center justify-between gap-2">
        <h5 className="text-body-sm-semibold text-primary">{t("common.properties")}</h5>
        {showUpdatedMeta && issue.updated_at && (
          <span className="truncate text-caption-sm-regular text-tertiary">
            {t("issue.updated_time_ago", { time: calculateTimeAgo(issue.updated_at) })}
          </span>
        )}
      </div>

      <div className={cn("flex flex-col gap-5", { "opacity-60": disabled })}>
        <IssueDetailSidebarGroup label={t("common.details")}>
          <SidebarPropertyListItem icon={ClockOutline} label={t("issue.hours.label")}>
            <EstimatedHoursSelect
              // the field is not carried over to the next work item
              key={issueId}
              value={issue.estimated_hours}
              onChange={(hours) => {
                const suggestedTargetDate =
                  hours && !issue.target_date && issue.start_date
                    ? getSuggestedTargetDate({
                        estimated_hours: hours,
                        start_date: issue.start_date,
                        is_overtime: issue.is_overtime ?? false,
                        assignee_ids: issue.assignee_ids ?? [],
                        hour_shares: issue.hour_shares ?? {},
                      })
                    : null;
                issueOperations.update(workspaceSlug, projectId, issueId, {
                  estimated_hours: hours,
                  ...(suggestedTargetDate ? { target_date: suggestedTargetDate } : {}),
                });
              }}
              disabled={disabled}
              variant="select-ghost-md"
              className="h-8"
              placeholder={t("common.none")}
              testId="work-item-hours-select"
            />
          </SidebarPropertyListItem>
          <WorkItemHoursDetails
            key={`${issueId}_details`}
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            issueId={issueId}
            plan={{
              estimated_hours: issue.estimated_hours ?? null,
              is_overtime: issue.is_overtime ?? false,
              wanted_role: issue.wanted_role ?? "",
              hour_shares: issue.hour_shares ?? {},
              start_date: issue.start_date,
              target_date: issue.target_date,
              assignee_ids: issue.assignee_ids ?? [],
            }}
            onChange={(changes) => issueOperations.update(workspaceSlug, projectId, issueId, changes)}
            disabled={disabled}
            isDone={isDone}
          />

          <SidebarPropertyListItem icon={ParentOutline} label={t("common.parent")}>
            <IssueParentSelectRoot
              className="w-full grow"
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              issueId={issueId}
              issueOperations={issueOperations}
              disabled={disabled}
            />
          </SidebarPropertyListItem>

          <SidebarPropertyListItem icon={LabelsOutline} label={t("common.labels")}>
            <IssueLabel workspaceSlug={workspaceSlug} projectId={projectId} issueId={issueId} disabled={disabled} />
          </SidebarPropertyListItem>

          {projectId && areEstimateEnabledByProjectId(projectId) && (
            <SidebarPropertyListItem icon={EstimateOutline} label={t("common.estimate")}>
              <EstimateSelect
                value={issue.estimate_point ?? undefined}
                onChange={(val: string | null) =>
                  issueOperations.update(workspaceSlug, projectId, issueId, { estimate_point: val })
                }
                projectId={projectId}
                disabled={disabled}
                variant="select-ghost-md"
                className="h-8"
                placeholder={t("common.none")}
                tooltip
              />
            </SidebarPropertyListItem>
          )}
        </IssueDetailSidebarGroup>

        {hasProjectStructureProperties && (
          <>
            <div className="w-full border-t border-subtle" />

            <IssueDetailSidebarGroup label={t("common.project_structure")}>
              {projectDetails?.cycle_view && (
                <SidebarPropertyListItem icon={CyclesOutline} label={t("common.cycle")}>
                  <IssueCycleSelect
                    className="h-8 w-full grow"
                    workspaceSlug={workspaceSlug}
                    projectId={projectId}
                    issueId={issueId}
                    issueOperations={issueOperations}
                    disabled={disabled}
                  />
                </SidebarPropertyListItem>
              )}

              {projectDetails?.module_view && (
                <SidebarPropertyListItem icon={ModuleOutline} label={t("common.modules")}>
                  <IssueModuleSelect
                    className="w-full grow"
                    workspaceSlug={workspaceSlug}
                    projectId={projectId}
                    issueId={issueId}
                    issueOperations={issueOperations}
                    disabled={disabled}
                  />
                </SidebarPropertyListItem>
              )}
            </IssueDetailSidebarGroup>
          </>
        )}

        <GitlabWorkItemProperties
          key={issueId}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          issueId={issueId}
          disabled={disabled}
        />
      </div>

      {auditRows.length > 0 && (
        <div className={cn("flex flex-col gap-1 py-6", { "opacity-60": disabled })}>
          {auditRows.map((row) => (
            <div key={row.key} className="flex items-center gap-2 rounded-sm py-1">
              <row.icon className="size-3.5 shrink-0 text-placeholder" />
              <span className="text-caption-md-regular text-placeholder">{row.text}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
});
