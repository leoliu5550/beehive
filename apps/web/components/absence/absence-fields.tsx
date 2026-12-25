/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { RadioGroupField, RadioGroupFieldOption } from "@makeplane/propel/components/radio-group-field";
import { useTranslation } from "@plane/i18n";
import type { TAbsenceDraft, TAbsenceKind, TAbsenceProblem } from "@plane/services";
import { MAX_ABSENCE_DAYS, getHalfDays, setAbsenceDate } from "@plane/services";
import type { TWorkingTime } from "@plane/types";
// components
import { DateField } from "@/components/calendar/date-field";
import { TimeField } from "@/components/calendar/time-field";

type Props = {
  draft: TAbsenceDraft;
  onChange: (changes: Partial<TAbsenceDraft>) => void;
  workingTime: TWorkingTime;
  problems: TAbsenceProblem[];
  disabled: boolean;
};

/** The days of an absence, and which part of them. */
export function AbsenceFields(props: Props) {
  const { draft, onChange, workingTime, problems, disabled } = props;
  // plane hooks
  const { t } = useTranslation();
  // derived values
  const { morning, afternoon } = getHalfDays(workingTime);
  const dateProblem = problems.find((problem) => problem !== "time_invalid");

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <DateField
            label={t("absence.first_day")}
            value={draft.startDate}
            onChange={(date) => onChange(setAbsenceDate(draft, "startDate", date))}
            disabled={disabled}
          />
          <DateField
            label={t("absence.last_day")}
            value={draft.endDate}
            onChange={(date) => onChange(setAbsenceDate(draft, "endDate", date))}
            disabled={disabled}
          />
        </div>
        {dateProblem && (
          <p role="alert" className="text-body-xs-regular text-danger-primary">
            {t(`absence.problems.${dateProblem}`, { days: MAX_ABSENCE_DAYS })}
          </p>
        )}
      </div>
      <RadioGroupField<TAbsenceKind>
        name="absence-kind"
        size="lg"
        density="comfortable"
        label={t("absence.time")}
        value={draft.kind}
        onValueChange={(kind) => onChange({ kind })}
        disabled={disabled}
      >
        <RadioGroupFieldOption value="whole_day" label={t("absence.kinds.whole_day")} />
        {morning && (
          <RadioGroupFieldOption
            value="morning"
            label={`${t("absence.kinds.morning")} ${morning.start}–${morning.end}`}
          />
        )}
        {afternoon && (
          <RadioGroupFieldOption
            value="afternoon"
            label={`${t("absence.kinds.afternoon")} ${afternoon.start}–${afternoon.end}`}
          />
        )}
        <RadioGroupFieldOption value="custom" label={t("absence.kinds.custom")} />
      </RadioGroupField>
      {draft.kind === "custom" && (
        <div className="grid grid-cols-2 items-start gap-4">
          <TimeField
            label={t("absence.start_time")}
            value={draft.startTime}
            onChange={(startTime) => onChange({ startTime })}
            disabled={disabled}
          />
          <TimeField
            label={t("absence.end_time")}
            value={draft.endTime}
            onChange={(endTime) => onChange({ endTime })}
            error={problems.includes("time_invalid") ? t("absence.problems.time_invalid") : undefined}
            disabled={disabled}
          />
        </div>
      )}
      {draft.kind !== "whole_day" && draft.startDate !== draft.endDate && (
        <p className="text-body-xs-regular text-secondary">{t("absence.each_day")}</p>
      )}
    </div>
  );
}
