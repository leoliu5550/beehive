/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { useTranslation } from "@plane/i18n";
import type { TWorkItemPlan } from "@plane/services";
import { getMissingDates, getPlanGap, isOnlyAbsence, isSplitEqually } from "@plane/services";
import type {
  TIsoWeekday,
  TPlannedWorkCheck,
  TPlannedWorkCheckPayload,
  TPlannedWorkPerson,
  TWorkItemHours,
} from "@plane/types";
import { cn } from "@plane/utils";
// components
import { ConflictDays } from "@/components/planning/conflict-days";
import { usePersonName } from "@/components/planning/person-name";
import { usePlanningFormat } from "@/components/planning/use-planning-format";
// hooks
import useDebounce from "@/hooks/use-debounce";
import { usePlannedWorkCheck } from "@/hooks/use-planning";
import { useWorkCalendar } from "@/hooks/use-work-calendar";
// local imports
import { HourShares } from "./hour-shares";

const CHECK_DELAY = 400;
/** Of each person, so that the rest of the form stays in view. */
const SHOWN_CONFLICTS = 2;
const EVERY_DAY: TIsoWeekday[] = [1, 2, 3, 4, 5, 6, 7];

const getCheckPayload = (plan: TWorkItemPlan, issueId: string | undefined): TPlannedWorkCheckPayload | null =>
  plan.estimated_hours && plan.start_date && plan.target_date
    ? {
        ...(issueId && { issue_id: issueId }),
        estimated_hours: plan.estimated_hours,
        start_date: plan.start_date,
        target_date: plan.target_date,
        is_overtime: plan.is_overtime,
        assignee_ids: plan.assignee_ids,
        hour_shares: plan.hour_shares,
      }
    : null;

type SpreadProps = {
  plan: TWorkItemPlan;
  check: TPlannedWorkCheck;
};

/** How the hours are spread over the days. */
function HoursSpread(props: SpreadProps) {
  const { plan, check } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const { days } = check;
  const daysText = t(plan.is_overtime ? "issue.hours.days" : "issue.hours.working_days", { count: days });
  const peopleCount = Math.max(1, plan.assignee_ids.length);
  const hours = format.number((plan.estimated_hours ?? 0) / peopleCount / days);
  const getText = () => {
    if (!isSplitEqually(plan)) return t("issue.hours.spread_over", { days: daysText });
    return t(peopleCount > 1 ? "issue.hours.spread_each" : "issue.hours.spread", { hours, days: daysText });
  };

  return (
    <p className="text-body-xs-medium text-primary">
      {[getText(), plan.is_overtime && t("planning.overtime")].filter(Boolean).join(" · ")}
    </p>
  );
}

type WarningProps = {
  workspaceSlug: string;
  plan: TWorkItemPlan;
  person: TPlannedWorkPerson;
};

/** Which days one person has too little time on, and what takes it. */
const TimeWarning = observer(function TimeWarning(props: WarningProps) {
  const { workspaceSlug, plan, person } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const getPersonName = usePersonName();
  // derived values
  const range = { from: plan.start_date ?? "", to: plan.target_date ?? "" };
  // data
  const { data: calendar } = useWorkCalendar(workspaceSlug, range);

  return (
    <Banner
      placement="inline"
      size="sm"
      variant="warning"
      title={t(isOnlyAbsence(person.conflicts) ? "planning.form.absence_title" : "planning.form.conflict_title", {
        name: getPersonName(person.member_id),
      })}
      description={
        <span className="flex flex-col gap-1">
          <ConflictDays
            conflicts={person.conflicts}
            count={person.conflict_count}
            schedule={{
              start_date: range.from,
              end_date: range.to,
              weekdays: EVERY_DAY,
              hours_per_day: person.hours_per_day,
            }}
            calendar={calendar}
            max={SHOWN_CONFLICTS}
          />
          <span>{t("issue.hours.only_warning")}</span>
        </span>
      }
    />
  );
});

const MISSING_DATES = {
  both: "issue.hours.missing_both",
  start: "issue.hours.missing_start",
  due: "issue.hours.missing_due",
} as const;

type Props = {
  workspaceSlug: string;
  projectId: string;
  /** Of a work item that exists, whose saved hours do not count. */
  issueId?: string;
  plan: TWorkItemPlan;
  onChange: (changes: Partial<TWorkItemHours>) => void;
  disabled?: boolean;
  /** In a dialog that saves everything at once. */
  isLive?: boolean;
  /** One that is completed or cancelled takes no more time, so there is nothing to warn about. */
  isDone?: boolean;
  className?: string;
};

