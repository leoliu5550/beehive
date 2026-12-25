/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { ComboboxField } from "@makeplane/propel/components/combobox-field";
import { InputField } from "@makeplane/propel/components/input-field";
import { TextAreaField } from "@makeplane/propel/components/text-area-field";
import { CalendarOutline } from "@makeplane/propel/icons";
import { DateRangeSelect } from "@plane/blocks/property-select";
import { useTranslation } from "@plane/i18n";
import type { TBookingProblem } from "@plane/services";
import { ISO_WEEKDAYS, MAX_BOOKING_COUNT, MAX_BOOKING_DAYS, toLocalDate, toPlainDate } from "@plane/services";
import type { TPlanningProject } from "@plane/types";
import { EStartOfTheWeek } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import type { TBookingForm } from "./use-booking-form";
import { usePlanningFormat } from "./use-planning-format";

const getProjectId = (project: TPlanningProject) => project.id;
const getProjectName = (project: TPlanningProject) => project.name;

type ProblemProps = {
  children: string | undefined;
};

function Problem(props: ProblemProps) {
  const { children } = props;
  if (!children) return null;
  return (
    <p role="alert" className="text-body-xs-regular text-danger-primary">
      {children}
    </p>
  );
}

type Props = {
  form: TBookingForm;
  /** The projects to choose from, when the page is not about one project. */
  projects?: TPlanningProject[];
};

/** What is planned, and when. */
export const BookingFields = observer(function BookingFields(props: Props) {
  const { form, projects } = props;
  const { draft, update, booking, skipped } = form;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();

  const getProblem = (problem: TBookingProblem): string | undefined => {
    if (!form.problems.includes(problem)) return undefined;
    // what is only missing is not pointed out before saving, what contradicts itself is
    const isMissing = problem === "title_missing" || problem === "range_missing";
    if (isMissing && !form.isAttempted) return undefined;
    return t(`planning.problems.${problem}`, { days: MAX_BOOKING_DAYS, max: MAX_BOOKING_COUNT });
  };

  return (
    <div className="flex min-w-0 flex-col gap-5">
      {projects && !booking && (
        <ComboboxField<string, TPlanningProject>
          label={t("planning.form.project")}
          size="lg"
          items={projects}
          getItemValue={getProjectId}
          getItemLabel={getProjectName}
          value={draft.projectId}
          onValueChange={(projectId) => update({ projectId })}
          placeholder={t("planning.form.project_placeholder")}
          searchLabel={t("planning.form.project_placeholder")}
          empty={t("common.search.no_matching_results")}
          error={form.isAttempted && !draft.projectId ? t("planning.problems.project_missing") : undefined}
          disabled={form.isSubmitting}
          required
        />
      )}
      <InputField
        size="lg"
        orientation="vertical"
        name="booking-title"
        label={t("planning.form.title")}
        placeholder={t("planning.form.title_placeholder")}
        maxLength={255}
        required={draft.memberId === null}
        value={draft.title}
        onChange={(e) => update({ title: e.target.value })}
        error={getProblem("title_missing")}
      />
      <div className="flex flex-col items-start gap-1.5">
        <span className="text-body-sm-medium text-primary">{t("planning.form.dates")}</span>
        <DateRangeSelect
          variant="select-lg"
          className="w-full"
          icon={<CalendarOutline />}
          placeholder={t("planning.form.dates")}
          showTooltip
          tooltipHeading={t("planning.form.dates")}
          value={{
            from: draft.startDate ? toLocalDate(draft.startDate) : null,
            to: draft.endDate ? toLocalDate(draft.endDate) : null,
          }}
          onChange={({ from, to }) =>
            update({ startDate: from ? toPlainDate(from) : "", endDate: to ? toPlainDate(to) : "" })
          }
          formatLabel={({ from, to }) =>
            from && to ? format.range({ from: toPlainDate(from), to: toPlainDate(to) }) : ""
          }
          weekStartsOn={EStartOfTheWeek.MONDAY}
        />
        <Problem>{getProblem("range_missing") ?? getProblem("range_too_long")}</Problem>
      </div>
      <fieldset className="flex min-w-0 flex-col gap-1.5">
        <legend className="mb-1.5 text-body-sm-medium text-primary">{t("planning.form.weekdays")}</legend>
        <div className="flex flex-wrap gap-1">
          {ISO_WEEKDAYS.map((weekday) => {
            const isChosen = draft.weekdays.includes(weekday);
            return (
              <button
                key={weekday}
                type="button"
                aria-pressed={isChosen}
                aria-label={format.weekday(weekday, "long")}
                onClick={() =>
                  update({
                    weekdays: ISO_WEEKDAYS.filter((day) => draft.weekdays.includes(day) !== (day === weekday)),
                  })
                }
                className={cn(
                  "flex h-7 min-w-10 items-center justify-center rounded-md border px-2 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-offset-1",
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
        <Problem>{getProblem("weekdays_missing") ?? getProblem("weekdays_outside_range")}</Problem>
        {/* when no day is left, there is a question about it instead */}
        {skipped && form.obstacle?.type !== "days_off" && (
          <div aria-live="polite" className="flex flex-col text-body-xs-regular text-secondary">
            {skipped.daysOff.length > 0 && (
              <p>{t("planning.form.skipped_days", { days: format.list(format.namedDays(skipped.daysOff)) })}</p>
            )}
            {skipped.weekdays.length > 0 && (
              <p>{t("planning.form.skipped_weekdays", { weekdays: format.weekdays(skipped.weekdays) })}</p>
            )}
          </div>
        )}
      </fieldset>
      <div className="grid grid-cols-2 items-start gap-4">
        <InputField
          size="lg"
          orientation="vertical"
          name="booking-hours"
          type="number"
          min={0.25}
          max={24}
          step={0.25}
          label={t("planning.form.hours")}
          required
          value={draft.hours}
          onChange={(e) => update({ hours: e.target.value })}
          error={getProblem("hours_invalid")}
        />
        {form.mode === "create" && draft.memberId === null && (
          <InputField
            size="lg"
            orientation="vertical"
            name="booking-count"
            type="number"
            min={1}
            max={MAX_BOOKING_COUNT}
            step={1}
            label={t("planning.form.count")}
            hint={t("planning.form.count_hint")}
            required
            value={draft.count}
            onChange={(e) => update({ count: e.target.value })}
            error={getProblem("count_invalid")}
          />
        )}
      </div>
      <CheckboxField
        size="lg"
        name="booking-overtime"
        label={t("planning.overtime")}
        description={t("planning.form.overtime_description")}
        checked={draft.isOvertime}
        onCheckedChange={(isOvertime) => update({ isOvertime })}
        disabled={form.isSubmitting}
      />
      <TextAreaField
        size="lg"
        name="booking-note"
        label={t("planning.form.note")}
        autoResize
        maxRows={6}
        value={draft.note}
        onChange={(e) => update({ note: e.target.value })}
      />
    </div>
  );
});
