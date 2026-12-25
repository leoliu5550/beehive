/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { countMyWorkItems } from "@plane/services";
import type { TMyWorkItem, TMyWorkItems, TMyWorkItemsGroup, TPlainDate } from "@plane/types";
import { generateWorkItemLink } from "@plane/utils";
// components
import { AddAbsenceButton } from "@/components/absence/add-absence-button";
import { UpcomingAbsences } from "@/components/absence/upcoming-absences";
import { usePlanningFormat } from "@/components/planning/use-planning-format";
import { WorkItemLine } from "@/components/planning/work-item-line";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import type { useMyWorkItems } from "@/hooks/use-planning";
// local imports
import { HomeSection, HomeSectionError, HomeSectionLoader } from "./section";
import { TEXT_LINK_CLASS_NAME } from "./text-link";

/** So many are shown at first, so that what is due today stays in sight below many late ones. */
const SHOWN_AT_FIRST = 5;

type Props = {
  workspaceSlug: string;
  myWork: ReturnType<typeof useMyWorkItems>;
};

/** What the user has to do: late, today and this week. */
export const HomeMyWork = observer(function HomeMyWork(props: Props) {
  const { workspaceSlug, myWork } = props;
  const { data, error, mutate } = myWork;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  const { peekIssue } = useIssueDetail();
  // derived values
  const canOpenOwnWork = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    workspaceSlug
  );

  // a work item that was open may be done now, or due on another day
  const isPeeking = !!peekIssue;
  const wasPeeking = useRef(isPeeking);
  useEffect(() => {
    if (wasPeeking.current && !isPeeking) void mutate();
    wasPeeking.current = isPeeking;
  }, [isPeeking, mutate]);

  const renderContent = () => {
    if (!data)
      return error ? (
        <HomeSectionError title={t("home.my_work.load_error")} error={error} onRetry={() => void mutate()} />
      ) : (
        <HomeSectionLoader />
      );
    if (countMyWorkItems(data) === 0)
      return (
        <p className="rounded-lg border border-subtle p-4 text-body-sm-regular text-secondary">
          {t("home.my_work.empty")}
        </p>
      );
    return <MyWorkGroups workspaceSlug={workspaceSlug} work={data} />;
  };

  return (
    <HomeSection
      title={t("home.my_work.title")}
      actions={
        canOpenOwnWork &&
        currentUser && (
          <>
            <AddAbsenceButton
              workspaceSlug={workspaceSlug}
              memberId={currentUser.id}
              linkClassName={TEXT_LINK_CLASS_NAME}
            />
            <Link href={`/${workspaceSlug}/profile/${currentUser.id}/assigned`} className={TEXT_LINK_CLASS_NAME}>
              {t("home.my_work.show_all")}
            </Link>
          </>
        )
      }
    >
      <div className="flex flex-col gap-3">
        {renderContent()}
        {canOpenOwnWork && currentUser && (
          <UpcomingAbsences workspaceSlug={workspaceSlug} memberId={currentUser.id} title={t("absence.title")} />
        )}
      </div>
    </HomeSection>
  );
});

function MyWorkGroups(props: { workspaceSlug: string; work: TMyWorkItems }) {
  const { workspaceSlug, work } = props;
  // plane hooks
  const { t } = useTranslation();
  // derived values
  const groups = [
    { key: "overdue", label: t("planning.projects.overdue"), group: work.overdue },
    { key: "today", label: t("common.today"), group: work.today_items },
    { key: "this_week", label: t("home.my_work.this_week"), group: work.this_week },
  ].filter(({ group }) => group.total > 0);

  return (
    <div className="flex flex-col gap-4 rounded-lg border border-subtle p-3">
      {groups.map(({ key, label, group }) => (
        <MyWorkGroup key={key} workspaceSlug={workspaceSlug} label={label} group={group} today={work.today} />
      ))}
    </div>
  );
}

type GroupProps = {
  workspaceSlug: string;
  label: string;
  group: TMyWorkItemsGroup;
  today: TPlainDate;
};

const MyWorkGroup = observer(function MyWorkGroup(props: GroupProps) {
  const { workspaceSlug, label, group, today } = props;
  // states
  const [isExpanded, setIsExpanded] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { setPeekIssue } = useIssueDetail();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const shownItems = isExpanded ? group.items : group.items.slice(0, SHOWN_AT_FIRST);
  const hiddenCount = group.items.length - shownItems.length;

  const renderItem = (workItem: TMyWorkItem) => {
    const { project } = workItem;
    return (
      <li key={workItem.id}>
        <WorkItemLine
          workItem={workItem}
          projectIdentifier={project.identifier}
          today={today}
          href={generateWorkItemLink({
            workspaceSlug,
            projectId: project.id,
            issueId: workItem.id,
            projectIdentifier: project.identifier,
            sequenceId: workItem.sequence_id,
          })}
          onOpen={() => setPeekIssue({ workspaceSlug, projectId: project.id, issueId: workItem.id })}
        >
          <span className="max-w-40 truncate" title={project.name}>
            {project.name}
          </span>
        </WorkItemLine>
      </li>
    );
  };

  return (
    <div className="flex flex-col gap-1">
      <h4 className="flex items-center gap-2 px-2 text-body-xs-medium text-secondary">
        {label}
        <span className="text-tertiary tabular-nums">{format.number(group.total)}</span>
      </h4>
      <ul className="flex flex-col">{shownItems.map(renderItem)}</ul>
      {hiddenCount > 0 && (
        <div>
          <Button
            variant="ghost"
            size="sm"
            stretch="auto"
            label={t("home.my_work.show_more", { count: format.number(hiddenCount) })}
            aria-label={`${label}: ${t("home.my_work.show_more", { count: format.number(hiddenCount) })}`}
            onClick={() => setIsExpanded(true)}
          />
        </div>
      )}
      {hiddenCount === 0 && group.total > group.items.length && (
        <p className="px-2 text-body-xs-regular text-tertiary">
          {t("planning.projects.items_first", {
            shown: format.number(group.items.length),
            total: format.number(group.total),
          })}
        </p>
      )}
    </div>
  );
});
