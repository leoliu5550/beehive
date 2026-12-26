/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { SelectField } from "@makeplane/propel/components/select-field";
import { ComboboxField } from "@makeplane/propel/components/combobox-field";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TCsvCell, TLoadStatus, TOverviewScale } from "@plane/services";
import {
  countBookedDays,
  getCsvFileName,
  getDefaultRange,
  getLoad,
  getOverviewColumns,
  getSpecialDays,
  isHoursLeftScale,
  shiftOverview,
  sortByFreeHours,
  toPlainDate,
  withExactHours,
} from "@plane/services";
import type {
  TAbsence,
  TBookingSchedule,
  TOvertime,
  TPlannedWorkItem,
  TPlanningColumn,
  TResourceBooking,
} from "@plane/types";
import { cn, generateWorkItemLink } from "@plane/utils";
// components
import { AbsenceDialog } from "@/components/absence/absence-dialog";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { usePlanningOverview } from "@/hooks/use-planning";
// local imports
import { BookingDialog } from "../booking-dialog";
import { BookingsDialog } from "../bookings-dialog";
import { ExportActions } from "../export-actions";
import { PlanningLoadError } from "../load-error";
import { usePersonName } from "../person-name";
import { PrintArea } from "../print-area";
import { getProjectColor, OTHER_PROJECT_COLOR } from "../project-colors";
import { PlanningToolbar } from "../toolbar";
import type { TBookingTarget } from "../use-booking-form";
import { usePlanningFormat } from "../use-planning-format";
import { PersonAbsences } from "./person-absences";
import { ProjectShares } from "./project-shares";
import { OverviewTable } from "./table";
import type { TCell, TOpenProject } from "./use-cell-texts";
import { getOpenCell, getPersonItems, useCellTexts } from "./use-cell-texts";

const SCALES: TOverviewScale[] = ["week", "month", "four_weeks", "eight_weeks"];
const STATUSES: TLoadStatus[] = ["over", "full", "partial", "free", "none"];
const ORDERS = ["name", "most_free"] as const;
const ALL = "all" as const;

/** What was clicked: a person or the open positions of a project, in one column or in the whole period. */
type TOpened = { memberId: string; column?: TPlanningColumn } | { projectId: string; column?: TPlanningColumn };

type TOpenedAbsence = { memberId: string; absence?: TAbsence; range?: TPlanningColumn };

type Props = {
  workspaceSlug: string;
};

