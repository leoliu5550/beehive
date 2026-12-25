/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TWorkCalendar } from "@plane/types";
// components
import { usePlanningFormat } from "@/components/planning/use-planning-format";
import { SettingsHeading } from "@/components/settings/heading";

type Props = {
  calendar: TWorkCalendar;
};

/** The ordinary week, for those who may only read it. */
export function WorkingTimeSummary(props: Props) {
  const { calendar } = props;
  const { weekdays, day_start, day_end, lunch_start, lunch_end, daily_hours } = calendar;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const rows = [
    { key: "weekdays", label: t("calendar.working_time.weekdays"), value: format.weekdays(weekdays) },
    { key: "hours", label: t("calendar.working_time.title"), value: `${day_start}–${day_end}` },
    ...(lunch_start && lunch_end
      ? [{ key: "lunch", label: t("calendar.working_time.lunch"), value: `${lunch_start}–${lunch_end}` }]
      : []),
  ];

  return (
    <section className="flex flex-col gap-4">
      <SettingsHeading
        variant="h5"
        title={t("calendar.working_time.title")}
        description={t("calendar.working_time.daily_hours", { hours: format.number(daily_hours) })}
      />
      <dl className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
        {rows.map(({ key, label, value }) => (
          <div key={key} className="flex flex-wrap justify-between gap-x-4 gap-y-1 px-4 py-3 text-body-sm-regular">
            <dt className="text-secondary">{label}</dt>
            <dd className="text-primary tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
