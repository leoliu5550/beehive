/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { useState } from "react";
// plane imports
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import { addDays, getUpcomingAbsences, toPlainDate } from "@plane/services";
import type { TAbsence } from "@plane/types";
// components
import { usePlanningFormat } from "@/components/planning/use-planning-format";
// hooks
import { useAbsences } from "@/hooks/use-absences";
import { getPlanningErrorMessage } from "@/hooks/use-planning";
// local imports
import { AbsenceDialog } from "./absence-dialog";
import { useAbsenceFormat } from "./use-absence-format";

/** So many are shown at first. */
const SHOWN_AT_FIRST = 3;
const DAYS_AHEAD = 365;

type Props = {
  workspaceSlug: string;
  memberId: string;
  /** A heading inside the box, where none is above it. */
  title?: string;
  /** Shown when there is nothing. Without it, nothing is. */
  empty?: ReactNode;
};

/** When a person is not there from today on. Each entry opens for changes. */
export function UpcomingAbsences(props: Props) {
  const { workspaceSlug, memberId, title, empty } = props;
  // states
  const [edited, setEdited] = useState<TAbsence | null>(null);
  const [isExpanded, setIsExpanded] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const absenceFormat = useAbsenceFormat();
  // data
  const today = toPlainDate(new Date());
  const { data, error, mutate } = useAbsences(workspaceSlug, { from: today, to: addDays(today, DAYS_AHEAD) }, memberId);
  // derived values
  const absences = getUpcomingAbsences(data ?? [], today);
  const shown = isExpanded ? absences : absences.slice(0, SHOWN_AT_FIRST);
  const hiddenCount = absences.length - shown.length;

  const renderAbsence = (absence: TAbsence) => {
    const when = absenceFormat.when(absence);
    const content = (
      <>
        <span className="min-w-0 break-words text-primary">{when}</span>
        <span className="shrink-0 text-tertiary tabular-nums">{format.hours(absence.hours)}</span>
      </>
    );
    return (
      <li key={absence.id}>
        {absence.may_change ? (
          <button
            type="button"
            aria-label={`${t("absence.edit")}: ${when}, ${format.hours(absence.hours)}`}
            onClick={() => setEdited(absence)}
            className="flex w-full items-center justify-between gap-4 rounded-md px-2 py-1.5 text-left text-body-sm-regular outline-none hover:bg-layer-transparent-hover focus-visible:ring-2 focus-visible:ring-accent-strong"
          >
            {content}
          </button>
        ) : (
          <div className="flex items-center justify-between gap-4 px-2 py-1.5 text-body-sm-regular">{content}</div>
        )}
      </li>
    );
  };

  const renderList = () => {
    if (!data)
      return error ? (
        <Banner
          placement="inline"
          variant="danger"
          title={t("absence.load_error")}
          description={getPlanningErrorMessage(error)}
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
      ) : null;
    if (absences.length === 0) return empty;
    return (
      <div className="flex flex-col gap-1 rounded-lg border border-subtle p-3">
        {title && <h4 className="px-2 text-body-xs-medium text-secondary">{title}</h4>}
        <ul className="flex flex-col">{shown.map(renderAbsence)}</ul>
        {hiddenCount > 0 && (
          <div>
            <Button
              variant="ghost"
              size="sm"
              stretch="auto"
              label={t("home.my_work.show_more", { count: format.number(hiddenCount) })}
              aria-label={`${t("absence.title")}: ${t("home.my_work.show_more", { count: format.number(hiddenCount) })}`}
              onClick={() => setIsExpanded(true)}
            />
          </div>
        )}
      </div>
    );
  };

  return (
    <>
      {renderList()}
      {edited && (
        <AbsenceDialog
          workspaceSlug={workspaceSlug}
          memberId={edited.member_id}
          absence={edited}
          onClose={() => setEdited(null)}
        />
      )}
    </>
  );
}
