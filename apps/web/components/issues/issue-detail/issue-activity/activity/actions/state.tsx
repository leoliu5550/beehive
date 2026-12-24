/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Fragment } from "react";
import { observer } from "mobx-react";
// plane imports
import { StateOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { getGitlabStateActor } from "@plane/services";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// components
import { IssueActivityBlockComponent, IssueLink } from "./";

// Stand-ins for the parts with their own markup, so that each language puts them where it needs them.
const STATE_SLOT = "[[state]]";
const ITEM_SLOT = "[[item]]";

type TIssueStateActivity = { activityId: string; showIssue?: boolean; ends: "top" | "bottom" | undefined };

export const IssueStateActivity = observer(function IssueStateActivity(props: TIssueStateActivity) {
  const { activityId, showIssue = true, ends } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const {
    activity: { getActivityById },
  } = useIssueDetail();

  const activity = getActivityById(activityId);

  if (!activity) return <></>;

  const parts = t(showIssue ? "issue.activity.set_state_for" : "issue.activity.set_state", {
    state: STATE_SLOT,
    item: ITEM_SLOT,
  }).split(/(\[\[(?:state|item)\]\])/);

  return (
    <IssueActivityBlockComponent
      icon={<StateOutline className="h-4 w-4 flex-shrink-0 text-secondary" />}
      activityId={activityId}
      ends={ends}
      customUserName={getGitlabStateActor(activity.comment)}
    >
      <>
        {parts.map((part) => (
          <Fragment key={part}>
            {part === STATE_SLOT ? (
              <span className="font-medium text-primary">{activity.new_value}</span>
            ) : part === ITEM_SLOT ? (
              <IssueLink activityId={activityId} />
            ) : (
              part
            )}
          </Fragment>
        ))}
      </>
    </IssueActivityBlockComponent>
  );
});
