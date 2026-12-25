/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TLoad } from "@plane/services";
import { countBookedDays, sumDays } from "@plane/services";
import type { TPlanningCalendar, TPlanningColumn, TPlanningMember, TResourceBooking } from "@plane/types";
// local imports
import type { TProjectColor } from "../project-colors";
import { usePlanningFormat } from "../use-planning-format";

export type TGetProject = (projectId: string) => { name: string; color: TProjectColor };

export type TCellItem = {
  key: string;
  label: string;
  hours: number;
  isOvertime: boolean;
  color: TProjectColor;
};

/** What a person, or a project with open positions, has in a column. Open positions have no load. */
export type TCell = { items: TCellItem[]; load?: TLoad };

/** The projects that a person works for, overtime after the ordinary hours. */
export const getPersonItems = (
  member: TPlanningMember,
  column: TPlanningColumn,
  getProject: TGetProject
): TCellItem[] => {
  const sum = sumDays(member.days, column.from, column.to);
  const toItems = (byProject: Record<string, number>, isOvertime: boolean) =>
    Object.entries(byProject)
      .map(([projectId, hours]) => {
        const { name, color } = getProject(projectId);
        return { key: `${projectId}-${isOvertime}`, label: name, hours, isOvertime, color };
      })
      // oxlint-disable-next-line unicorn/no-array-sort
      .sort((a, b) => b.hours - a.hours);
  return [...toItems(sum.by_project, false), ...toItems(sum.overtime_by_project, true)];
};

export const getOpenItems = (
  bookings: TResourceBooking[],
  column: TPlanningColumn,
  calendar: TPlanningCalendar,
  getProject: TGetProject
): TCellItem[] =>
  bookings
    .map((booking) => ({
      key: booking.id,
      label: booking.title,
      hours: countBookedDays(booking, column.from, column.to, calendar) * booking.hours_per_day,
      isOvertime: booking.is_overtime,
      color: getProject(booking.project_id).color,
    }))
    .filter((item) => item.hours > 0);

export const sumItems = (items: TCellItem[]) => ({
  hours: items.reduce((sum, item) => sum + (item.isOvertime ? 0 : item.hours), 0),
  overtime: items.reduce((sum, item) => sum + (item.isOvertime ? item.hours : 0), 0),
});

/** What a cell says, for the screen, for screen readers and for the export alike. */
export const useCellTexts = () => {
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();

  const getAway = (load: TLoad | undefined) =>
    load && load.absentHours > 0 ? format.away(load.absentHours, load.availableHours === 0) : null;

  /** By how much a person is overbooked. */
  const getExcess = (load: TLoad): string =>
    t("planning.overview.hours_over", { hours: format.number(load.excessHours) });

  /** How much time a person has left, or why there is none. */
  const getLeft = (load: TLoad): string => {
    switch (load.status) {
      case "over":
        return getExcess(load);
      case "full":
        return t("planning.overview.full");
      case "none":
        return getAway(load) ?? t("planning.day_off");
      default:
        return t("planning.overview.hours_left", { hours: format.number(load.freeHours) });
    }
  };

  /** What is less important than the hours left, but changes how to read them. */
  const getLeftDetails = (load: TLoad): string[] =>
    [
      load.status === "over" &&
        load.freeHours > 0 &&
        t("planning.overview.hours_left", { hours: format.number(load.freeHours) }),
      load.status !== "none" && getAway(load),
      load.overtimeHours > 0 && format.overtime(load.overtimeHours),
    ].filter((text) => typeof text === "string");

  const getItem = (item: TCellItem) =>
    `${item.label} ${item.isOvertime ? format.overtime(item.hours) : format.hours(item.hours)}`;

  /** All that is known about a cell, line by line. */
  const getDetails = ({ items, load }: TCell): string[] =>
    [load?.status === "over" && getExcess(load), getAway(load), ...items.map(getItem)].filter(
      (text) => typeof text === "string"
    );

  /** What a cell shows when it is about the hours left. */
  const getLeftLines = ({ items, load }: TCell): string[] => {
    if (load) return [getLeft(load), ...getLeftDetails(load)];
    return items.length > 0 ? [format.planned(sumItems(items))] : [];
  };

  return { getAway, getExcess, getLeft, getLeftDetails, getDetails, getLeftLines };
};
