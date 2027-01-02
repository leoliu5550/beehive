/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TCalendarDay, TIssue, TPlainDate, TUnscheduledReason, TWorkCalendar, TWorkItemHours } from "@plane/types";
// local imports
import { addDays, getIsoWeekday } from "./planning";

export const HOURS_STEP = 0.25;
export const MAX_ESTIMATED_HOURS = 9999;

const ROUNDING = 0.001;
const DAY_ROUNDING = 1e-6;
const MAX_SUGGEST_SCAN_DAYS = 3660;

/** All that decides how a work item is planned. */
export type TWorkItemPlan = TWorkItemHours & Pick<TIssue, "start_date" | "target_date" | "assignee_ids">;

/** Calendar subset needed to suggest a due date from estimated hours and start date. */
export type TTargetDateSuggestionCalendar = Pick<TWorkCalendar, "weekdays" | "daily_hours"> & {
  days: Pick<TCalendarDay, "date" | "kind">[];
};

/** What decides how a work item is planned, of one that may lack some of it. */
export const getWorkItemPlan = (issue: Partial<TIssue>): TWorkItemPlan => ({
  estimated_hours: issue.estimated_hours ?? null,
  is_overtime: issue.is_overtime ?? false,
  wanted_role: issue.wanted_role ?? "",
  hour_shares: issue.hour_shares ?? {},
  start_date: issue.start_date ?? null,
  target_date: issue.target_date ?? null,
  assignee_ids: issue.assignee_ids ?? [],
});

const isHours = (hours: number) =>
  hours > 0 && hours <= MAX_ESTIMATED_HOURS && Number.isInteger(Math.round((hours / HOURS_STEP) * 1e6) / 1e6);

/** The hours that were typed, `null` when the field is empty, and `undefined` when they are not valid. */
export const parseEstimatedHours = (text: string): number | null | undefined => {
  const trimmed = text.trim().replace(",", ".");
  if (!trimmed) return null;
  if (!/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(trimmed)) return undefined;
  const hours = Number(trimmed);
  return isHours(hours) ? hours : undefined;
};

/** The weights of the assignees. They are all the same unless exactly the current assignees have one. */
const getWeights = ({ assignee_ids: ids, hour_shares: shares }: TWorkItemPlan): number[] => {
  const isUsed = ids.length > 0 && Object.keys(shares ?? {}).length === ids.length && ids.every((id) => shares[id] > 0);
  return ids.map((id) => (isUsed ? shares[id] : 1));
};

/** How many hours each assignee has, as the server splits them. */
export const getHoursOfAssignees = (plan: TWorkItemPlan): { memberId: string; hours: number }[] => {
  const weights = getWeights(plan);
  const total = weights.reduce((sum, weight) => sum + weight, 0);
  return plan.assignee_ids.map((memberId, index) => ({
    memberId,
    hours: ((plan.estimated_hours ?? 0) * weights[index]) / total,
  }));
};

export const isSplitEqually = (plan: TWorkItemPlan): boolean => new Set(getWeights(plan)).size <= 1;

/**
 * The hours of the assignees in steps that can be typed, which still add up: 10 hours of three people are 3.5, 3.25 and
 * 3.25. `null` when there is less than one step for each.
 */
export const getHoursInSteps = (plan: TWorkItemPlan): number[] | null => {
  const people = getHoursOfAssignees(plan);
  const steps = Math.round((plan.estimated_hours ?? 0) / HOURS_STEP);
  if (people.length === 0 || steps < people.length) return null;
  const exact = people.map(({ hours }) => hours / HOURS_STEP);
  const rounded = exact.map((value) => Math.max(1, Math.floor(value + ROUNDING)));
  let missing = steps - rounded.reduce((sum, value) => sum + value, 0);
  while (missing !== 0) {
    // those that rounding took the most from get a step, or those with the most give one
    const scores = rounded.map((value, index) => (missing > 0 ? exact[index] - value : value));
    rounded[scores.indexOf(Math.max(...scores))] += Math.sign(missing);
    missing -= Math.sign(missing);
  }
  return rounded.map((value) => value * HOURS_STEP);
};

/** The sum of the typed hours, `null` while one of them is missing or not valid. */
export const sumTypedHours = (texts: string[]): number | null => {
  const hours = texts.map(parseEstimatedHours);
  return hours.every((value) => typeof value === "number") ? hours.reduce((sum, value) => sum + value, 0) : null;
};

export const isSameHours = (a: number, b: number): boolean => Math.abs(a - b) < ROUNDING;

/**
 * The shares that were typed, in the order of the assignees. Empty when they are all the same, which stays equal when
 * the total changes, and `undefined` while they do not add up to the total.
 */
export const parseHourShares = (
  assigneeIds: string[],
  texts: string[],
  total: number
): TWorkItemHours["hour_shares"] | undefined => {
  const sum = sumTypedHours(texts);
  if (sum === null || !isSameHours(sum, total)) return undefined;
  const hours = texts.map((text) => parseEstimatedHours(text) ?? 0);
  if (hours.every((value) => isSameHours(value, hours[0]))) return {};
  return Object.fromEntries(assigneeIds.map((id, index) => [id, hours[index]]));
};

/**
 * What a work item lacks for taking time in the planning. `null` when it has everything, and also when nobody has begun
 * to plan it. Whether its days are worked is not known here.
 */
