/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { ClockOutline } from "@makeplane/propel/icons";
// plane imports
import { PROJECT_SETTINGS, WORKSPACE_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import {
  describeNotificationEvent,
  getChangeActorName,
  getNotificationEvent,
  isEventNotification,
} from "@plane/services";
import { Avatar } from "@makeplane/propel/components/avatar";
import { Row } from "@plane/blocks/layout";
import { cn, calculateTimeAgo, renderFormattedDate, renderFormattedTime, getFileURL } from "@plane/utils";
// hooks
import { useWorkspaceNotifications } from "@/hooks/store/notifications";
import { useNotification } from "@/hooks/store/notifications/use-notification";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { NotificationContent } from "./content";
import { NotificationOption } from "./options";

type TNotificationItem = {
  workspaceSlug: string;
  notificationId: string;
};

export const NotificationItem = observer(function NotificationItem(props: TNotificationItem) {
  const { workspaceSlug, notificationId } = props;
  // router
  const router = useAppRouter();
  const { t } = useTranslation();
  // hooks
  const { currentSelectedNotificationId, setCurrentSelectedNotificationId } = useWorkspaceNotifications();
  const { asJson: notification, markNotificationAsRead } = useNotification(notificationId);
  const { getIsIssuePeeked, setPeekIssue } = useIssueDetail();
  const { getWorkspaceBySlug } = useWorkspace();
  const { data: currentUser } = useUser();
  const { canManageDirectoryGroups, canOpenWorkspaceSetting } = useUserPermissions();
  // states
  const [isSnoozeStateModalOpen, setIsSnoozeStateModalOpen] = useState(false);
  const [customSnoozeModal, setCustomSnoozeModal] = useState(false);

  // derived values
  const projectId = notification?.project || undefined;
  const issueId = notification?.data?.issue?.id || undefined;
  const isUnread = notification.read_at === null;
  const workspace = getWorkspaceBySlug(workspaceSlug);

  const notificationField = notification?.data?.issue_activity?.field || undefined;
  const notificationTriggeredBy = notification.triggered_by_details || undefined;

  // a role or a project, instead of a work item
  const isEvent = isEventNotification(notification);
  const event = getNotificationEvent(notification);
  const eventText =
    event &&
    describeNotificationEvent(
      event,
      getChangeActorName("source" in event ? event : undefined, notificationTriggeredBy, t),
      t,
      currentUser?.id
    );

  const handleEventOpen = () => {
    if (isSnoozeStateModalOpen || customSnoozeModal) return;
    if (isUnread) markNotificationAsRead(workspaceSlug).catch((error: unknown) => console.error(error));
    if (event?.kind === "joined_project") router.push(`/${workspaceSlug}/projects/${event.project.id}/issues/`);
    else if (
      event?.kind === "project_engineer_changed" &&
      event.is_system_engineer &&
      event.member.id === currentUser?.id
    )
      router.push(`/${workspaceSlug}/settings/projects/${event.project.id}${PROJECT_SETTINGS.gitlab.href}/`);
    else if (event?.kind === "project_without_lead" && canManageDirectoryGroups(workspaceSlug))
      router.push(`/${workspaceSlug}/settings/projects/${event.project.id}${PROJECT_SETTINGS.members.href}/`);
    else if (event?.kind === "last_admin_kept" && canOpenWorkspaceSetting(workspaceSlug, WORKSPACE_SETTINGS.directory))
      router.push(`/${workspaceSlug}${WORKSPACE_SETTINGS.directory.href}/`);
    else if (canOpenWorkspaceSetting(workspaceSlug, WORKSPACE_SETTINGS.roles))
      router.push(`/${workspaceSlug}${WORKSPACE_SETTINGS.roles.href}/`);
  };

  const handleNotificationIssuePeekOverview = async () => {
    if (workspaceSlug && projectId && issueId && !isSnoozeStateModalOpen && !customSnoozeModal) {
      setPeekIssue(undefined);
      setCurrentSelectedNotificationId(notificationId);

      // make the notification as read
      if (notification.read_at === null) {
        try {
          await markNotificationAsRead(workspaceSlug);
        } catch (error) {
          console.error(error);
        }
      }

      if (notification?.is_inbox_issue === false) {
        if (!getIsIssuePeeked(issueId)) {
          setPeekIssue({ workspaceSlug, projectId, issueId });
        }
      }
    }
  };

  if (!workspaceSlug || !notificationId || !notification?.id || !workspace?.id) return <></>;
  if (!isEvent && (!notificationField || !projectId)) return <></>;

  return (
    <Row
      className={cn(
        "group relative flex cursor-pointer items-center gap-2 border-b border-subtle py-4 transition-all",
        {
          "bg-layer-1/30": currentSelectedNotificationId === notification?.id,
        }
      )}
      onClick={isEvent ? handleEventOpen : handleNotificationIssuePeekOverview}
    >
      {isUnread && (
        <div className="absolute top-[50%] left-2 h-1.5 w-1.5 flex-shrink-0 rounded-full bg-accent-primary" />
      )}

      <div className="relative flex w-full gap-2">
        <div className="relative flex h-12 w-12 flex-shrink-0 items-center justify-center rounded-full bg-layer-1">
          {notificationTriggeredBy && (
            <Avatar
              alt={notificationTriggeredBy.display_name || notificationTriggeredBy?.first_name}
              fallback={(notificationTriggeredBy.display_name ||
                notificationTriggeredBy?.first_name)?.[0]?.toUpperCase()}
              src={getFileURL(notificationTriggeredBy.avatar_url)}
              size="xl"
            />
          )}
        </div>

        <div className="w-full space-y-1">
          <div className={cn("relative flex items-center gap-3", isEvent ? "min-h-8" : "h-8")}>
            <div
              className={cn(
                "w-full",
                isEvent
                  ? "line-clamp-3 break-words"
                  : "-mt-2 line-clamp-1 truncate overflow-hidden break-all whitespace-normal",
                isUnread ? "text-body-xs-semibold text-primary" : "text-body-xs-regular text-secondary"
              )}
            >
              {isEvent
                ? (eventText?.sentence ?? notification.title)
                : projectId && (
                    <NotificationContent
                      notification={notification}
                      workspaceId={workspace.id}
                      workspaceSlug={workspaceSlug}
                      projectId={projectId}
                      isUnread={isUnread}
                    />
                  )}
            </div>
            <NotificationOption
              workspaceSlug={workspaceSlug}
              notificationId={notification?.id}
              isSnoozeStateModalOpen={isSnoozeStateModalOpen}
              setIsSnoozeStateModalOpen={setIsSnoozeStateModalOpen}
              customSnoozeModal={customSnoozeModal}
              setCustomSnoozeModal={setCustomSnoozeModal}
            />
          </div>

          <div className="relative flex items-center gap-3 text-caption-sm-regular text-secondary">
            <div className="line-clamp-1 w-full truncate overflow-hidden break-words whitespace-normal">
              {isEvent ? (
                eventText?.details.join(" ")
              ) : (
                <>
                  {notification?.data?.issue?.identifier}-{notification?.data?.issue?.sequence_id}&nbsp;
                  {notification?.data?.issue?.name}
                </>
              )}
            </div>
            <div className="flex-shrink-0">
              {notification?.snoozed_till ? (
                <p className="flex flex-shrink-0 items-center justify-end gap-x-1 text-tertiary">
                  <ClockOutline className="h-4 w-4" />
                  <span>
                    {t("issue.dates.until", {
                      date: `${renderFormattedDate(notification.snoozed_till)} ${renderFormattedTime(notification.snoozed_till, "12-hour")}`,
                    })}
                  </span>
                </p>
              ) : (
                <p className="mt-auto flex-shrink-0 text-tertiary">
                  {notification.created_at && calculateTimeAgo(notification.created_at)}
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </Row>
  );
});
