/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { StateOutline } from "@makeplane/propel/icons";
import { getGitlabStateActor } from "@plane/services";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// components
import { WorkItemActivityText } from "@/components/issues/activity-text";
import { IssueActivityBlockComponent } from "./";

type TIssueStateActivity = { activityId: string; ends: "top" | "bottom" | undefined };

export const IssueStateActivity = observer(function IssueStateActivity(props: TIssueStateActivity) {
  const { activityId, ends } = props;
  // hooks
  const {
    activity: { getActivityById },
  } = useIssueDetail();

  const activity = getActivityById(activityId);

  if (!activity) return <></>;

  return (
    <IssueActivityBlockComponent
      icon={<StateOutline className="h-4 w-4 flex-shrink-0 text-secondary" />}
      activityId={activityId}
      ends={ends}
      customUserName={getGitlabStateActor(activity.comment)}
    >
      <WorkItemActivityText activity={activity} workspaceSlug={activity.workspace_detail?.slug} />
    </IssueActivityBlockComponent>
  );
});
