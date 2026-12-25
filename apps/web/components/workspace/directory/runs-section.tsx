/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Badge } from "@makeplane/propel/components/badge";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
// plane imports
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import { getRunErrorText, getRunSummary } from "@plane/services";
import type { TDirectoryRun } from "@plane/types";
// components
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useDateTimeFormat } from "@/hooks/use-date-time-format";
import { useDirectoryRuns } from "@/hooks/use-directory";
// local imports
import { DirectoryRunDialog } from "./run-dialog";

const KEY = "workspace_settings.settings.directory.runs";

type Props = {
  workspaceSlug: string;
  /** The newest sync of the history. Another one loads the list again. */
  lastRunId: string | undefined;
};

/** What each sync with the Active Directory changed. */
export function DirectoryRunsSection(props: Props) {
  const { workspaceSlug, lastRunId } = props;
  // states
  const [opened, setOpened] = useState<TDirectoryRun | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const formatDateTime = useDateTimeFormat();
  // data
  const { data: pages, error, size, setSize, isValidating, mutate } = useDirectoryRuns(workspaceSlug, lastRunId);
  // derived values
  const runs = pages?.flatMap(({ results }) => results) ?? [];
  const hasMore = !!pages?.[pages.length - 1]?.next_page_results;

  const renderRun = (run: TDirectoryRun) => {
    const time = formatDateTime(run.started_at);
    const hasFailed = run.status === "failed";
    // a sync that stopped halfway has both
    const errorText = getRunErrorText(run.error, t);
    return (
      <li
        key={run.id}
        className="flex flex-col items-start gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
      >
        <div className="flex min-w-0 flex-col gap-0.5">
          <div className="flex flex-wrap items-center gap-2">
            {hasFailed && <Badge size="sm" variant="danger" label={t(`${KEY}.failed`)} />}
            {(!hasFailed || run.changes.length > 0) && (
              <p className="text-body-sm-regular break-words text-primary">{getRunSummary(run.counts, t)}</p>
            )}
          </div>
          {errorText && <p className="text-body-xs-regular break-words text-secondary">{errorText}</p>}
          <p className="text-caption-md-regular text-tertiary">
            <time dateTime={run.started_at}>{time}</time>
            {` · ${t(`${KEY}.triggers.${run.trigger}`)}`}
          </p>
        </div>
        {run.changes.length > 0 && (
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            label={t(`${KEY}.show`)}
            aria-label={`${t(`${KEY}.show`)}: ${time}`}
            aria-haspopup="dialog"
            onClick={() => setOpened(run)}
          />
        )}
      </li>
    );
  };

  const renderContent = () => {
    if (!pages && error)
      return (
        <Banner
          placement="inline"
          variant="danger"
          title={t(`${KEY}.load_error`)}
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
    if (runs.length === 0) return <p className="text-body-sm-regular text-tertiary">{t(`${KEY}.empty`)}</p>;
    return (
      <>
        <ol className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">{runs.map(renderRun)}</ol>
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
      {opened && <DirectoryRunDialog run={opened} onClose={() => setOpened(null)} />}
      <SettingsHeading variant="h5" title={t(`${KEY}.title`)} description={t(`${KEY}.description`)} />
      {renderContent()}
    </section>
  );
}
