/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { useTranslation } from "@plane/i18n";
import type { groupImportDays } from "@plane/services";
import type { TCalendarImport, TCalendarImportDay } from "@plane/types";
// components
import { usePlanningFormat } from "@/components/planning/use-planning-format";

const LIST_CLASS_NAME = "flex flex-col divide-y divide-subtle rounded-lg border border-subtle";

function DayList(props: { days: TCalendarImportDay[] }) {
  const { days } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();

  return (
    <ul className={LIST_CLASS_NAME}>
      {days.map(({ date, name, kind }) => (
        <li key={date} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 text-body-sm-regular">
          <span className="min-w-28 text-secondary tabular-nums">{format.range({ from: date, to: date })}</span>
          <span className="min-w-0 break-words text-primary">{name}</span>
          <Badge size="sm" variant={kind === "off" ? "neutral" : "warning"} label={t(`calendar.kinds.${kind}`)} />
        </li>
      ))}
    </ul>
  );
}

type Props = {
  groups: ReturnType<typeof groupImportDays>;
  skipped: TCalendarImport["skipped"];
};

/** What an import would do: new and changed days, those that are already there, and what was not understood. */
export function CalendarImportPreview(props: Props) {
  const { groups, skipped } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <div className="flex flex-col gap-5">
      {skipped.length > 0 && (
        <section className="flex flex-col gap-2">
          <h4 className="text-body-sm-semibold text-primary">
            {`${t("calendar.import.skipped")} (${skipped.length})`}
          </h4>
          <ul className={LIST_CLASS_NAME}>
            {skipped.map(({ line, reason }) => (
              <li
                key={`${line} ${reason}`}
                className="flex flex-wrap gap-x-4 px-3 py-2 text-body-sm-regular text-secondary"
              >
                <span className="min-w-16 tabular-nums">{t("calendar.import.line", { line })}</span>
                <span className="min-w-0 text-primary">{t(`calendar.import.reasons.${reason}`)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {(["new", "changed"] as const).map(
        (change) =>
          groups[change].length > 0 && (
            <section key={change} className="flex flex-col gap-2">
              <h4 className="text-body-sm-semibold text-primary">
                {`${t(`calendar.import.${change}`)} (${groups[change].length})`}
              </h4>
              <DayList days={groups[change]} />
            </section>
          )
      )}
      {groups.same.length > 0 && (
        <details className="flex flex-col gap-2">
          <summary className="cursor-pointer rounded-sm text-body-sm-semibold text-primary outline-none focus-visible:ring-2 focus-visible:ring-accent-strong">
            {`${t("calendar.import.same")} (${groups.same.length})`}
          </summary>
          <div className="mt-2">
            <DayList days={groups.same} />
          </div>
        </details>
      )}
    </div>
  );
}
