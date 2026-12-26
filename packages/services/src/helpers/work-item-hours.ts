/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TIssue, TUnscheduledReason, TWorkItemHours } from "@plane/types";

export const HOURS_STEP = 0.25;
export const MAX_ESTIMATED_HOURS = 9999;

const ROUNDING = 0.001;

/** All that decides how a work item is planned. */
export type TWorkItemPlan = TWorkItemHours & Pick<TIssue, "start_date" | "target_date" | "assignee_ids">;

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
