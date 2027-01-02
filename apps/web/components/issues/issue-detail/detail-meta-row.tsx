/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { DueDateOutline, StartDateOutline } from "@makeplane/propel/icons";
import { DateSelect } from "@plane/blocks/property-select";
import { useTranslation } from "@plane/i18n";
import { getDate, renderFormattedPayloadDate } from "@plane/utils";
// components
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { PrioritySelect } from "@/components/dropdowns/priority/priority-select";
import { StateSelect } from "@/components/dropdowns/state/state-select";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserProfile } from "@/hooks/store/user";
import { useDueDateStatus } from "@/hooks/use-due-date-status";
import { useSuggestTargetDate } from "@/hooks/use-suggest-target-date";
// local imports
import type { TIssueOperations } from "./root";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  issueOperations: TIssueOperations;
  disabled: boolean;
};

/** As wide as its text at least: a property that does not fit moves to the next line as a whole. */
const PROPERTY_CLASSNAME = "flex h-9 max-w-full min-w-0 flex-auto items-center border-l border-subtle px-1";

/**
 * Inline bar of the primary work item properties (state, priority, assignees, start and due date),
 * rendered under the title on the detail page and in the peek overview.
 */
export const IssueDetailMetaRow = observer(function IssueDetailMetaRow(props: Props) {
  const { workspaceSlug, projectId, issueId, issueOperations, disabled } = props;
  // hooks
  const { t } = useTranslation();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getStateById } = useProjectState();
  const { data: userProfile } = useUserProfile();
  const getSuggestedTargetDate = useSuggestTargetDate(workspaceSlug);
  // derived values
  const issue = getIssueById(issueId);
  const stateDetails = getStateById(issue?.state_id);
  const dueDateStatus = useDueDateStatus(issue?.target_date, stateDetails?.group);
  if (!issue) return null;

  const minDate = getDate(issue.start_date) ?? undefined;
  const maxDate = getDate(issue.target_date) ?? undefined;

  return (
    // The clip hides the divider of the first property of each line
    <div className="-ml-3 overflow-hidden">
      <div className="-ml-px flex flex-wrap items-center gap-y-2 py-0.5">
        <div className={PROPERTY_CLASSNAME}>
          <StateSelect
            testId="work-item-state-select"
            value={issue.state_id}
            onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { state_id: val })}
            projectId={projectId}
            disabled={disabled}
            variant="select-ghost-lg"
            tooltip
          />
        </div>

        <div className={PROPERTY_CLASSNAME}>
          <PrioritySelect
            testId="work-item-priority-select"
            value={issue.priority}
            onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { priority: val })}
            disabled={disabled}
            className="w-full"
            variant="select-ghost-lg"
            tooltip
          />
        </div>

        <div className={PROPERTY_CLASSNAME}>
          <MemberSelect
            testId="work-item-assignee-select"
            value={issue.assignee_ids ?? []}
            onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { assignee_ids: val })}
            disabled={disabled}
            projectId={projectId}
            placeholder={t("issue.add.assignee")}
            multiple
            variant="select-ghost-lg"
            multipleLabel={(count) => t("issue.assignee_count", { count })}
            tooltip={{ heading: t("common.assignees") }}
          />
        </div>

        <div className={PROPERTY_CLASSNAME}>
          <DateSelect
            testId="work-item-start-date-select"
            placeholder={t("common.order_by.start_date")}
            value={getDate(issue.start_date) ?? null}
            onChange={(val) => {
              const nextStartDate = val ? renderFormattedPayloadDate(val) : null;
              const suggestedTargetDate =
                nextStartDate && !issue.target_date && issue.estimated_hours
                  ? getSuggestedTargetDate({
                      estimated_hours: issue.estimated_hours,
                      start_date: nextStartDate,
                      is_overtime: issue.is_overtime ?? false,
                      assignee_ids: issue.assignee_ids ?? [],
                      hour_shares: issue.hour_shares ?? {},
                    })
                  : null;
              issueOperations.update(workspaceSlug, projectId, issueId, {
                start_date: nextStartDate,
                ...(suggestedTargetDate ? { target_date: suggestedTargetDate } : {}),
              });
            }}
            maxDate={maxDate}
            disabled={disabled}
            clearable
            icon={<StartDateOutline />}
            weekStartsOn={userProfile?.start_of_the_week}
            variant="select-ghost-lg"
            showTooltip
            tooltipHeading={t("common.order_by.start_date")}
          />
        </div>

        <div className={PROPERTY_CLASSNAME}>
          <DateSelect
            testId="work-item-due-date-select"
            placeholder={t("common.order_by.due_date")}
            value={getDate(issue.target_date) ?? null}
            onChange={(val) =>
              issueOperations.update(workspaceSlug, projectId, issueId, {
                target_date: val ? renderFormattedPayloadDate(val) : null,
              })
            }
            minDate={minDate}
            disabled={disabled}
            clearable
            className={dueDateStatus.className}
            statusText={dueDateStatus.text}
            showStatusText
            icon={<DueDateOutline />}
            weekStartsOn={userProfile?.start_of_the_week}
            variant="select-ghost-lg"
            showTooltip
            tooltipHeading={t("common.order_by.due_date")}
          />
        </div>
      </div>
    </div>
  );
});
