/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { KeyboardEvent } from "react";
import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { TextButton } from "@makeplane/propel/components/text-button";
import { useTranslation } from "@plane/i18n";
import type { TWorkItemPlan } from "@plane/services";
import {
  getHoursInSteps,
  getHoursOfAssignees,
  isSplitEqually,
  parseEstimatedHours,
  parseHourShares,
  sumTypedHours,
} from "@plane/services";
import type { TWorkItemHours } from "@plane/types";
// components
import { PersonName, usePersonName } from "@/components/planning/person-name";
import { usePlanningFormat } from "@/components/planning/use-planning-format";

type Props = {
  plan: TWorkItemPlan;
  /** On how many days the hours are spread, when that is known. */
  days: number | undefined;
  onChange: (shares: TWorkItemHours["hour_shares"]) => void;
  disabled: boolean;
  /**
   * Calls `onChange` while typing, for a dialog that saves everything at once: what was typed would be lost otherwise.
   * Cancel then brings the split back that there was before.
   */
  isLive: boolean;
};

/** How many hours each of several assignees has, and how to change that. */
export const HourShares = observer(function HourShares(props: Props) {
  const { plan, days, onChange, disabled, isLive } = props;
  // what is typed for each assignee, while the hours are being adjusted
  const [typed, setTyped] = useState<Record<string, string> | null>(null);
  const [previous, setPrevious] = useState<TWorkItemHours["hour_shares"]>({});
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const people = getHoursOfAssignees(plan);
  const total = plan.estimated_hours ?? 0;
  const steps = getHoursInSteps(plan);
  const texts = plan.assignee_ids.map((id) => typed?.[id] ?? "");
  const sum = sumTypedHours(texts);
  const typedShares = parseHourShares(plan.assignee_ids, texts, total);
  const isComplete = typedShares !== undefined;

  const start = (hours: number[]) => {
    setPrevious(plan.hour_shares);
    setTyped(Object.fromEntries(plan.assignee_ids.map((id, index) => [id, String(hours[index])])));
  };

  const handleType = (memberId: string, text: string) => {
    const next = { ...typed, [memberId]: text };
    setTyped(next);
    if (!isLive) return;
    const shares = parseHourShares(
      plan.assignee_ids,
      plan.assignee_ids.map((id) => next[id] ?? ""),
      total
    );
    if (shares) onChange(shares);
  };

  const cancel = () => {
    if (isLive) onChange(previous);
    setTyped(null);
  };

  const save = () => {
    if (!typedShares) return;
    onChange(typedShares);
    setTyped(null);
  };

  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    // the dialog around it would save the work item
    event.preventDefault();
    save();
  };

  return (
    <div className="flex flex-col gap-2" role="group" aria-label={t("issue.hours.split")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-body-xs-medium text-secondary">{t("issue.hours.split")}</span>
        {!disabled && !typed && (
          <span className="flex flex-wrap items-center gap-3">
            {!isSplitEqually(plan) && (
              <TextButton
                variant="secondary"
                size="md"
                label={t("issue.hours.split_equal")}
                onClick={() => onChange({})}
              />
            )}
            {steps && (
              <TextButton
                variant="primary"
                size="md"
                label={t("issue.hours.split_edit")}
                onClick={() => start(steps)}
              />
            )}
          </span>
        )}
      </div>
      <ul className="flex flex-col gap-1.5">
        {people.map(({ memberId, hours }) => (
          <li
            key={memberId}
            className="flex min-h-7 flex-wrap items-center justify-between gap-x-3 text-body-xs-regular text-primary"
          >
            <span className="min-w-0 flex-1 basis-24">
              <PersonName memberId={memberId} />
            </span>
            {typed ? (
              <span className="w-20">
                <Input
                  size="md"
                  inputMode="decimal"
                  autoComplete="off"
                  aria-label={format.labelled(t("issue.hours.label"), getPersonName(memberId))}
                  aria-invalid={!parseEstimatedHours(typed[memberId] ?? "") || undefined}
                  value={typed[memberId] ?? ""}
                  onChange={(event) => handleType(memberId, event.target.value)}
                  onKeyDown={handleKeyDown}
                />
              </span>
            ) : (
              <span className="text-secondary">
                {days
                  ? t("issue.hours.person_hours", {
                      hours: format.number(hours),
                      per_day: format.number(hours / days),
                    })
                  : format.hours(hours)}
              </span>
            )}
          </li>
        ))}
      </ul>
      {typed && (
        <div className="flex flex-col gap-2">
          <p
            aria-live="polite"
            className={isComplete ? "text-body-xs-regular text-tertiary" : "text-body-xs-regular text-danger-primary"}
          >
            {isComplete || sum !== null
              ? t("issue.hours.split_sum", { sum: format.number(sum ?? total), total: format.number(total) })
              : null}
            {!isComplete && ` ${t("issue.hours.split_mismatch", { total: format.number(total) })}`}
          </p>
          {isLive && !isComplete && (
            <p className="text-body-xs-regular text-secondary">
              {t("issue.hours.split_kept", {
                split: format.list(
                  people.map(({ memberId, hours }) => `${getPersonName(memberId)} ${format.hours(hours)}`)
                ),
              })}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" size="sm" stretch="auto" label={t("common.cancel")} onClick={cancel} />
            <Button
              variant="primary"
              size="sm"
              stretch="auto"
              label={t(isLive ? "common.done" : "common.apply")}
              onClick={save}
              disabled={!isComplete}
            />
          </div>
        </div>
      )}
    </div>
  );
});
