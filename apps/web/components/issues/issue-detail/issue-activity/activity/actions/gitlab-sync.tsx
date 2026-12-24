/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { SyncOutline } from "@makeplane/propel/icons";
// components
import { GitlabSyncActivityText } from "@/components/gitlab/sync-activity-text";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// local imports
import { IssueActivityBlockComponent } from "./";

type TIssueGitlabSyncActivity = { activityId: string; ends: "top" | "bottom" | undefined };

export const IssueGitlabSyncActivity = observer(function IssueGitlabSyncActivity(props: TIssueGitlabSyncActivity) {
  const { activityId, ends } = props;
  // hooks
  const {
    activity: { getActivityById },
  } = useIssueDetail();

  const activity = getActivityById(activityId);

  if (!activity) return <></>;
  return (
    <IssueActivityBlockComponent
      icon={<SyncOutline className="size-3.5 text-secondary" aria-hidden="true" />}
      activityId={activityId}
      ends={ends}
    >
      <GitlabSyncActivityText isOn={activity.new_value === "on"} />
    </IssueActivityBlockComponent>
  );
});
