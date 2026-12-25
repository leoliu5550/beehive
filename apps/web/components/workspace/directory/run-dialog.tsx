/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import { describeRunChange, getRunSummary, getUnlistedCount, groupRunChanges } from "@plane/services";
import type { TDirectoryRun } from "@plane/types";
// components
import { DirectoryInfoDialog } from "@/components/directory/info-dialog";
// hooks
import { useDateTimeFormat } from "@/hooks/use-date-time-format";

const KEY = "workspace_settings.settings.directory.runs";

type Props = {
  run: TDirectoryRun;
  onClose: () => void;
};

/** What one sync changed, in sentences: in the workspace, and in each project. */
export function DirectoryRunDialog(props: Props) {
  const { run, onClose } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const formatDateTime = useDateTimeFormat();
  // derived values
  const unlisted = getUnlistedCount(run);

  return (
    <DirectoryInfoDialog
      title={t(`${KEY}.dialog_title`)}
      description={`${formatDateTime(run.started_at)} · ${getRunSummary(run.counts, t)}`}
      onClose={onClose}
    >
      <div className="flex flex-col gap-6">
        {groupRunChanges(run.changes).map(({ project, changes }) => (
          <section key={project?.id ?? "workspace"} className="flex flex-col gap-2">
            <h4 className="text-body-sm-semibold break-words text-primary">{project?.name ?? t("common.workspace")}</h4>
            <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
              {changes.map((change) => {
                const sentence = describeRunChange(change, t);
                return (
                  <li
                    key={`${change.person.id} ${sentence}`}
                    className="px-3 py-2 text-body-sm-regular break-words text-primary"
                  >
                    {sentence}
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
        {unlisted > 0 && (
          <p className="text-body-xs-regular text-tertiary">{t(`${KEY}.unlisted`, { count: unlisted })}</p>
        )}
      </div>
    </DirectoryInfoDialog>
  );
}
