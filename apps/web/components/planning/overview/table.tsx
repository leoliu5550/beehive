/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { KeyboardEvent } from "react";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { TLoad, TOverviewScale } from "@plane/services";
import { countBookedDays, getIsoWeekday, hasMonthLabel, sumDays } from "@plane/services";
import type { TPlainDate, TPlanningColumn, TPlanningMember, TPlanningProject, TResourceBooking } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { PlanningColumnLabel } from "../column-label";
import { PersonName, usePersonName } from "../person-name";
import type { TProjectColor } from "../project-colors";
import { usePlanningFormat } from "../use-planning-format";
import type { TCellItem } from "./cell";
import { OverviewCell } from "./cell";
import { LoadBadge } from "./load-badge";

const NAME_WIDTH = 200;
const LOAD_WIDTH = 136;
const COLUMN_WIDTH = 104;
const WEEKEND_WIDTH = 72;

const ARROWS: Record<string, [rows: number, cells: number]> = {
  ArrowUp: [-1, 0],
  ArrowDown: [1, 0],
  ArrowLeft: [0, -1],
  ArrowRight: [0, 1],
};

/** Moves the focus between the cells with the arrow keys. */
const handleArrowKeys = (event: KeyboardEvent<HTMLTableElement>) => {
  const step = ARROWS[event.key];
  const cell = (event.target as HTMLElement).closest<HTMLTableCellElement>("td, th");
  const row = cell?.closest("tr");
  if (!step || !cell || !row) return;
  const rows = [...event.currentTarget.rows].filter((item) => item.querySelector("button"));
  const next = rows[rows.indexOf(row) + step[0]]?.cells[cell.cellIndex + step[1]]?.querySelector("button");
  if (!next) return;
  event.preventDefault();
  next.focus();
};

export type TOverviewPerson = {
  member: TPlanningMember;
  load: TLoad;
};

type Props = {
  scale: TOverviewScale;
  columns: TPlanningColumn[];
  today: TPlainDate;
  people: TOverviewPerson[];
  /** Projects with open positions. */
  openPositions: { project: TPlanningProject; bookings: TResourceBooking[] }[];
  getProject: (projectId: string) => { name: string; color: TProjectColor };
  /** Without a column, for the whole period. */
  onOpenPerson: (memberId: string, column?: TPlanningColumn) => void;
  onOpenPositions: (projectId: string, column?: TPlanningColumn) => void;
};

