/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { InputField } from "@makeplane/propel/components/input-field";
import { SearchOutline } from "@makeplane/propel/icons";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TProjectOverviewSort } from "@plane/services";
import {
  DEFAULT_PROJECT_OVERVIEW_SORT,
  filterProjectOverviews,
  getCsvFileName,
  getNextProjectOverviewSort,
  sortProjectOverviews,
} from "@plane/services";
import type { TProjectOverview } from "@plane/types";
// components
import { JoinProjectModal } from "@/components/project/join-project-modal";
// hooks
import { useProjectsOverview } from "@/hooks/use-planning";
// local imports
import { ExportActions } from "../export-actions";
import { PlanningLoadError } from "../load-error";
import { PrintArea } from "../print-area";
import { usePlanningFormat } from "../use-planning-format";
import { ProjectItemsDialog } from "./items-dialog";
import { ProjectsOverviewSums } from "./sums";
import { getProjectLinkId, ProjectsOverviewTable } from "./table";
import { useProjectsExport } from "./use-projects-export";
import type { TOpenedProjectItems } from "./values";

/** Up to this many projects are found at a glance, without a filter. */
const MAX_WITHOUT_FILTER = 8;

type Props = {
  workspaceSlug: string;
};

/** The state of all projects that the user may see, those in trouble first. */
export function ProjectsOverviewRoot(props: Props) {
  const { workspaceSlug } = props;
  // states
  const [sort, setSort] = useState<TProjectOverviewSort>(DEFAULT_PROJECT_OVERVIEW_SORT);
  const [query, setQuery] = useState("");
  const [projectToJoin, setProjectToJoin] = useState<TProjectOverview | null>(null);
  const [openedItems, setOpenedItems] = useState<TOpenedProjectItems | null>(null);
  const [joinedProjectId, setJoinedProjectId] = useState<string | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getRows = useProjectsExport();
  // data
  const { data, error, mutate } = useProjectsOverview(workspaceSlug);

  // The button that opened the dialog is gone after joining, so the link in its place gets the focus. This has to
  // wait until the dialog, which closes at the same time, has given the focus back.
  useEffect(() => {
    if (joinedProjectId) queueMicrotask(() => document.getElementById(getProjectLinkId(joinedProjectId))?.focus());
  }, [joinedProjectId]);

  if (!data)
    return error ? (
      <PlanningLoadError title={t("planning.projects.load_error")} error={error} onRetry={() => void mutate()} />
    ) : (
      <Loader className="flex flex-col gap-3 p-page-x">
        {["a", "b", "c", "d", "e", "f"].map((key) => (
          <Loader.Item key={key} height="44px" />
        ))}
      </Loader>
    );

  const { projects, week } = data;
  if (projects.length === 0)
    return (
      <EmptyStateCompact
        assetKey="project"
        title={t("planning.projects.empty_title")}
        description={t("planning.projects.empty_description")}
        rootClassName="py-16"
      />
    );

  const hasFilter = projects.length > MAX_WITHOUT_FILTER;
  const shownProjects = sortProjectOverviews(
    hasFilter ? filterProjectOverviews(projects, query) : projects,
    sort,
    format.compareNames
  );

  const handleJoined = (projectId: string) => {
    // the row becomes a link at once, and the numbers are loaded again
    void mutate(
      {
        ...data,
        projects: projects.map((project) => (project.id === projectId ? { ...project, is_member: true } : project)),
      },
      { revalidate: true }
    );
    setJoinedProjectId(projectId);
  };

  const title = t("sidebar.project_overview");
  const period = format.range({ from: week.start, to: week.end });
  const filter = hasFilter ? query.trim() : "";

  return (
    <PrintArea title={title} period={period} filters={filter ? [`“${filter}”`] : []}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-subtle px-page-x py-2.5 print:hidden">
        <h2 className="mr-auto text-body-md-semibold text-primary">{period}</h2>
        {hasFilter && (
          <div className="w-64 max-w-full">
            <InputField
              size="md"
              orientation="vertical"
              type="search"
              aria-label={t("planning.projects.filter")}
              placeholder={t("planning.projects.filter")}
              startIcon={<Icon icon={SearchOutline} />}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <ExportActions
            fileName={getCsvFileName(title, week.start, week.end)}
            getRows={() => getRows(shownProjects)}
            isDisabled={false}
          />
        </div>
      </div>
      <ProjectsOverviewSums projects={projects} />
      <div className="min-h-0 flex-1">
        {shownProjects.length > 0 ? (
          <ProjectsOverviewTable
            workspaceSlug={workspaceSlug}
            projects={shownProjects}
            sort={sort}
            onSort={(column) => setSort(getNextProjectOverviewSort(sort, column))}
            onJoin={setProjectToJoin}
            onOpenItems={setOpenedItems}
          />
        ) : (
          <div role="status">
            <EmptyStateCompact
              assetKey="search-compact"
              title={t("common.search.no_matching_results")}
              rootClassName="py-16"
            />
          </div>
        )}
      </div>
      {openedItems && (
        <ProjectItemsDialog
          {...openedItems}
          workspaceSlug={workspaceSlug}
          dates={data}
          onClose={() => setOpenedItems(null)}
        />
      )}
      {projectToJoin && (
        <JoinProjectModal
          isOpen
          workspaceSlug={workspaceSlug}
          project={projectToJoin}
          handleClose={() => setProjectToJoin(null)}
          onJoined={() => handleJoined(projectToJoin.id)}
        />
      )}
    </PrintArea>
  );
}
