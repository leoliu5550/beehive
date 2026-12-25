/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import {
  DEFAULT_WORKING_TIME,
  ISO_WEEKDAYS,
  getDailyWorkingHours,
  getWorkingTime,
  getWorkingTimeProblems,
  isSameWorkingTime,
} from "@plane/services";
import type { TWorkCalendar, TWorkingTime } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { usePlanningFormat } from "@/components/planning/use-planning-format";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { getPlanningErrorMessage } from "@/hooks/use-planning";
import { useRefreshWorkCalendar, workCalendarService } from "@/hooks/use-work-calendar";
// local imports
import { TimeField } from "./time-field";

type Props = {
  workspaceSlug: string;
  calendar: TWorkCalendar;
};

/** The weekly working days, the working hours and the lunch break. */
export function WorkingTimeForm(props: Props) {
  const { workspaceSlug, calendar } = props;
  // states
  /** What was changed and is not saved yet. */
  const [draft, setDraft] = useState<TWorkingTime | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const refreshCalendar = useRefreshWorkCalendar(workspaceSlug);
  // derived values
  const saved = getWorkingTime(calendar);
  const workingTime = draft ?? saved;
  const { weekdays, day_start, day_end, lunch_start, lunch_end } = workingTime;
  const problems = getWorkingTimeProblems(workingTime);
  const isDirty = draft !== null && !isSameWorkingTime(draft, saved);
  const generalProblem = problems.find((problem) => problem !== "end_before_start" && problem !== "lunch_invalid");

  const update = (data: Partial<TWorkingTime>) => setDraft({ ...workingTime, ...data });

  const save = async () => {
    setIsSaving(true);
    try {
      await workCalendarService.update(workspaceSlug, workingTime);
      await refreshCalendar();
      setDraft(null);
      setToast({ type: "success", title: t("calendar.working_time.saved") });
    } catch (error) {
      setToast({
        type: "error",
        title: t("calendar.working_time.save_error"),
        message: getPlanningErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <form
      className="flex flex-col gap-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (isDirty && problems.length === 0 && !isSaving) void save();
      }}
    >
      <SettingsHeading
        variant="h5"
        title={t("calendar.working_time.title")}
        description={t("calendar.working_time.description")}
      />
      <fieldset className="flex min-w-0 flex-col" disabled={isSaving}>
        <legend className="mb-1.5 text-body-sm-medium text-primary">{t("calendar.working_time.weekdays")}</legend>
        <div className="flex flex-wrap gap-1">
          {ISO_WEEKDAYS.map((weekday) => {
            const isChosen = weekdays.includes(weekday);
            return (
              <button
                key={weekday}
                type="button"
                aria-pressed={isChosen}
                aria-label={format.weekday(weekday, "long")}
                onClick={() =>
                  update({ weekdays: ISO_WEEKDAYS.filter((day) => weekdays.includes(day) !== (day === weekday)) })
                }
                className={cn(
                  "flex h-8 min-w-10 items-center justify-center rounded-md border px-2 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-offset-1",
                  isChosen
                    ? "border-transparent bg-accent-primary text-body-xs-semibold text-on-color hover:bg-accent-primary-hover"
                    : "border-dashed border-strong bg-transparent text-body-xs-regular text-tertiary hover:bg-layer-transparent-hover"
                )}
              >
                {format.weekday(weekday)}
              </button>
            );
          })}
        </div>
      </fieldset>
      <div className="grid max-w-md grid-cols-2 items-start gap-4">
        <TimeField
          label={t("calendar.working_time.start")}
          value={day_start}
          onChange={(time) => update({ day_start: time })}
          disabled={isSaving}
        />
        <TimeField
          label={t("calendar.working_time.end")}
          value={day_end}
          onChange={(time) => update({ day_end: time })}
          error={problems.includes("end_before_start") ? t("calendar.problems.end_before_start") : undefined}
          disabled={isSaving}
        />
      </div>
      <div className="flex max-w-md flex-col gap-4">
        <CheckboxField
          size="lg"
          name="lunch-break"
          label={t("calendar.working_time.lunch")}
          checked={lunch_start !== null}
          onCheckedChange={(isChecked) =>
            update({
              lunch_start: isChecked ? DEFAULT_WORKING_TIME.lunch_start : null,
              lunch_end: isChecked ? DEFAULT_WORKING_TIME.lunch_end : null,
            })
          }
          disabled={isSaving}
        />
        {lunch_start !== null && lunch_end !== null && (
          <div className="grid grid-cols-2 items-start gap-4">
            <TimeField
              label={t("calendar.working_time.lunch_start")}
              value={lunch_start}
              onChange={(time) => update({ lunch_start: time })}
              disabled={isSaving}
            />
            <TimeField
              label={t("calendar.working_time.lunch_end")}
              value={lunch_end}
              onChange={(time) => update({ lunch_end: time })}
              error={problems.includes("lunch_invalid") ? t("calendar.problems.lunch_invalid") : undefined}
              disabled={isSaving}
            />
          </div>
        )}
      </div>
      <p
        aria-live="polite"
        className={cn("text-body-sm-regular", generalProblem ? "text-danger-primary" : "text-secondary")}
      >
        {generalProblem && t(`calendar.problems.${generalProblem}`)}
        {problems.length === 0 &&
          t("calendar.working_time.daily_hours", { hours: format.number(getDailyWorkingHours(workingTime)) })}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="submit"
          variant="primary"
          size="md"
          stretch="auto"
          label={t("save")}
          loading={isSaving}
          disabled={!isSaving && (!isDirty || problems.length > 0)}
        />
        {isDirty && (
          <Button
            variant="ghost"
            size="md"
            stretch="auto"
            label={t("discard")}
            onClick={() => setDraft(null)}
            disabled={isSaving}
          />
        )}
      </div>
    </form>
  );
}
