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
import { getDatesInRange, getLoad, hasMonthLabel, isHoursLeftScale, isWorkingDay } from "@plane/services";
import type { TPlainDate, TPlanningCalendar, TPlanningColumn, TPlanningMember } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { PlanningColumnLabel } from "../column-label";
import { PersonName, usePersonName } from "../person-name";
import { usePlanningFormat } from "../use-planning-format";
import { OverviewCell } from "./cell";
import { LoadBadge } from "./load-badge";
import type { TGetProject, TOpenProject } from "./use-cell-texts";
import { getOpenCell, getPersonItems } from "./use-cell-texts";

const LOAD_WIDTH = 136;
const DAY_OFF_WIDTH = 72;
/** Eight weeks fit next to the sidebar on a screen of 1280 pixels. */
const WIDTHS = { projects: { name: 200, column: 104 }, hoursLeft: { name: 168, column: 84 } };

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
  calendar: TPlanningCalendar;
  getDayNames: (column: TPlanningColumn) => string[];
  today: TPlainDate;
  people: TOverviewPerson[];
  /** Projects with open positions, or work items that nobody is assigned to. */
  openPositions: TOpenProject[];
  getProject: TGetProject;
  /** Without a column, for the whole period. */
  onOpenPerson: (memberId: string, column?: TPlanningColumn) => void;
  onOpenPositions: (projectId: string, column?: TPlanningColumn) => void;
};

/** One row per person, one column per day or week. */
export const OverviewTable = observer(function OverviewTable(props: Props) {
  const { scale, columns, calendar, getDayNames, today, people, openPositions, getProject } = props;
  const { onOpenPerson, onOpenPositions } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const range = { from: columns[0].from, to: columns[columns.length - 1].to };
  const isHoursLeft = isHoursLeftScale(scale);
  const widths = isHoursLeft ? WIDTHS.hoursLeft : WIDTHS.projects;
  const days = columns.map((column, index) => {
    const dayNames = getDayNames(column);
    const isDayOff = getDatesInRange(column.from, column.to).every((date) => !isWorkingDay(calendar, date));
    return {
      column,
      dayNames,
      hasMonth: hasMonthLabel(column.from, index),
      label: [format.shortRange(column), ...dayNames].join(", "),
      isToday: column.from <= today && today <= column.to,
      isDayOff,
      // the name of a holiday needs its room
      isNarrow: scale === "week" && isDayOff && dayNames.length === 0,
    };
  });
  // eight weeks have no room for ranges, and a month only for those without a year
  const isShort =
    scale === "eight_weeks" ||
    (scale === "month" && columns.some(({ from, to }) => from.slice(0, 4) !== to.slice(0, 4)));
  const minWidth =
    widths.name + LOAD_WIDTH + days.reduce((sum, { isNarrow }) => sum + (isNarrow ? DAY_OFF_WIDTH : widths.column), 0);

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
        <col style={{ width: widths.name }} />
        {days.map(({ column, isNarrow }) => (
          <col key={column.from} style={isNarrow ? { width: DAY_OFF_WIDTH } : undefined} />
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
          {days.map(({ column, label, dayNames, hasMonth, isToday }) => (
            <th
              key={column.from}
              scope="col"
              title={label}
              aria-current={isToday ? "date" : undefined}
              className={cn(
                "sticky top-0 z-20 border-r border-b border-subtle bg-surface-1 px-1.5 py-2 text-left align-top",
                {
                  "text-accent-primary": isToday,
                }
              )}
            >
              <PlanningColumnLabel
                column={column}
                label={format.shortRange(column)}
                hasMonth={hasMonth}
                dayNames={dayNames}
                isShort={isShort}
              />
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
          {openPositions.map((openProject) => {
            const { project } = openProject;
            return (
              <tr key={project.id}>
                <th scope="row" className={nameClassName}>
                  <button
                    type="button"
                    className={nameButtonClassName}
                    title={project.name}
                    onClick={() => onOpenPositions(project.id)}
                  >
                    <span
                      aria-hidden
                      className={cn("size-2 shrink-0 rounded-full", getProject(project.id).color.dot)}
                    />
                    <span className="truncate">{project.name}</span>
                  </button>
                </th>
                {days.map(({ column, label, isToday, isDayOff }) => (
                  <OverviewCell
                    key={column.from}
                    label={`${project.name}, ${label}`}
                    {...getOpenCell(openProject, column, calendar, getProject)}
                    isHoursLeft={isHoursLeft}
                    isOpenPosition
                    isToday={isToday}
                    isDayOff={isDayOff}
                    onOpen={() => onOpenPositions(project.id, column)}
                  />
                ))}
                <td className={loadClassName}>
                  <span className="text-body-xs-regular text-secondary">
                    {format.planned(getOpenCell(openProject, range, calendar, getProject).planned)}
                  </span>
                </td>
              </tr>
            );
          })}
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
            {days.map(({ column, label, isToday, isDayOff }) => (
              <OverviewCell
                key={column.from}
                label={`${getPersonName(member.member_id)}, ${label}`}
                items={getPersonItems(member, column, getProject)}
                load={getLoad(member, calendar, column.from, column.to)}
                isHoursLeft={isHoursLeft}
                isToday={isToday}
                isDayOff={isDayOff}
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
                {member.daily_hours !== undefined && member.daily_hours !== calendar.daily_hours && (
                  <span className="text-caption-sm-regular whitespace-nowrap text-tertiary tabular-nums">
                    {t("planning.hours_per_day", { hours: format.number(member.daily_hours) })}
                  </span>
                )}
                {member.overtime_hours > 0 && (
                  <span className="text-body-xs-regular text-secondary tabular-nums">
                    {`+ ${format.overtime(member.overtime_hours)}`}
                  </span>
                )}
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
});
