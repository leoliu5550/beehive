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
import type { TLoadStatus, TOverviewScale } from "@plane/services";
import {
  countBookedDays,
  getDefaultRange,
  getLoad,
  getOverviewColumns,
  shiftOverview,
  toPlainDate,
} from "@plane/services";
import type { TPlanningColumn, TResourceBooking } from "@plane/types";
// hooks
import { useUserPermissions, useUserProfile } from "@/hooks/store/user";
import { usePlanningOverview } from "@/hooks/use-planning";
// local imports
import { BookingDialog } from "../booking-dialog";
import { BookingsDialog } from "../bookings-dialog";
import { PlanningLoadError } from "../load-error";
import { usePersonName } from "../person-name";
import { getProjectColor, OTHER_PROJECT_COLOR } from "../project-colors";
import { PlanningToolbar } from "../toolbar";
import type { TBookingTarget } from "../use-booking-form";
import { usePlanningFormat } from "../use-planning-format";
import { ProjectShares } from "./project-shares";
import { OverviewTable } from "./table";

const SCALES: TOverviewScale[] = ["week", "month"];
const STATUSES: TLoadStatus[] = ["over", "full", "partial", "free"];
const ALL = "all" as const;

/** What was clicked: a person or the open positions of a project, in one column or in the whole period. */
type TOpened = { memberId: string; column?: TPlanningColumn } | { projectId: string; column?: TPlanningColumn };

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
  const [opened, setOpened] = useState<TOpened | null>(null);
  const [target, setTarget] = useState<TBookingTarget | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { canOpenTeamOverview, getProjectAbilities } = useUserPermissions();
  const { data: userProfile } = useUserProfile();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const today = toPlainDate(new Date());
  const columns = getOverviewColumns(scale, anchor, userProfile?.start_of_the_week ?? 1);
  const range: TPlanningColumn = { from: columns[0].from, to: columns[columns.length - 1].to };
  const chosenProjectId = projectId === ALL ? null : projectId;
  // data
  const { data, error, mutate } = usePlanningOverview(
    workspaceSlug,
    range,
    chosenProjectId,
    canOpenTeamOverview(workspaceSlug)
  );

  const projects = data?.projects ?? [];
  const projectIndex = new Map(projects.map((project, index) => [project.id, index]));
  const getProject = (id: string) => {
    const index = projectIndex.get(id) ?? 0;
    const project = projects[index];
    return { name: project?.name ?? "", color: project?.is_other ? OTHER_PROJECT_COLOR : getProjectColor(index) };
  };
  const ownProjects = projects.filter((project) => !project.is_other);
  const canEdit = (id: string) => getProjectAbilities(workspaceSlug, id).canManageBookings;
  const editableProjects = ownProjects.filter(({ id }) => canEdit(id));
  const people = (data?.members ?? []).map((member) => ({
    member,
    load: getLoad(member.days, range.from, range.to, data?.daily_limit ?? 0),
  }));
  const shownPeople = status === ALL ? people : people.filter(({ load }) => load.status === status);
  const openPositions = ownProjects
    .map((project) => ({
      project,
      bookings: (data?.open_positions ?? []).filter(
        (booking) => booking.project_id === project.id && countBookedDays(booking, range.from, range.to) > 0
      ),
    }))
    .filter(({ bookings }) => bookings.length > 0);

  const statusOptions: { value: TLoadStatus | typeof ALL; label: string }[] = [
    { value: ALL, label: `${t("planning.overview.all")} (${people.length})` },
    ...STATUSES.map((value) => ({
      value,
      label: `${t(`planning.overview.${value}`)} (${people.filter(({ load }) => load.status === value).length})`,
    })),
  ];

  const openCreate = (memberId: string | null, forProjectId: string | null, column?: TPlanningColumn) => {
    setOpened(null);
    setTarget({
      mode: "create",
      projectId: forProjectId ?? (chosenProjectId && canEdit(chosenProjectId) ? chosenProjectId : null),
      memberId,
      range: column ?? getDefaultRange(range.from <= today && today <= range.to ? today : range.from),
    });
  };

  const handleChange = (next: TBookingTarget) => {
    setOpened(null);
    setTarget(next);
  };

  const renderOpened = () => {
    if (!opened) return null;
    const period = opened.column ?? range;
    const isVisible = (booking: TResourceBooking) => countBookedDays(booking, period.from, period.to) > 0;
    const shared = {
      description: opened.column ? format.shortRange(opened.column) : format.range(range),
      getProject: (id: string) => {
        const { name, color } = getProject(id);
        return { name, dot: color.dot };
      },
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
        onAdd={editableProjects.length > 0 ? () => openCreate(member.member_id, null, opened.column) : undefined}
      >
        {!opened.column && (
          <ProjectShares workspaceSlug={workspaceSlug} member={member} range={range} getProject={getProject} />
        )}
      </BookingsDialog>
    );
  };

  const renderContent = () => {
    if (!data)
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
      <div className="min-h-0 flex-1 overflow-auto">
        <OverviewTable
          scale={scale}
          columns={columns}
          today={today}
          people={shownPeople}
          openPositions={openPositions}
          getProject={getProject}
          onOpenPerson={(memberId, column) => setOpened({ memberId, column })}
          onOpenPositions={(id, column) => setOpened({ projectId: id, column })}
        />
        {shownPeople.length === 0 && (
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
    <div className="flex size-full flex-col overflow-hidden bg-surface-1">
      <PlanningToolbar
        scales={SCALES}
        scale={scale}
        onScaleChange={setScale}
        label={scale === "month" ? format.month(range.from) : format.range(range)}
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
    </div>
  );
});
