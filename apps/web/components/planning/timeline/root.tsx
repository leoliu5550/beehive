/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { AddOutline, GroupOutline } from "@makeplane/propel/icons";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TTimelineScale } from "@plane/services";
import {
  getDefaultRange,
  getPlannedHours,
  getSpecialDays,
  getPosition,
  hasMonthLabel,
  getTimelineColumns,
  shiftTimeline,
  toPlainDate,
  withExactHours,
} from "@plane/services";
import type { TPlannedWorkItem, TPlanningCalendar, TPlanningColumn, TResourceBooking } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { IssuePeekOverview } from "@/components/issues/peek-overview";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions } from "@/hooks/store/user";
import { usePlannedWork, useProjectBookings, useTakenTime } from "@/hooks/use-planning";
import { useWorkCalendar } from "@/hooks/use-work-calendar";
// local imports
import { BookingDialog } from "../booking-dialog";
import { BookingsDialog } from "../bookings-dialog";
import { PlanningColumnLabel } from "../column-label";
import { PlanningLoadError } from "../load-error";
import { PersonName, usePersonName } from "../person-name";
import { PlanningToolbar } from "../toolbar";
import type { TBookingTarget } from "../use-booking-form";
import { usePlanningFormat } from "../use-planning-format";
import { TimelineLegend } from "./legend";
import { TimelineRow } from "./row";
import { UnscheduledWorkItems } from "./unscheduled";

const SCALES: TTimelineScale[] = ["day", "week", "month"];
const MIN_COLUMN_WIDTH: Record<TTimelineScale, number> = { day: 64, week: 80, month: 140 };
const NAME_WIDTH = 224;

type Props = {
  workspaceSlug: string;
  projectId: string;
};

