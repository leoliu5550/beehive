/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { LinearProgress } from "@makeplane/propel/components/linear-progress";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@makeplane/propel/components/table";
import { Logo } from "@plane/blocks/emoji-icon-picker";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TProjectOverviewColumn, TProjectOverviewSort } from "@plane/services";
import { getProgressPercent, PROJECT_OVERVIEW_COLUMNS } from "@plane/services";
import type { TProjectItemsKind, TProjectOverview } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { PersonLabel } from "../person-name";
import { usePlanningFormat } from "../use-planning-format";
import type { TOpenedProjectItems } from "./values";
import { ItemsCount, PlannedHours } from "./values";

const MAX_LEADS = 2;

/** In the order of the columns. */
const ITEMS_KINDS: TProjectItemsKind[] = ["in_progress", "overdue", "due_this_week", "unassigned"];

/** Identifies the link of a row, which gets the focus once its project is joined. */
export const getProjectLinkId = (projectId: string) => `project-overview-${projectId}`;

// the ring lies inside, since cells cut off what does not fit
const LINK_CLASS_NAME =
  "rounded-sm outline-none hover:underline focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-inset";

// Propel makes the sort button as wide as its column. A button with a width in percent does not count for the width of
// a table column, so headings above short values were cut off, and their text was centred in wide columns. With the
// width of its own text, the button starts where the cells start and keeps the column wide enough.
const HEADING = <th className="whitespace-nowrap [&>button]:w-auto" />;

type Props = {
  workspaceSlug: string;
  projects: TProjectOverview[];
  sort: TProjectOverviewSort;
  onSort: (column: TProjectOverviewColumn) => void;
  onJoin: (project: TProjectOverview) => void;
  onOpenItems: (opened: TOpenedProjectItems) => void;
};

/** One row per project. */
export const ProjectsOverviewTable = observer(function ProjectsOverviewTable(props: Props) {
  const { workspaceSlug, projects, sort, onSort, onJoin, onOpenItems } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const labels: Record<TProjectOverviewColumn, string> = {
    name: t("common.project"),
    leads: t("project_role_details.admin.title"),
    progress: t("common.progress"),
    in_progress: t("planning.projects.in_progress"),
    overdue: t("planning.projects.overdue"),
    due_this_week: t("planning.projects.due_this_week"),
    unassigned: t("planning.projects.unassigned"),
    week_hours: t("planning.projects.hours_this_week"),
  };

  const renderName = (project: TProjectOverview) => {
    const name = (
      <span className="flex min-w-0 items-center gap-2">
        <span className="grid size-5 shrink-0 place-items-center" aria-hidden>
          <Logo logo={project.logo_props} size={16} />
        </span>
        <span className="truncate">{project.name}</span>
      </span>
    );
    return (
      <span
        className="flex max-w-40 min-w-32 flex-col items-start gap-1 text-body-sm-medium text-primary sm:max-w-80 sm:min-w-48 sm:flex-row sm:items-center sm:justify-between sm:gap-3"
        title={project.name}
      >
        {project.is_member ? (
          <Link
            id={getProjectLinkId(project.id)}
            href={`/${workspaceSlug}/projects/${project.id}/issues`}
            className={`max-w-full ${LINK_CLASS_NAME}`}
          >
            {name}
          </Link>
        ) : (
          <>
            <span className="max-w-full min-w-0">{name}</span>
            {project.can_join && (
              <span className="print:hidden">
                <Button
                  variant="ghost"
                  size="sm"
                  stretch="auto"
                  label={t("common.join")}
                  aria-label={t("planning.projects.join", { name: project.name })}
                  onClick={() => onJoin(project)}
                />
              </span>
            )}
          </>
        )}
      </span>
    );
  };

  const renderLeads = ({ leads }: TProjectOverview) => {
    if (leads.length === 0) return <span className="text-tertiary">{t("workspace_projects.card.no_lead")}</span>;
    const others = leads.slice(MAX_LEADS).map((lead) => lead.display_name);
    return (
      <ul className="flex max-w-48 flex-col gap-1">
        {leads.map((lead, index) => (
          // paper has room for all of them
          <li key={lead.id} className={cn({ "hidden print:list-item": index >= MAX_LEADS })}>
            <PersonLabel name={lead.display_name} avatarUrl={lead.avatar_url} />
          </li>
        ))}
        {others.length > 0 && (
          <li className="text-caption-md-regular text-tertiary print:hidden" title={format.list(others)}>
            <span aria-hidden>{t("planning.overview.more", { count: others.length })}</span>
            <span className="sr-only">{format.list(others)}</span>
          </li>
        )}
      </ul>
    );
  };

  const renderProgress = (project: TProjectOverview) => {
    const percent = getProgressPercent(project);
    if (percent === null) return <span className="text-tertiary">{t("planning.projects.no_work_items")}</span>;
    const completed = format.number(project.completed);
    const total = format.number(project.total);
    return (
      <span className="flex items-center gap-2.5">
        <span className="w-24 shrink-0">
          <LinearProgress
            value={percent}
            size="sm"
            variant={percent === 100 ? "success" : "brand"}
            showValue={false}
            aria-label={t("planning.projects.completed_of", { completed, total })}
          />
        </span>
        <span className="tabular-nums" aria-hidden>{`${completed} / ${total}`}</span>
      </span>
    );
  };

  const renderHours = (project: TProjectOverview) => {
    const hours = <PlannedHours hours={project.week_hours} openHours={project.week_open_hours} />;
    // guests of a project cannot open its planning
    const canOpenPlanning =
      project.is_member &&
      allowPermissions(
        [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
        EUserPermissionsLevel.PROJECT,
        workspaceSlug,
        project.id
      );
    if (!canOpenPlanning) return hours;
    return (
      <Link href={`/${workspaceSlug}/projects/${project.id}/planning`} className={LINK_CLASS_NAME}>
        <span className="sr-only">{`${t("sidebar.planning")}, ${project.name}: `}</span>
        {hours}
      </Link>
    );
  };

  return (
    <Table variant="plain" aria-label={t("sidebar.project_overview")}>
      <TableHeader>
        <tr>
          {PROJECT_OVERVIEW_COLUMNS.map((column) => (
            <TableHead
              key={column}
              label={labels[column]}
              pinned={column === "name" ? "start" : "none"}
              sortable
              sort={sort.column === column ? sort.direction : "none"}
              onSort={() => onSort(column)}
              render={HEADING}
            />
          ))}
        </tr>
      </TableHeader>
      <TableBody>
        {projects.map((project) => (
          <TableRow key={project.id}>
            <TableCell pinned="start" render={<th scope="row" />}>
              {renderName(project)}
            </TableCell>
            <TableCell>{renderLeads(project)}</TableCell>
            <TableCell>{renderProgress(project)}</TableCell>
            {ITEMS_KINDS.map((kind) => (
              <TableCell key={kind}>
                <ItemsCount project={project} kind={kind} onOpen={onOpenItems} />
              </TableCell>
            ))}
            <TableCell>{renderHours(project)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
});
