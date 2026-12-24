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
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TTimelineScale } from "@plane/services";
import {
  getBookedHours,
  getDefaultRange,
  getPosition,
  hasMonthLabel,
  getTimelineColumns,
  shiftTimeline,
  toPlainDate,
} from "@plane/services";
import type { TPlanningColumn, TResourceBooking } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions, useUserProfile } from "@/hooks/store/user";
import { useProjectBookings, useTakenTime } from "@/hooks/use-planning";
// local imports
import { BookingDialog } from "../booking-dialog";
import { BookingsDialog } from "../bookings-dialog";
import { PlanningColumnLabel } from "../column-label";
import { PlanningLoadError } from "../load-error";
import { PersonName, usePersonName } from "../person-name";
import { PlanningToolbar } from "../toolbar";
import type { TBookingTarget } from "../use-booking-form";
import { usePlanningFormat } from "../use-planning-format";
import { TimelineRow } from "./row";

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
  const { allowPermissions } = useUserPermissions();
  const { data: userProfile } = useUserProfile();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const today = toPlainDate(new Date());
  const canEdit =
    allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId) ||
    allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  const columns = getTimelineColumns(scale, anchor, userProfile?.start_of_the_week ?? 1);
  const range: TPlanningColumn = { from: columns[0].from, to: columns[columns.length - 1].to };
  // data
  const { data: bookings, error, mutate } = useProjectBookings(workspaceSlug, projectId, range);
  const { data: people } = useTakenTime(workspaceSlug, projectId, range, canEdit);

  const openPositions = (bookings ?? []).filter((booking) => !booking.member_id);
  const bookedIds = (bookings ?? []).flatMap((booking) => booking.member_id ?? []);
  // whoever left the project stays visible for as long as something is planned for them
  const memberIds = [...new Set([...(getProjectMemberIds(projectId, false) ?? []), ...bookedIds])];

  const openCreate = (memberId: string | null) =>
    setTarget({
      mode: "create",
      projectId,
      memberId,
      // in the period that is on screen
      range: getDefaultRange(range.from <= today && today <= range.to ? today : range.from),
    });

  const openBooking = (booking: TResourceBooking) => {
    if (canEdit && booking.member_id) setTarget({ mode: "edit", booking });
    // an open position is either changed or filled, and members only look
    else setOpenedBooking(booking);
  };

  const getColumnLabel = (column: TPlanningColumn) =>
    scale === "month" ? format.month(column.from) : format.shortRange(column);

  const renderHours = (list: TResourceBooking[]) => (
    <span className="text-body-xs-regular text-tertiary">
      {format.hours(getBookedHours(list, range.from, range.to))}
    </span>
  );

  const renderContent = () => {
    if (!bookings)
      return error ? (
        <PlanningLoadError error={error} onRetry={() => void mutate()} />
      ) : (
        <Loader className="flex flex-col gap-3 p-page-x">
          {["a", "b", "c", "d", "e"].map((key) => (
            <Loader.Item key={key} height="44px" />
          ))}
        </Loader>
      );

    return (
      <div className="min-h-0 flex-1 overflow-auto">
        <div style={{ minWidth: NAME_WIDTH + columns.length * MIN_COLUMN_WIDTH[scale] }}>
          <div className="sticky top-0 z-20 flex border-b border-subtle bg-surface-1">
            <div className="sticky left-0 z-10 flex w-56 shrink-0 items-center border-r border-subtle bg-surface-1 px-3 text-body-xs-medium text-tertiary">
              {t("planning.person")}
            </div>
            <div className="relative h-11 min-w-0 flex-1">
              {columns.map((column, index) => {
                const { left, width } = getPosition(column, range);
                const isToday = column.from <= today && today <= column.to;
                return (
                  <div
                    key={column.from}
                    className={cn(
                      "absolute inset-y-0 flex items-center justify-center overflow-hidden border-r border-subtle px-0.5 text-center text-body-xs-medium",
                      isToday ? "text-accent-primary" : "text-tertiary"
                    )}
                    style={{ left: `${left}%`, width: `${width}%` }}
                    title={getColumnLabel(column)}
                    aria-current={isToday ? "date" : undefined}
                  >
                    <span className="min-w-0">
                      <PlanningColumnLabel
                        column={column}
                        label={getColumnLabel(column)}
                        hasMonth={hasMonthLabel(column.from, index)}
                      />
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
          <ul>
            <TimelineRow
              name={
                <span className="flex min-w-0 flex-1 items-start gap-2 text-body-sm-medium text-primary">
                  <Icon icon={GroupOutline} tint="secondary" />
                  <span className="flex min-w-0 flex-col">
                    <span className="break-words">{t("planning.open_positions")}</span>
                    {renderHours(openPositions)}
                  </span>
                </span>
              }
              items={openPositions}
              columns={columns}
              range={range}
              scale={scale}
              today={today}
              onOpen={openBooking}
            />
            {memberIds.map((memberId) => {
              const planned = bookings.filter((booking) => booking.member_id === memberId);
              const taken =
                people
                  ?.find((person) => person.member_id === memberId)
                  ?.taken.filter((item) => !item.is_this_project) ?? [];
              return (
                <TimelineRow
                  key={memberId}
                  name={
                    <>
                      <span className="flex min-w-0 flex-1 flex-col text-body-sm-regular text-primary">
                        <PersonName memberId={memberId} />
                        <span className="pl-8">{renderHours(planned)}</span>
                      </span>
                      {canEdit && (
                        <IconButton
                          variant="ghost"
                          size="sm"
                          aria-label={`${t("planning.add")}: ${getPersonName(memberId)}`}
                          icon={<Icon icon={AddOutline} />}
                          onClick={() => openCreate(memberId)}
                        />
                      )}
                    </>
                  }
                  items={[...planned, ...taken]}
                  columns={columns}
                  range={range}
                  scale={scale}
                  today={today}
                  onOpen={openBooking}
                />
              );
            })}
          </ul>
          {bookings.length === 0 && (
            <div className="sticky left-0 flex max-w-xl flex-col gap-1 px-3 py-6">
              <p className="text-body-sm-medium text-primary">{t("planning.nothing_planned")}</p>
              {canEdit && <p className="text-body-sm-regular text-tertiary">{t("planning.empty_description")}</p>}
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
        {canEdit && (
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={t("planning.add")}
            onClick={() => openCreate(null)}
          />
        )}
      </PlanningToolbar>
      {renderContent()}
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