/** Who is planned for the project and when, and which positions are still open. */
export const ProjectPlanningRoot = observer(function ProjectPlanningRoot(props: Props) {
  const { workspaceSlug, projectId } = props;
  // states
  const [scale, setScale] = useState<TTimelineScale>("day");
  const [anchor, setAnchor] = useState(() => toPlainDate(new Date()));
  const [target, setTarget] = useState<TBookingTarget | null>(null);
  const [openedBooking, setOpenedBooking] = useState<TResourceBooking | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const {
    project: { getProjectMemberIds },
  } = useMember();
  const { getProjectAbilities } = useUserPermissions();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const today = toPlainDate(new Date());
  const { canManageBookings: canEdit } = getProjectAbilities(workspaceSlug, projectId);
  const columns = getTimelineColumns(scale, anchor);
  const range: TPlanningColumn = { from: columns[0].from, to: columns[columns.length - 1].to };
  // data
  const { data: bookings, error, mutate } = useProjectBookings(workspaceSlug, projectId, range);
  const { data: calendar, error: calendarError, mutate: mutateCalendar } = useWorkCalendar(workspaceSlug, range);
  const { data: work, error: workError, mutate: mutateWork } = usePlannedWork(workspaceSlug, projectId, range);
  const { data: people } = useTakenTime(workspaceSlug, projectId, range);

  const openPositions = (bookings ?? []).filter((booking) => !booking.member_id);
  const bookedIds = (bookings ?? []).flatMap((booking) => booking.member_id ?? []);
  // whoever left the project stays visible for as long as something is planned for them
  const workerIds = (work?.items ?? []).flatMap((item) => item.member_id ?? []);
  const memberIds = [...new Set([...(getProjectMemberIds(projectId, false) ?? []), ...bookedIds, ...workerIds])];
  const isEmpty = bookings?.length === 0 && work?.items.length === 0;

  const openCreate = (memberId: string | null) => {
    if (!calendar) return;
    setTarget({
      mode: "create",
      projectId,
      memberId,
      // in the period that is on screen
      range: getDefaultRange(range.from <= today && today <= range.to ? today : range.from, calendar),
      calendar,
    });
  };

  const openBooking = (booking: TResourceBooking) => {
    if (canEdit && booking.member_id) setTarget({ mode: "edit", booking });
    // an open position is either changed or filled, and members only look
    else setOpenedBooking(booking);
  };

  const getColumnLabel = (column: TPlanningColumn) =>
    scale === "month" ? format.month(column.from) : format.shortRange(column);

  const renderHours = (list: TResourceBooking[], items: TPlannedWorkItem[], days: TPlanningCalendar) => (
    <span className="text-body-xs-regular text-tertiary">
      {format.planned(getPlannedHours(list, withExactHours(items, range, days), range.from, range.to, days))}
    </span>
  );

  const renderContent = () => {
    // without the calendar, holidays would look like working days
    if (!bookings || !work || !calendar)
      return error || workError || calendarError ? (
        <PlanningLoadError
          error={error ?? workError ?? calendarError}
          onRetry={() => void Promise.all([mutate(), mutateWork(), mutateCalendar()])}
        />
      ) : (
        <Loader className="flex flex-col gap-3 p-page-x">
          {["a", "b", "c", "d", "e"].map((key) => (
            <Loader.Item key={key} height="44px" />
          ))}
        </Loader>
      );

    const openWorkItems = work.items.filter((item) => !item.member_id);
    const getDayNames = (column: TPlanningColumn) =>
      // months are too long to say which days are meant
      scale === "month" ? [] : [...new Set(getSpecialDays(calendar, column).flatMap(({ name }) => name || []))];
    const hasDayNames = columns.some((column) => getDayNames(column).length > 0);

    return (
      <div className="min-h-0 flex-1 overflow-auto">
        <div style={{ minWidth: NAME_WIDTH + columns.length * MIN_COLUMN_WIDTH[scale] }}>
          <div className="sticky top-0 z-20 flex border-b border-subtle bg-surface-1">
            <div className="sticky left-0 z-10 flex w-56 shrink-0 items-center border-r border-subtle bg-surface-1 px-3 text-body-xs-medium text-tertiary">
              {t("planning.person")}
            </div>
            <div className="relative min-w-0 flex-1" style={{ height: hasDayNames ? 72 : 44 }}>
              {columns.map((column, index) => {
                const { left, width } = getPosition(column, range);
                const isToday = column.from <= today && today <= column.to;
                const dayNames = getDayNames(column);
                return (
                  <div
                    key={column.from}
                    className={cn(
                      "absolute inset-y-0 flex items-center justify-center overflow-hidden border-r border-subtle px-0.5 text-center text-body-xs-medium",
                      isToday ? "text-accent-primary" : "text-tertiary"
                    )}
                    style={{ left: `${left}%`, width: `${width}%` }}
                    title={[getColumnLabel(column), ...dayNames].join("\n")}
                    aria-current={isToday ? "date" : undefined}
                  >
                    <span className="min-w-0">
                      <PlanningColumnLabel
                        column={column}
                        label={getColumnLabel(column)}
                        hasMonth={hasMonthLabel(column.from, index)}
                        dayNames={dayNames}
                        isShort={scale === "week"}
                      />
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
          <ul>
            <TimelineRow
              workspaceSlug={workspaceSlug}
              name={
                <span className="flex min-w-0 flex-1 items-start gap-2 text-body-sm-medium text-primary">
                  <Icon icon={GroupOutline} tint="secondary" />
                  <span className="flex min-w-0 flex-col">
                    <span className="break-words">{t("planning.open_positions")}</span>
                    {renderHours(openPositions, openWorkItems, calendar)}
                  </span>
                </span>
              }
              items={[...openPositions, ...openWorkItems]}
              calendar={calendar}
              columns={columns}
              range={range}
              scale={scale}
              today={today}
              onOpen={openBooking}
            />
            {memberIds.map((memberId) => {
              const planned = bookings.filter((booking) => booking.member_id === memberId);
              const workItems = work.items.filter((item) => item.member_id === memberId);
              const person = people?.find((item) => item.member_id === memberId);
              const taken = person?.taken.filter((item) => !item.is_this_project) ?? [];
              return (
                <TimelineRow
                  key={memberId}
                  workspaceSlug={workspaceSlug}
                  name={
                    <>
                      <span className="flex min-w-0 flex-1 flex-col text-body-sm-regular text-primary">
                        <PersonName memberId={memberId} />
                        <span className="pl-8">{renderHours(planned, workItems, calendar)}</span>
                      </span>
                      {canEdit && (
                        <IconButton
                          variant="ghost"
                          size="sm"
                          aria-label={format.labelled(t("planning.add"), getPersonName(memberId))}
                          icon={<Icon icon={AddOutline} />}
                          onClick={() => openCreate(memberId)}
                        />
                      )}
                    </>
                  }
                  items={[...planned, ...workItems, ...taken]}
                  absences={person?.absent}
                  calendar={calendar}
                  columns={columns}
                  range={range}
                  scale={scale}
                  today={today}
                  onOpen={openBooking}
                />
              );
            })}
          </ul>
          {isEmpty && (
            <div className="sticky left-0 flex max-w-xl flex-col gap-1 px-3 py-6">
              {work.unscheduled_total === 0 && (
                <p className="text-body-sm-medium text-primary">{t("planning.empty.title")}</p>
              )}
              <p className="text-body-sm-regular text-tertiary">{t("planning.empty.work_items")}</p>
              {canEdit && <p className="text-body-sm-regular text-tertiary">{t("planning.empty.bookings")}</p>}
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="flex size-full flex-col overflow-hidden bg-surface-1">
      <PlanningToolbar
        scales={SCALES}
        scale={scale}
        onScaleChange={setScale}
        label={format.range(range)}
        onMove={(direction) => setAnchor(shiftTimeline(scale, anchor, direction))}
        onToday={() => setAnchor(today)}
      >
        {canEdit && calendar && (
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={t("planning.add")}
            onClick={() => openCreate(null)}
          />
        )}
      </PlanningToolbar>
      {work && calendar && bookings && work.unscheduled_total > 0 && (
        <UnscheduledWorkItems
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          items={work.unscheduled}
          total={work.unscheduled_total}
          isInitiallyOpen={isEmpty}
        />
      )}
      {work && work.items.length > 0 && <TimelineLegend />}
      {renderContent()}
      <IssuePeekOverview />
      {openedBooking && (
        <BookingsDialog
          title={openedBooking.title || t("planning.open_position")}
          bookings={[openedBooking]}
          onChange={
            canEdit
              ? (next) => {
                  setOpenedBooking(null);
                  setTarget(next);
                }
              : undefined
          }
          onClose={() => setOpenedBooking(null)}
        />
      )}
      {target && <BookingDialog workspaceSlug={workspaceSlug} target={target} onClose={() => setTarget(null)} />}
    </div>
  );
});
