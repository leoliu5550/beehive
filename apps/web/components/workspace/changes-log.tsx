/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { Avatar } from "@makeplane/propel/components/avatar";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import { describeChange, getChangeActorName } from "@plane/services";
import type { TWorkspaceChangeTopic } from "@plane/types";
import { getFileURL } from "@plane/utils";
// components
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useUser } from "@/hooks/store/user";
import { useDateTimeFormat } from "@/hooks/use-date-time-format";
import { useWorkspaceChanges } from "@/hooks/use-workspace-roles";

type Props = {
  workspaceSlug: string;
  topic: TWorkspaceChangeTopic;
  /** Needed for the log of GitLab, which every project has its own of. */
  projectId?: string;
  description: string;
};

/** Who changed what and when. */
export const WorkspaceChangesLog = observer(function WorkspaceChangesLog(props: Props) {
  const { workspaceSlug, topic, projectId, description } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { data: currentUser } = useUser();
  // hooks
  const formatDateTime = useDateTimeFormat();
  // data
  const {
    data: pages,
    error,
    size,
    setSize,
    isValidating,
    mutate,
  } = useWorkspaceChanges(workspaceSlug, topic, projectId);
  // derived values
  const changes = pages?.flatMap(({ results }) => results) ?? [];
  const hasMore = !!pages?.[pages.length - 1]?.next_page_results;

  const renderContent = () => {
    if (!pages && error)
      return (
        <Banner
          placement="inline"
          variant="danger"
          title={t("workspace_settings.changes.load_error")}
          actions={
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              label={t("common.retry")}
              onClick={() => void mutate()}
            />
          }
        />
      );
    if (!pages)
      return (
        <Loader>
          <Loader.Item height="120px" />
        </Loader>
      );
    if (changes.length === 0)
      return <p className="text-body-sm-regular text-tertiary">{t("workspace_settings.changes.empty")}</p>;
    return (
      <>
        <ol className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
          {changes.map((change) => {
            const actor = getChangeActorName(change.data, change.actor, t);
            const { sentence, details } = describeChange(change, actor, t, currentUser?.id);
            return (
              <li key={change.id} className="flex gap-3 px-4 py-3">
                <span className="shrink-0" aria-hidden>
                  <Avatar size="sm" alt={actor} src={getFileURL(change.actor?.avatar_url ?? "")} />
                </span>
                <div className="flex min-w-0 flex-col gap-0.5">
                  <p className="text-body-sm-regular break-words text-primary">{sentence}</p>
                  {details.map((detail) => (
                    <p key={detail} className="text-body-xs-regular break-words text-secondary">
                      {detail}
                    </p>
                  ))}
                  <time dateTime={change.created_at} className="text-caption-md-regular text-tertiary">
                    {formatDateTime(change.created_at)}
                  </time>
                </div>
              </li>
            );
          })}
        </ol>
        {hasMore && (
          <div>
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              label={t("common.load_more")}
              loading={isValidating}
              onClick={() => void setSize(size + 1)}
            />
          </div>
        )}
      </>
    );
  };

  return (
    <section className="flex flex-col gap-4">
      <SettingsHeading variant="h5" title={t("workspace_settings.changes.heading")} description={description} />
      {renderContent()}
    </section>
  );
});