export const getPlanGap = (plan: TWorkItemPlan): Exclude<TUnscheduledReason, "days_off"> | null => {
  const hasDates = Boolean(plan.start_date && plan.target_date);
  if (plan.estimated_hours) return hasDates ? null : "no_dates";
  return hasDates && plan.assignee_ids.length > 0 ? "no_hours" : null;
};

/** Which of the dates are missing. */
export const getMissingDates = (
  item: Pick<TWorkItemPlan, "start_date" | "target_date">
): "both" | "start" | "due" | null => {
  if (!item.start_date) return item.target_date ? "start" : "both";
  return item.target_date ? null : "due";
};

/**
 * Earliest due date on which the work item's estimated hours fit within daily working hours starting at `start_date`.
 * Skips non-working weekdays and holidays (and includes make-up working days) unless `is_overtime` is set.
 * When assigned to multiple people, uses the bottleneck assignee's required working days (honoring `hour_shares`
 * and optional per-member `daily_hours`). Returns `null` when hours, start date, or calendar working time are missing.
 */
export const suggestTargetDate = (
  plan: Pick<TWorkItemPlan, "estimated_hours" | "start_date" | "is_overtime" | "assignee_ids" | "hour_shares">,
  calendar: TTargetDateSuggestionCalendar | undefined,
  memberDailyHours?: Record<string, number | null | undefined>
): TPlainDate | null => {
  if (!plan.estimated_hours || plan.estimated_hours <= 0 || !plan.start_date || !calendar) return null;
  if (!(calendar.daily_hours > 0)) return null;

  const people = getHoursOfAssignees({ ...plan, wanted_role: "", target_date: null });
  const requiredDays =
    people.length > 0
      ? Math.max(
          ...people.map(({ memberId, hours }) => {
            const limit = memberDailyHours?.[memberId];
            const dailyHours = limit && limit > 0 ? limit : calendar.daily_hours;
            return Math.max(1, Math.ceil(hours / dailyHours - DAY_ROUNDING));
          })
        )
      : Math.max(1, Math.ceil(plan.estimated_hours / calendar.daily_hours - DAY_ROUNDING));

  if (plan.is_overtime) return addDays(plan.start_date, requiredDays - 1);

  const specialDays = new Map(calendar.days.map((day) => [day.date, day.kind]));
  const workingWeekdays = new Set(calendar.weekdays);
  if (workingWeekdays.size === 0 && !calendar.days.some((day) => day.kind === "working")) return null;

  let cursor = plan.start_date;
  let counted = 0;
  for (let offset = 0; offset < MAX_SUGGEST_SCAN_DAYS; offset++) {
    const special = specialDays.get(cursor);
    const isWorking = special ? special === "working" : workingWeekdays.has(getIsoWeekday(cursor));
    if (isWorking) {
      counted += 1;
      if (counted === requiredDays) return cursor;
    }
    cursor = addDays(cursor, 1);
  }
  return null;
};

const canSuggestTargetDate = (plan: TWorkItemPlan) => Boolean(plan.estimated_hours && plan.start_date);

type TTargetDateEdit = {
  /** The plan before the edit. */
  before: TWorkItemPlan;
  changes: Partial<TWorkItemPlan>;
  suggest: (plan: TWorkItemPlan) => TPlainDate | null;
  /**
   * The due date that was filled in and not touched since, `null` when there is none. Leave it out where that is not
   * known: a due date is then a suggestion when it equals the one for the plan before the edit.
   */
  autoFilled?: TPlainDate | null;
};

/** Whether the due date is a suggestion that nobody has changed. */
export const isSuggestedTargetDate = ({
  before,
  suggest,
  autoFilled,
}: Pick<TTargetDateEdit, "before" | "suggest" | "autoFilled">): boolean =>
  Boolean(before.target_date) && before.target_date === (autoFilled === undefined ? suggest(before) : autoFilled);

/**
 * The due date that an edit of the plan brings along, `undefined` when it stays as it is. An empty one is only filled by
 * the edit that completes hours and start date, so that one that was cleared stays empty. A suggestion follows the plan,
 * and any other due date is never touched.
 */
export const getTargetDateChange = (edit: TTargetDateEdit): TPlainDate | null | undefined => {
  const { before, changes, suggest, autoFilled } = edit;
  if ("target_date" in changes) return undefined;
  const after = { ...before, ...changes };

  if (!before.target_date) {
    const isCompleted = !canSuggestTargetDate(before) && canSuggestTargetDate(after);
    return (isCompleted && suggest(after)) || undefined;
  }

  if (!isSuggestedTargetDate(edit)) return undefined;
  // a saved due date may have been chosen, so only one that is known to be filled in goes away with its reason
  if (!canSuggestTargetDate(after)) return autoFilled === undefined ? undefined : null;
  const suggested = suggest(after);
  if (suggested) return suggested === before.target_date ? undefined : suggested;
  // nothing to suggest: keep it, unless the work item would end before it starts
  return after.start_date && after.start_date > before.target_date ? null : undefined;
};

const PLANNED_PROPERTIES: ReadonlySet<string> = new Set([
  "estimated_hours",
  "is_overtime",
  "wanted_role",
  "hour_shares",
  "start_date",
  "target_date",
  "assignee_ids",
  "state_id",
  "archived_at",
  // what the planning shows of it
  "name",
] satisfies (keyof TIssue)[]);

/** Whether a change of a work item can change what the planning shows. */
export const isPlanningChange = (changes: Partial<TIssue>): boolean =>
  Object.keys(changes).some((key) => PLANNED_PROPERTIES.has(key));