/** Who works on which project, who is full and who is free, over all projects or those of the user. */
export const PlanningOverviewRoot = observer(function PlanningOverviewRoot(props: Props) {
  const { workspaceSlug } = props;
  // states
  const [scale, setScale] = useState<TOverviewScale>("week");
  const [anchor, setAnchor] = useState(() => toPlainDate(new Date()));
  const [projectId, setProjectId] = useState<string>(ALL);
  const [status, setStatus] = useState<TLoadStatus | typeof ALL>(ALL);
  const [order, setOrder] = useState<(typeof ORDERS)[number]>("name");
  const [openedAbsence, setOpenedAbsence] = useState<TOpenedAbsence | null>(null);
  const [opened, setOpened] = useState<TOpened | null>(null);
  const [target, setTarget] = useState<TBookingTarget | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { canOpenTeamOverview, getProjectAbilities } = useUserPermissions();
  const { joinedProjectIds } = useProject();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  const texts = useCellTexts();
  // derived values
  const today = toPlainDate(new Date());
  const columns = getOverviewColumns(scale, anchor);
  const range: TPlanningColumn = { from: columns[0].from, to: columns[columns.length - 1].to };
  const chosenProjectId = projectId === ALL ? null : projectId;
  // data
  const { data, error, isLoading, mutate } = usePlanningOverview(
    workspaceSlug,
    range,
    chosenProjectId,
    canOpenTeamOverview(workspaceSlug)
  );

  const projects = data?.projects ?? [];
  const projectIndex = new Map(projects.map((project, index) => [project.id, index]));
  const getIdentifier = (id: string) => projects[projectIndex.get(id) ?? -1]?.identifier ?? "";
  const getProject = (id: string) => {
    const index = projectIndex.get(id) ?? 0;
    const project = projects[index];
    return { name: project?.name ?? "", color: project?.is_other ? OTHER_PROJECT_COLOR : getProjectColor(index) };
  };
  const ownProjects = projects.filter((project) => !project.is_other);
  const canEdit = (id: string) => getProjectAbilities(workspaceSlug, id).canManageBookings;
  const editableProjects = ownProjects.filter(({ id }) => canEdit(id));
  const calendar = data?.calendar;
  const people = calendar
    ? data.members.map((member) => ({ member, load: getLoad(member, calendar, range.from, range.to) }))
    : [];
  const filteredPeople = status === ALL ? people : people.filter(({ load }) => load.status === status);
  const shownPeople = order === "most_free" ? sortByFreeHours(filteredPeople) : filteredPeople;
  const isInRange = (item: TBookingSchedule & TOvertime) => countBookedDays(item, range.from, range.to, calendar) > 0;
  const openWorkItems = calendar ? withExactHours(data.open_work_items, range, calendar) : [];
  const openPositions: TOpenProject[] = ownProjects
    .map((project) => ({
      project,
      bookings: (data?.open_positions ?? []).filter((item) => item.project_id === project.id && isInRange(item)),
      workItems: openWorkItems.filter((item) => item.project_id === project.id && isInRange(item)),
    }))
    .filter(({ bookings, workItems }) => bookings.length > 0 || workItems.length > 0);

  const statusOptions: { value: TLoadStatus | typeof ALL; label: string }[] = [
    { value: ALL, label: `${t("planning.overview.all")} (${people.length})` },
    ...STATUSES.map((value) => ({
      value,
      label: `${t(`planning.overview.${value}`)} (${people.filter(({ load }) => load.status === value).length})`,
    })),
  ];

  /** Names of the holidays and the special working days. */
  const getDayNames = (column: TPlanningColumn) =>
    calendar ? [...new Set(getSpecialDays(calendar, column).flatMap(({ name }) => name || []))] : [];

  const title = t("sidebar.team_overview");
  const period = scale === "month" ? format.month(anchor) : format.range(range);
  const filters = [
    ...(status === ALL ? [] : [t(`planning.overview.${status}`)]),
    ...(chosenProjectId ? [getProject(chosenProjectId).name] : []),
  ];

  /** The table as it is on screen, with the names that are shown there. */
  const getRows = (): TCsvCell[][] => {
    if (!calendar) return [];
    const getLines = (cell: TCell) => (isHoursLeftScale(scale) ? texts.getLeftLines(cell) : texts.getDetails(cell));
    const heading = [
      t("planning.person"),
      ...columns.map((column) => [format.shortRange(column), ...getDayNames(column)].join(" ")),
      t("planning.overview.load"),
      t("planning.export.planned"),
      t("planning.overtime"),
      t("planning.export.available"),
      t("planning.export.left"),
    ];
    const openRows = openPositions.map((openProject) => {
      const sum = getOpenCell(openProject, range, calendar, getProject).planned;
      const cells = columns.map((column) =>
        getLines(getOpenCell(openProject, column, calendar, getProject)).join("; ")
      );
      return [
        format.labelled(t("planning.open_positions"), openProject.project.name),
        ...cells,
        null,
        sum.hours,
        sum.overtime,
        null,
        null,
      ];
    });
    const personRows = shownPeople.map(({ member, load }) => {
      const cells = columns.map((column) =>
        getLines({
          items: getPersonItems(member, column, getProject),
          load: getLoad(member, calendar, column.from, column.to),
        }).join("; ")
      );
      const away = load.status === "none" ? texts.getLeft(load) : t(`planning.overview.${load.status}`);
      return [
        getPersonName(member.member_id),
        ...cells,
        away,
        member.total_hours,
        member.overtime_hours,
        member.capacity_hours,
        load.freeHours,
      ];
    });
    return [heading, ...openRows, ...personRows];
  };

  const openCreate = (memberId: string | null, forProjectId: string | null, column?: TPlanningColumn) => {
    if (!calendar) return;
    setOpened(null);
    setTarget({
      mode: "create",
      projectId: forProjectId ?? (chosenProjectId && canEdit(chosenProjectId) ? chosenProjectId : null),
      memberId,
      range: column ?? getDefaultRange(range.from <= today && today <= range.to ? today : range.from, calendar),
      calendar,
    });
  };

  const handleChange = (next: TBookingTarget) => {
    setOpened(null);
    setTarget(next);
  };

  const renderOpened = () => {
    if (!opened) return null;
    const shownRange = opened.column ?? range;
    const isVisible = (item: TBookingSchedule & TOvertime) =>
      countBookedDays(item, shownRange.from, shownRange.to, calendar) > 0;
    const shared = {
      description: opened.column
        ? [format.shortRange(opened.column), ...getDayNames(opened.column)].join(" · ")
        : format.range(range),
      getProject: (id: string) => {
        const { name, color } = getProject(id);
        return { name, dot: color.dot, identifier: getIdentifier(id) };
      },
      getWorkItemHref: (item: TPlannedWorkItem) =>
        // whoever sees the hours of all projects still cannot open those they are not in
        joinedProjectIds.includes(item.project_id)
          ? generateWorkItemLink({
              workspaceSlug,
              projectId: item.project_id,
              issueId: item.id,
              projectIdentifier: getIdentifier(item.project_id),
              sequenceId: item.sequence_id,
            })
          : undefined,
      onChange: handleChange,
      canChange: (booking: TResourceBooking) => !booking.is_other && canEdit(booking.project_id),
      onClose: () => setOpened(null),
    };

    if ("projectId" in opened)
      return (
        <BookingsDialog
          {...shared}
          title={`${t("planning.open_positions")} · ${getProject(opened.projectId).name}`}
          bookings={(data?.open_positions ?? []).filter(
            (booking) => booking.project_id === opened.projectId && isVisible(booking)
          )}
          workItems={(data?.open_work_items ?? []).filter(
            (item) => item.project_id === opened.projectId && isVisible(item)
          )}
          onAdd={canEdit(opened.projectId) ? () => openCreate(null, opened.projectId, opened.column) : undefined}
        />
      );

    const member = data?.members.find((item) => item.member_id === opened.memberId);
    if (!member) return null;
    return (
      <BookingsDialog
        {...shared}
        title={getPersonName(member.member_id)}
        bookings={member.bookings.filter(isVisible)}
        workItems={member.work_items.filter(isVisible)}
        onAdd={editableProjects.length > 0 ? () => openCreate(member.member_id, null, opened.column) : undefined}
      >
        {!opened.column && (
          <ProjectShares workspaceSlug={workspaceSlug} member={member} range={range} getProject={getProject} />
        )}
        <PersonAbsences
          workspaceSlug={workspaceSlug}
          memberId={member.member_id}
          range={shownRange}
          editableProjectIds={editableProjects.map(({ id }) => id)}
          onOpen={(absence) => {
            setOpened(null);
            setOpenedAbsence({ memberId: member.member_id, absence, range: opened.column });
          }}
        />
      </BookingsDialog>
    );
  };

  const renderContent = () => {
    if (!data || !calendar)
      return error ? (
        <PlanningLoadError error={error} onRetry={() => void mutate()} />
      ) : (
        <Loader className="flex flex-col gap-3 p-page-x">
          {["a", "b", "c", "d", "e", "f"].map((key) => (
            <Loader.Item key={key} height="44px" />
          ))}
        </Loader>
      );

    return (
      // while other dates load, the numbers are still those of the last ones
      <div
        className={cn("min-h-0 flex-1 overflow-auto transition-opacity", { "opacity-60": isLoading })}
        aria-busy={isLoading}
      >
        <OverviewTable
          scale={scale}
          columns={columns}
          calendar={calendar}
          getDayNames={getDayNames}
          today={today}
          people={shownPeople}
          openPositions={openPositions}
          getProject={getProject}
          onOpenPerson={(memberId, column) => setOpened({ memberId, column })}
          onOpenPositions={(id, column) => setOpened({ projectId: id, column })}
        />
        {shownPeople.length === 0 && (status !== ALL || openPositions.length === 0) && (
          <EmptyStateCompact
            assetKey="members"
            title={status === ALL ? t("planning.nothing_planned") : t("planning.overview.no_match")}
            rootClassName="py-16"
          />
        )}
      </div>
    );
  };

  return (
    <PrintArea title={title} period={period} filters={filters}>
      <PlanningToolbar
        scales={SCALES}
        scale={scale}
        onScaleChange={setScale}
        label={period}
        onMove={(direction) => setAnchor(shiftOverview(scale, anchor, direction))}
        onToday={() => setAnchor(today)}
      >
        <SelectField<TLoadStatus | typeof ALL>
          aria-label={t("planning.overview.filter")}
          size="md"
          width="fit"
          options={statusOptions}
          value={status}
          onValueChange={(value) => setStatus(value ?? ALL)}
        />
        <SelectField<(typeof ORDERS)[number]>
          aria-label={t("common.sort.label")}
          size="md"
          width="fit"
          options={ORDERS.map((value) => ({ value, label: t(`planning.overview.order_${value}`) }))}
          value={order}
          onValueChange={(value) => setOrder(value ?? "name")}
        />
        <div className="max-w-56 min-w-0">
          <ComboboxField<string, { id: string; name: string }>
            aria-label={t("planning.form.project")}
            size="md"
            width="fit"
            items={[{ id: ALL, name: t("planning.overview.all_projects") }, ...ownProjects]}
            getItemValue={(project) => project.id}
            getItemLabel={(project) => project.name}
            value={projectId}
            onValueChange={(value) => setProjectId(value ?? ALL)}
            searchLabel={t("planning.form.project_placeholder")}
            empty={t("common.search.no_matching_results")}
          />
        </div>
        <ExportActions
          fileName={getCsvFileName(title, range.from, range.to)}
          getRows={getRows}
          isDisabled={!data || isLoading}
        />
        {editableProjects.length > 0 && (
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={t("planning.add")}
            onClick={() => openCreate(null, null)}
          />
        )}
      </PlanningToolbar>
      {data?.scope === "joined" && (
        <p className="border-b border-subtle px-page-x py-2 text-body-xs-regular text-secondary">
          {t("planning.overview.scope_joined")}
        </p>
      )}
      {renderContent()}
      {renderOpened()}
      {target && (
        <BookingDialog
          workspaceSlug={workspaceSlug}
          target={target}
          projects={editableProjects}
          onClose={() => setTarget(null)}
        />
      )}
      {openedAbsence && (
        <AbsenceDialog {...openedAbsence} workspaceSlug={workspaceSlug} onClose={() => setOpenedAbsence(null)} />
      )}
    </PrintArea>
  );
});