/**
 * What the hours of a work item mean for the planning: how they are spread, who lacks time and what is still missing.
 * It never keeps anybody from saving. Shows nothing until somebody begins to plan the work item.
 */
export const WorkItemHoursDetails = observer(function WorkItemHoursDetails(props: Props) {
  const {
    workspaceSlug,
    projectId,
    issueId,
    plan,
    onChange,
    disabled = false,
    isLive = false,
    isDone = false,
    className,
  } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const isChecked = !disabled && !isDone;
  const gap = getPlanGap(plan);
  const hasHours = Boolean(plan.estimated_hours);
  const payload = !isChecked ? null : getCheckPayload(plan, issueId);
  const payloadKey = JSON.stringify(payload);
  const debouncedKey = useDebounce(payloadKey, CHECK_DELAY);
  // data
  const {
    data: check,
    error,
    isLoading,
  } = usePlannedWorkCheck(workspaceSlug, projectId, payload && JSON.parse(debouncedKey));
  // the answer about other hours, dates or people would be wrong
  const isCurrent = payload !== null && payloadKey === debouncedKey && !isLoading;
  const current = isCurrent && !error ? check : undefined;
  const lacking = current?.people.filter((person) => !person.is_available) ?? [];

  const missingDates = getMissingDates(plan);
  const isOpenPosition = plan.assignee_ids.length === 0;
  const hasSettings = hasHours && (plan.assignee_ids.length !== 1 || plan.is_overtime);

  if (!hasSettings && !(isChecked && (hasHours || gap))) return null;

  return (
    <div className={cn("flex flex-col gap-3 rounded-md border border-subtle bg-layer-1 p-3", className)}>
      {hasHours && isOpenPosition && (
        <CheckboxField
          size="lg"
          label={t("issue.hours.wanted_engineer")}
          description={t("issue.hours.wanted_engineer_description")}
          checked={plan.wanted_role === "system_engineer"}
          onCheckedChange={(checked) => onChange({ wanted_role: checked ? "system_engineer" : "" })}
          disabled={disabled}
        />
      )}
      {hasHours && plan.assignee_ids.length > 1 && (
        <HourShares
          // what is typed belongs to these people and this total
          key={`${plan.assignee_ids.join()}_${plan.estimated_hours}`}
          plan={plan}
          days={current?.status === "scheduled" ? current.days : undefined}
          onChange={(shares) => onChange({ hour_shares: shares })}
          isLive={isLive}
          disabled={disabled}
        />
      )}
      {isChecked && (
        <div aria-live="polite" aria-busy={payload !== null && !isCurrent} className="flex flex-col gap-2">
          {gap === "no_hours" && (
            <p className="text-body-xs-regular text-secondary">{t("issue.hours.missing_hours")}</p>
          )}
          {gap === "no_dates" && missingDates && (
            <p className="text-body-xs-regular text-secondary">{t(MISSING_DATES[missingDates])}</p>
          )}
          {isCurrent && error && <p className="text-body-xs-regular text-secondary">{t("issue.hours.check_error")}</p>}
          {current?.status === "scheduled" && (
            <>
              <HoursSpread plan={plan} check={current} />
              {isOpenPosition && (
                <p className="text-body-xs-regular text-secondary">{t("issue.hours.open_position")}</p>
              )}
              {lacking.map((person) => (
                <TimeWarning key={person.member_id} workspaceSlug={workspaceSlug} plan={plan} person={person} />
              ))}
            </>
          )}
          {current?.status === "days_off" && (
            <Banner
              placement="inline"
              size="sm"
              variant="warning"
              title={t("planning.form.days_off_title")}
              description={
                <span className="flex flex-col gap-1">
                  {current.days_off.length > 0 && <span>{format.list(format.namedDays(current.days_off))}</span>}
                  <span>{t("planning.form.overtime_description")}</span>
                </span>
              }
              actions={
                <Button
                  variant="secondary"
                  size="sm"
                  stretch="auto"
                  label={t("planning.form.count_as_overtime")}
                  onClick={() => onChange({ is_overtime: true })}
                />
              }
            />
          )}
        </div>
      )}
      {hasHours && plan.is_overtime && (
        <CheckboxField
          size="lg"
          label={t("planning.overtime")}
          description={t("planning.form.overtime_description")}
          checked
          onCheckedChange={(checked) => onChange({ is_overtime: checked })}
          disabled={disabled}
        />
      )}
    </div>
  );
});
