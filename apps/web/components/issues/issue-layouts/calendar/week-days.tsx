/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { combine } from "@atlaskit/pragmatic-drag-and-drop/combine";
import { dropTargetForElements } from "@atlaskit/pragmatic-drag-and-drop/element/adapter";
import { observer } from "mobx-react";
// plane imports
import { ALL_ISSUES } from "@plane/constants";
import type {
  TCalendarDisplayMode,
  TGroupedIssues,
  TIssue,
  TIssueMap,
  TPaginationData,
  ICalendarDate,
  ICalendarWeek,
} from "@plane/types";
import {
  buildCalendarWeekSpanLanes,
  cn,
  formatDateToken,
  getOrderedDays,
  renderFormattedPayloadDate,
} from "@plane/utils";
// hooks
import { highlightIssueOnDrop } from "@/components/issues/issue-layouts/utils";
import { useUserProfile } from "@/hooks/store/user";
// types
import type { ICycleIssuesFilter } from "@/store/issue/cycle";
import type { IModuleIssuesFilter } from "@/store/issue/module";
import type { IProjectIssuesFilter } from "@/store/issue/project";
import type { IProjectViewIssuesFilter } from "@/store/issue/project-views";
import type { TRenderQuickActions } from "../list/list-view-types";
import { CalendarDayTile } from "./day-tile";
import { CalendarIssueBlockRoot } from "./issue-block-root";
import { CalendarQuickAddIssueActions } from "./quick-add-issue-actions";

type Props = {
  issuesFilterStore: IProjectIssuesFilter | IModuleIssuesFilter | ICycleIssuesFilter | IProjectViewIssuesFilter;
  issues: TIssueMap | undefined;
  groupedIssueIds: TGroupedIssues;
  week: ICalendarWeek | undefined;
  quickActions: TRenderQuickActions;
  loadMoreIssues: (dateString?: string) => void;
  getPaginationData: (groupId: string | undefined) => TPaginationData | undefined;
  getGroupIssueCount: (groupId: string | undefined) => number | undefined;
  enableQuickIssueCreate?: boolean;
  disableIssueCreation?: boolean;
  quickAddCallback?: (projectId: string | null | undefined, data: TIssue) => Promise<TIssue | undefined>;
  handleDragAndDrop: (
    issueId: string | undefined,
    issueProjectId: string | undefined,
    sourceDate: string | undefined,
    destinationDate: string | undefined
  ) => Promise<void>;
  addIssuesToView?: (issueIds: string[]) => Promise<any>;
  readOnly?: boolean;
  selectedDate: Date;
  setSelectedDate: (date: Date) => void;
  canEditProperties: (projectId: string | undefined) => boolean;
  isEpic?: boolean;
  displayMode?: TCalendarDisplayMode;
};

type TRangeDropCellProps = {
  dateKey: string;
  isWeekend: boolean;
  issues: TIssueMap | undefined;
  handleDragAndDrop: Props["handleDragAndDrop"];
  onHoverDate: (dateKey: string | null) => void;
};

const CalendarRangeDropCell = observer(function CalendarRangeDropCell(props: TRangeDropCellProps) {
  const { dateKey, isWeekend, issues, handleDragAndDrop, onHoverDate } = props;
  const [isDraggingOver, setIsDraggingOver] = useState(false);
  const cellRef = useRef<HTMLDivElement | null>(null);

  const handleDrop = useEffectEvent((sourceData: { id: string; date: string }, destinationDate: string) => {
    const issueDetails = issues?.[sourceData?.id];
    void handleDragAndDrop(sourceData?.id, issueDetails?.project_id ?? undefined, sourceData?.date, destinationDate);
  });

  useEffect(() => {
    const element = cellRef.current;
    if (!element) return;

    return combine(
      dropTargetForElements({
        element,
        getData: () => ({ date: dateKey }),
        onDragEnter: () => setIsDraggingOver(true),
        onDragLeave: () => setIsDraggingOver(false),
        onDrop: ({ source, self }) => {
          setIsDraggingOver(false);
          const sourceData = source?.data as { id: string; date: string } | undefined;
          const destinationData = self?.data as { date: string } | undefined;
          if (!sourceData || !destinationData) return;

          handleDrop(sourceData, destinationData.date);
          highlightIssueOnDrop(source?.element?.id, false);
        },
      })
    );
  }, [dateKey]);

  const normalBackground = isWeekend ? "bg-layer-1" : "bg-layer-transparent";
  const draggingOverBackground = isWeekend ? "bg-layer-1" : "bg-layer-transparent-hover";

  return (
    <div
      ref={cellRef}
      onMouseEnter={() => onHoverDate(dateKey)}
      className={cn("h-full w-full", isDraggingOver ? `${draggingOverBackground} opacity-70` : normalBackground)}
    />
  );
});

