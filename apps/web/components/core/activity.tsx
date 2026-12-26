/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// store hooks
// icons
import {
  ArchiveOutline,
  AttachOutline,
  CalendarOutline,
  ChatOutline,
  CyclesOutline,
  DuplicateOfOutline,
  EpicOutline,
  ClockOutline,
  EstimateOutline,
  GridOutline,
  IntakeOutline,
  LabelsOutline,
  LinkOutline,
  MembersOutline,
  ModuleOutline,
  PriorityMedium,
  RelatesToOutline,
  SyncOutline,
  WorkItemsOutline,
} from "@makeplane/propel/icons";
import { BlockedIcon, BlockerIcon } from "@plane/blocks/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { useTranslation } from "@plane/i18n";
import type { IIssueActivity } from "@plane/types";
import { generateWorkItemLink } from "@plane/utils";
// components
import { WorkItemActivityText } from "@/components/issues/activity-text";
// helpers
import { useLabel } from "@/hooks/store/use-label";
import { usePlatformOS } from "@/hooks/use-platform-os";
// types

export function IssueLink({ activity }: { activity: IIssueActivity }) {
  // router params
  const { workspaceSlug } = useParams();
  const { isMobile } = usePlatformOS();
  const { t } = useTranslation();

  const workItemLink = generateWorkItemLink({
    workspaceSlug: workspaceSlug?.toString() ?? activity.workspace_detail?.slug,
    projectId: activity?.project,
    issueId: activity?.issue,
    projectIdentifier: activity?.project_detail?.identifier,
    sequenceId: activity?.issue_detail?.sequence_id,
  });

  return (
    <Tooltip
      label={activity?.issue_detail ? activity.issue_detail.name : t("issue.activity.deleted_item")}
      layout="stacked"
      disabled={isMobile}
    >
      {activity?.issue_detail ? (
        <a
          aria-disabled={activity.issue === null}
          href={workItemLink}
          target={activity.issue === null ? "_self" : "_blank"}
          rel={activity.issue === null ? "" : "noopener noreferrer"}
          className="inline items-center gap-1 font-medium text-primary hover:underline"
        >
          <span className="whitespace-nowrap">{`${activity.project_detail.identifier}-${activity.issue_detail.sequence_id}`}</span>{" "}
          <span className="font-regular break-all">{activity.issue_detail?.name}</span>
        </a>
      ) : (
        <span className="inline-flex items-center gap-1 font-medium whitespace-nowrap text-primary">
          {t("issue.activity.deleted_item")}
        </span>
      )}
    </Tooltip>
  );
}

const LabelPill = observer(function LabelPill({ labelId, workspaceSlug }: { labelId: string; workspaceSlug: string }) {
  // store hooks
  const { workspaceLabels, fetchWorkspaceLabels } = useLabel();

  useEffect(() => {
    if (!workspaceLabels) fetchWorkspaceLabels(workspaceSlug);
  }, [fetchWorkspaceLabels, workspaceLabels, workspaceSlug]);

  return (
    <span
      className="h-1.5 w-1.5 flex-shrink-0 rounded-full"
      style={{
        backgroundColor: workspaceLabels?.find((l) => l.id === labelId)?.color ?? "#000000",
      }}
      aria-hidden="true"
    />
  );
});

const ACTIVITY_ICONS: Record<string, React.ReactNode> = {
  assignees: <MembersOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  archived_at: <ArchiveOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  attachment: <AttachOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  description: <ChatOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  estimate_point: <EstimateOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  estimated_hours: <ClockOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  is_overtime: <ClockOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  wanted_role: <ClockOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  issue: <WorkItemsOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  epic: <EpicOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  labels: <LabelsOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  link: <LinkOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  cycles: <CyclesOutline height={12} width={12} className="text-secondary" aria-hidden="true" />,
  modules: <ModuleOutline className="h-3 w-3 !text-secondary" aria-hidden="true" />,
  name: <ChatOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  parent: <MembersOutline className="h-3 w-3 !text-secondary" aria-hidden="true" />,
  priority: <PriorityMedium width={12} height={12} className="text-secondary" aria-hidden="true" />,
  relates_to: <RelatesToOutline height="12" width="12" className="text-secondary" />,
  blocking: <BlockerIcon height="12" width="12" className="text-secondary" />,
  blocked_by: <BlockedIcon height="12" width="12" className="text-secondary" />,
  duplicate: <DuplicateOfOutline width={12} height={12} className="text-secondary" />,
  state: <GridOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  start_date: <CalendarOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  target_date: <CalendarOutline width={12} height={12} className="text-secondary" aria-hidden="true" />,
  gitlab_sync: <SyncOutline className="size-3 text-secondary" aria-hidden="true" />,
  inbox: <IntakeOutline className="size-3 text-secondary" aria-hidden="true" />,
};

export function ActivityIcon({ activity }: { activity: IIssueActivity }) {
  return <>{ACTIVITY_ICONS[activity.field ?? ""]}</>;
}

type ActivityMessageProps = {
  activity: IIssueActivity;
  showIssue?: boolean;
};

export function ActivityMessage({ activity, showIssue = false }: ActivityMessageProps) {
  // router params
  const { workspaceSlug: routerWorkspaceSlug } = useParams();
  const workspaceSlug = routerWorkspaceSlug?.toString() ?? activity.workspace_detail?.slug ?? "";

  return (
    <WorkItemActivityText
      activity={activity}
      workspaceSlug={workspaceSlug}
      item={showIssue ? <IssueLink activity={activity} /> : undefined}
      renderLabel={(name) => (
        <span className="inline-flex items-center gap-2 rounded-full border border-strong px-2 py-0.5 text-caption-sm-regular">
          <LabelPill labelId={activity.new_identifier || activity.old_identifier || ""} workspaceSlug={workspaceSlug} />
          <span className="line-clamp-1 flex-shrink font-medium break-all text-primary">{name}</span>
        </span>
      )}
    />
  );
}
