/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TNotification } from "@plane/types";
import { cn, sanitizeCommentForNotification } from "@plane/utils";
// components
import { LiteTextEditor } from "@/components/editor/lite-text";
import { WorkItemActivityText } from "@/components/issues/activity-text";

type Props = {
  notification: TNotification;
  workspaceId: string;
  workspaceSlug: string;
  projectId: string;
  renderCommentBox?: boolean;
  isUnread?: boolean;
};

// the API writes what is missing as "None"
const readValue = (value: string | undefined) => (value === "None" ? undefined : value);

/** Who did what, in one sentence. A comment follows it. */
export function NotificationContent(props: Props) {
  const { notification, workspaceId, workspaceSlug, projectId, renderCommentBox = false, isUnread = false } = props;
  // plane hooks
  const { t } = useTranslation();
  // derived values
  const { data, triggered_by_details: triggeredBy } = notification;
  const activity = data?.issue_activity && {
    ...data.issue_activity,
    old_value: readValue(data.issue_activity.old_value),
    new_value: readValue(data.issue_activity.new_value),
  };
  // a new work item, told to the people it was assigned to
  const isAssigned = activity?.field === "None" && !!notification.sender?.endsWith(":assigned");
  const emphasisClassName = isUnread ? "font-semibold" : "font-medium";

  if (!activity) return null;

  const comment = activity.field === "comment" ? activity.new_value : undefined;

  return (
    <>
      <span className={cn("text-primary", emphasisClassName)}>
        {triggeredBy?.is_bot ? triggeredBy.first_name : triggeredBy?.display_name}{" "}
      </span>
      <span className="text-tertiary">
        {isAssigned ? t("issue.activity.text.assigned_to_you") : <WorkItemActivityText activity={activity} />}
      </span>
      {comment && !renderCommentBox && (
        <span className={cn("text-primary", emphasisClassName)}> {sanitizeCommentForNotification(comment)}</span>
      )}
      {comment && renderCommentBox && (
        <div className="origin-left scale-75">
          <LiteTextEditor
            editable={false}
            id=""
            initialValue={comment}
            workspaceId={workspaceId}
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            displayConfig={{
              fontSize: "small-font",
            }}
          />
        </div>
      )}
    </>
  );
}