/** One row per person, one column per day or week. */
export const OverviewTable = observer(function OverviewTable(props: Props) {
  const { scale, columns, today, people, openPositions, getProject, onOpenPerson, onOpenPositions } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const range = { from: columns[0].from, to: columns[columns.length - 1].to };
  const days = columns.map((column, index) => ({
    column,
    hasMonth: hasMonthLabel(column.from, index),
    label: format.shortRange(column),
    isToday: column.from <= today && today <= column.to,
    isWeekend: scale === "week" && getIsoWeekday(column.from) > 5,
  }));
  const minWidth =
    NAME_WIDTH + LOAD_WIDTH + days.reduce((sum, { isWeekend }) => sum + (isWeekend ? WEEKEND_WIDTH : COLUMN_WIDTH), 0);

  const getPersonItems = (member: TPlanningMember, column: TPlanningColumn): TCellItem[] =>
    Object.entries(sumDays(member.days, column.from, column.to).by_project)
      .map(([projectId, hours]) => {
        const { name, color } = getProject(projectId);
        return { key: projectId, label: name, hours, color };
      })
      .sort((a, b) => b.hours - a.hours);

  const getOpenItems = (bookings: TResourceBooking[], column: TPlanningColumn): TCellItem[] =>
    bookings
      .map((booking) => ({
        key: booking.id,
        label: booking.title,
        hours: countBookedDays(booking, column.from, column.to) * booking.hours_per_day,
        color: getProject(booking.project_id).color,
      }))
      .filter((item) => item.hours > 0);

  const getOpenHours = (bookings: TResourceBooking[]) =>
    getOpenItems(bookings, range).reduce((sum, item) => sum + item.hours, 0);

  const nameClassName =
    "sticky left-0 z-10 border-r border-b border-subtle bg-surface-1 p-0 text-left align-top font-regular";
  const nameButtonClassName =
    "flex min-h-11 w-full min-w-0 items-center gap-2 px-3 py-2 text-left text-body-sm-medium text-primary outline-none hover:bg-layer-transparent-hover focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-inset";
  const loadClassName = "sticky right-0 z-10 border-b border-l border-subtle bg-surface-1 px-3 py-2 align-top";

  return (
    <table
      className="w-full table-fixed border-separate border-spacing-0"
      style={{ minWidth }}
      onKeyDown={handleArrowKeys}
    >
      <colgroup>
        <col style={{ width: NAME_WIDTH }} />
        {days.map(({ column, isWeekend }) => (
          <col key={column.from} style={isWeekend ? { width: WEEKEND_WIDTH } : undefined} />
        ))}
        <col style={{ width: LOAD_WIDTH }} />
      </colgroup>
      <thead className="text-body-xs-medium text-tertiary">
        <tr>
          <th
            scope="col"
            className="sticky top-0 left-0 z-30 border-r border-b border-subtle bg-surface-1 px-3 py-2 text-left"
          >
            {t("planning.person")}
          </th>
          {days.map(({ column, label, hasMonth, isToday }) => (
            <th
              key={column.from}
              scope="col"
              title={label}
              aria-current={isToday ? "date" : undefined}
              className={cn("sticky top-0 z-20 border-r border-b border-subtle bg-surface-1 px-1.5 py-2 text-left", {
                "text-accent-primary": isToday,
              })}
            >
              <PlanningColumnLabel column={column} label={label} hasMonth={hasMonth} />
            </th>
          ))}
          <th
            scope="col"
            className="sticky top-0 right-0 z-30 border-b border-l border-subtle bg-surface-1 px-3 py-2 text-left"
          >
            {t("planning.overview.load")}
          </th>
        </tr>
      </thead>
      {openPositions.length > 0 && (
        <tbody>
          <tr>
            <th
              scope="rowgroup"
              colSpan={columns.length + 2}
              className="border-b border-subtle bg-layer-1 p-0 text-left text-body-xs-semibold text-secondary"
            >
              <span className="sticky left-0 inline-block px-3 py-1.5">{t("planning.open_positions")}</span>
            </th>
          </tr>
          {openPositions.map(({ project, bookings }) => (
            <tr key={project.id}>
              <th scope="row" className={nameClassName}>
                <button
                  type="button"
                  className={nameButtonClassName}
                  title={project.name}
                  onClick={() => onOpenPositions(project.id)}
                >
                  <span aria-hidden className={cn("size-2 shrink-0 rounded-full", getProject(project.id).color.dot)} />
                  <span className="truncate">{project.name}</span>
                </button>
              </th>
              {days.map(({ column, label, isToday, isWeekend }) => (
                <OverviewCell
                  key={column.from}
                  label={`${project.name}, ${label}`}
                  items={getOpenItems(bookings, column)}
                  isOpenPosition
                  isToday={isToday}
                  isWeekend={isWeekend}
                  onOpen={() => onOpenPositions(project.id, column)}
                />
              ))}
              <td className={loadClassName}>
                <span className="text-body-xs-regular text-secondary">{format.hours(getOpenHours(bookings))}</span>
              </td>
            </tr>
          ))}
        </tbody>
      )}
      <tbody>
        {openPositions.length > 0 && (
          <tr>
            <th
              scope="rowgroup"
              colSpan={columns.length + 2}
              className="border-b border-subtle bg-layer-1 p-0 text-left text-body-xs-semibold text-secondary"
            >
              <span className="sticky left-0 inline-block px-3 py-1.5">{t("planning.person")}</span>
            </th>
          </tr>
        )}
        {people.map(({ member, load }) => (
          <tr key={member.member_id}>
            <th scope="row" className={nameClassName}>
              <button type="button" className={nameButtonClassName} onClick={() => onOpenPerson(member.member_id)}>
                <PersonName memberId={member.member_id} />
              </button>
            </th>
            {days.map(({ column, label, isToday, isWeekend }) => (
              <OverviewCell
                key={column.from}
                label={`${getPersonName(member.member_id)}, ${label}`}
                items={getPersonItems(member, column)}
                isOverbooked={load.overbookedDates.some((date) => column.from <= date && date <= column.to)}
                isToday={isToday}
                isWeekend={isWeekend}
                onOpen={() => onOpenPerson(member.member_id, column)}
              />
            ))}
            <td className={loadClassName}>
              <span className="flex flex-col items-start gap-1">
                <LoadBadge load={load} />
                <span className="text-body-xs-regular whitespace-nowrap text-tertiary tabular-nums">
                  {t("planning.overview.of_capacity", {
                    hours: format.number(member.total_hours),
                    capacity: format.number(member.capacity_hours),
                  })}
                </span>
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
});
