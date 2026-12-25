/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { useState } from "react";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { ChevronLeftOutline, ChevronRightOutline } from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { sortCalendarDays, toPlainDate } from "@plane/services";
import type { TCalendarDay, TPlainDate } from "@plane/types";
// components
import { usePlanningFormat } from "@/components/planning/use-planning-format";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { getPlanningErrorMessage } from "@/hooks/use-planning";
import { useRefreshWorkCalendar, workCalendarService } from "@/hooks/use-work-calendar";
// local imports
import { CalendarDayDialog } from "./day-dialog";
import { CalendarImportDialog } from "./import-dialog";

const getYear = (date: TPlainDate) => Number(date.slice(0, 4));

type Props = {
  workspaceSlug: string;
  canEdit: boolean;
  year: number;
  onYearChange: (year: number) => void;
  /** `undefined` while they load. */
  days: TCalendarDay[] | undefined;
  /** Shown instead of the days when those of the year could not be loaded. */
  loadError: ReactNode;
};

/** The holidays of a year, and the days that are worked instead. */
export function CalendarDays(props: Props) {
  const { workspaceSlug, canEdit, year, onYearChange, days, loadError } = props;
  // states
  const [opened, setOpened] = useState<"add" | "import" | null>(null);
  const [deleted, setDeleted] = useState<TCalendarDay | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const refreshCalendar = useRefreshWorkCalendar(workspaceSlug);
  // derived values
  const today = toPlainDate(new Date());

  const handleDelete = async () => {
    if (!deleted) return;
    setIsDeleting(true);
    try {
      await workCalendarService.removeDay(workspaceSlug, deleted.id);
      setToast({ type: "success", title: t("calendar.days.deleted") });
      void refreshCalendar();
    } catch (error) {
      setToast({
        type: "error",
        title: t("calendar.days.delete_error"),
        message: getPlanningErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsDeleting(false);
      setDeleted(null);
    }
  };

  const renderDays = () => {
    if (loadError) return loadError;
    if (!days)
      return (
        <Loader>
          <Loader.Item height="200px" />
        </Loader>
      );
    if (days.length === 0)
      return (
        <p className="rounded-lg border border-subtle p-4 text-body-sm-regular text-secondary">
          {t("calendar.days.empty")}
        </p>
      );
    return (
      <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
        {sortCalendarDays(days).map((day) => {
          const date = format.weekdayDate(day.date);
          return (
            <li key={day.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
              <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1">
                <span className="min-w-32 text-body-sm-regular text-secondary tabular-nums">{date}</span>
                <span className="min-w-0 text-body-sm-medium break-words text-primary">{day.name}</span>
                <Badge
                  size="sm"
                  variant={day.kind === "off" ? "neutral" : "warning"}
                  label={t(`calendar.kinds.${day.kind}`)}
                />
              </div>
              {canEdit && (
                <Button
                  variant="ghost"
                  size="sm"
                  stretch="auto"
                  label={t("delete")}
                  aria-label={`${t("delete")}: ${date} ${day.name}`}
                  onClick={() => setDeleted(day)}
                />
              )}
            </li>
          );
        })}
      </ul>
    );
  };

  return (
    <section className="flex flex-col gap-4">
      <SettingsHeading
        variant="h5"
        title={t("calendar.days.title")}
        description={t("calendar.days.description")}
        control={
          canEdit ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                label={t("calendar.import.title")}
                onClick={() => setOpened("import")}
              />
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label={t("calendar.days.add")}
                onClick={() => setOpened("add")}
              />
            </div>
          ) : undefined
        }
      />
      <div className="flex items-center gap-1">
        <IconButton
          variant="ghost"
          size="md"
          aria-label={t("calendar.days.previous_year")}
          icon={<Icon icon={ChevronLeftOutline} />}
          onClick={() => onYearChange(year - 1)}
        />
        <h4 className="min-w-12 text-center text-body-md-semibold text-primary tabular-nums" aria-live="polite">
          {year}
        </h4>
        <IconButton
          variant="ghost"
          size="md"
          aria-label={t("calendar.days.next_year")}
          icon={<Icon icon={ChevronRightOutline} />}
          onClick={() => onYearChange(year + 1)}
        />
      </div>
      {renderDays()}
      {opened === "add" && (
        <CalendarDayDialog
          workspaceSlug={workspaceSlug}
          initialDate={year === getYear(today) ? today : `${year}-01-01`}
          onSaved={(date) => onYearChange(getYear(date))}
          onClose={() => setOpened(null)}
        />
      )}
      {opened === "import" && (
        <CalendarImportDialog
          workspaceSlug={workspaceSlug}
          onSaved={(date) => onYearChange(getYear(date))}
          onClose={() => setOpened(null)}
        />
      )}
      <ConfirmDialog
        isOpen={deleted !== null}
        handleClose={() => setDeleted(null)}
        handleSubmit={handleDelete}
        isSubmitting={isDeleting}
        title={t("calendar.days.delete_title", {
          day: deleted ? [format.weekdayDate(deleted.date), deleted.name].filter(Boolean).join(" ") : "",
        })}
        content={t("calendar.days.delete_description")}
        primaryButtonText={{ default: t("delete"), loading: t("deleting") }}
      />
    </section>
  );
}