export const CalendarWeekDays = observer(function CalendarWeekDays(props: Props) {
  const {
    issuesFilterStore,
    issues,
    groupedIssueIds,
    handleDragAndDrop,
    week,
    loadMoreIssues,
    getPaginationData,
    getGroupIssueCount,
    quickActions,
    enableQuickIssueCreate,
    disableIssueCreation,
    quickAddCallback,
    addIssuesToView,
    readOnly = false,
    selectedDate,
    setSelectedDate,
    canEditProperties,
    isEpic = false,
    displayMode = "due_date",
  } = props;
  // states
  const [hoveredDateKey, setHoveredDateKey] = useState<string | null>(null);
  // hooks
  const { data } = useUserProfile();
  const startOfWeek = data?.start_of_the_week;

  const calendarLayout = issuesFilterStore?.issueFilters?.displayFilters?.calendar?.layout ?? "month";
  const showWeekends = issuesFilterStore?.issueFilters?.displayFilters?.calendar?.show_weekends ?? false;

  if (!week) return null;

  const shouldShowDay = (dayDate: Date) => {
    if (showWeekends) return true;
    const day = dayDate.getDay();
    return !(day === 0 || day === 6);
  };

  const sortedWeekDays = getOrderedDays(Object.values(week), (item) => item.date.getDay(), startOfWeek);
  const visibleDays = sortedWeekDays.filter((date) => shouldShowDay(date.date));

  if (displayMode !== "date_range") {
    return (
      <div
        className={cn("grid divide-subtle-1 md:divide-x-[0.5px]", {
          "grid-cols-7": showWeekends,
          "grid-cols-5": !showWeekends,
          "h-full": calendarLayout !== "month",
        })}
      >
        {visibleDays.map((date: ICalendarDate) => (
          <CalendarDayTile
            selectedDate={selectedDate}
            setSelectedDate={setSelectedDate}
            issuesFilterStore={issuesFilterStore}
            key={renderFormattedPayloadDate(date.date)}
            date={date}
            issues={issues}
            groupedIssueIds={groupedIssueIds}
            loadMoreIssues={loadMoreIssues}
            getPaginationData={getPaginationData}
            getGroupIssueCount={getGroupIssueCount}
            enableQuickIssueCreate={enableQuickIssueCreate}
            disableIssueCreation={disableIssueCreation}
            quickActions={quickActions}
            quickAddCallback={quickAddCallback}
            addIssuesToView={addIssuesToView}
            readOnly={readOnly}
            handleDragAndDrop={handleDragAndDrop}
            canEditProperties={canEditProperties}
            isEpic={isEpic}
            displayMode={displayMode}
          />
        ))}
      </div>
    );
  }

  const isMonthLayout = calendarLayout === "month";
  const visibleDateKeys = visibleDays.map((d) => renderFormattedPayloadDate(d.date) ?? "");
  const allIssueIds = groupedIssueIds?.[ALL_ISSUES] ?? [];
  const allIssues = allIssueIds.map((id) => issues?.[id]).filter((issue): issue is TIssue => Boolean(issue));
  const lanes = buildCalendarWeekSpanLanes(visibleDateKeys, allIssues);
  const gridColsClass = showWeekends ? "grid-cols-7" : "grid-cols-5";

  return (
    <div
      className={cn("relative", {
        "h-full": !isMonthLayout,
      })}
      onMouseLeave={() => setHoveredDateKey(null)}
    >
      {/* Desktop spanning week row */}
      <div
        className={cn("relative hidden md:flex md:flex-col", {
          "min-h-[7rem]": isMonthLayout,
          "h-full": !isMonthLayout,
        })}
      >
        {/* Background day columns (drop targets + weekend tint) */}
        <div className={cn("absolute inset-0 grid divide-x-[0.5px] divide-subtle-1", gridColsClass)}>
          {visibleDays.map((date, idx) => {
            const dateKey = visibleDateKeys[idx];
            const isWeekend = [0, 6].includes(date.date.getDay());
            return (
              <CalendarRangeDropCell
                key={dateKey}
                dateKey={dateKey}
                isWeekend={isWeekend}
                issues={issues}
                handleDragAndDrop={handleDragAndDrop}
                onHoverDate={setHoveredDateKey}
              />
            );
          })}
        </div>

        {/* Foreground date headers */}
        <div className={cn("pointer-events-none relative grid", gridColsClass)}>
          {visibleDays.map((date, idx) => {
            const dateKey = visibleDateKeys[idx];
            const isToday = date.date.toDateString() === new Date().toDateString();
            return (
              <div
                key={dateKey}
                className={cn(
                  "flex flex-shrink-0 items-center justify-end gap-1 px-2 py-1.5 text-right text-caption-sm-regular",
                  isMonthLayout ? (date.is_current_month ? "font-medium" : "text-tertiary") : "font-medium"
                )}
              >
                {date.date.getDate() === 1 && <span>{formatDateToken(date.date, "MMM")}</span>}
                {isToday ? (
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-accent-primary text-on-color">
                    {date.date.getDate()}
                  </span>
                ) : (
                  <>{date.date.getDate()}</>
                )}
              </div>
            );
          })}
        </div>

        {/* Spanning work item lanes */}
        {lanes.length > 0 && (
          <div className="pointer-events-none relative flex flex-col gap-1 py-0.5">
            {lanes.map((lane) => (
              <div key={lane.map((segment) => segment.item.id).join("-")} className={cn("grid", gridColsClass)}>
                {lane.map((segment) => (
                  <div
                    key={`${segment.item.id}-${segment.segmentStartDate}`}
                    style={{ gridColumn: `${segment.startCol + 1} / span ${segment.spanCols}` }}
                    className={cn("pointer-events-auto relative cursor-pointer", {
                      "pl-2": !segment.continuesBefore,
                      "pr-2": !segment.continuesAfter,
                    })}
                  >
                    <CalendarIssueBlockRoot
                      issueId={segment.item.id}
                      quickActions={quickActions}
                      isDragDisabled={readOnly}
                      canEditProperties={canEditProperties}
                      isEpic={isEpic}
                      dragDate={segment.segmentStartDate}
                      spanDays={segment.totalDays}
                      continuesBefore={segment.continuesBefore}
                      continuesAfter={segment.continuesAfter}
                    />
                  </div>
                ))}
              </div>
            ))}
          </div>
        )}

        {/* Quick add buttons row */}
        {enableQuickIssueCreate && !disableIssueCreation && !readOnly && (
          <div className={cn("pointer-events-none relative mt-auto grid pb-1", gridColsClass)}>
            {visibleDays.map((_, idx) => {
              const dateKey = visibleDateKeys[idx];
              return (
                <div
                  key={dateKey}
                  className="pointer-events-auto px-2 py-0.5"
                  onMouseEnter={() => setHoveredDateKey(dateKey)}
                >
                  <CalendarQuickAddIssueActions
                    prePopulatedData={{
                      start_date: dateKey,
                      target_date: dateKey,
                    }}
                    quickAddCallback={quickAddCallback}
                    addIssuesToView={addIssuesToView}
                    isEpic={isEpic}
                    isHovered={hoveredDateKey === dateKey}
                  />
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Mobile date selector row */}
      <div className={cn("grid divide-subtle-1 md:hidden", gridColsClass)}>
        {visibleDays.map((date, idx) => {
          const dateKey = visibleDateKeys[idx];
          const isToday = date.date.toDateString() === new Date().toDateString();
          const isSelectedDate = date.date.toDateString() === selectedDate.toDateString();
          const isWeekend = [0, 6].includes(date.date.getDay());
          return (
            <button
              key={dateKey}
              type="button"
              onClick={() => setSelectedDate(date.date)}
              className={cn(
                "mx-auto flex h-full w-full cursor-pointer flex-col items-center justify-start py-2.5 text-body-xs-medium opacity-80",
                {
                  "bg-layer-2": !isWeekend,
                }
              )}
            >
              <span
                className={cn("flex size-6 items-center justify-center rounded-full", {
                  "bg-accent-primary text-on-color": isSelectedDate,
                  "bg-accent-primary/10 text-accent-primary": isToday && !isSelectedDate,
                })}
              >
                {date.date.getDate()}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
});
