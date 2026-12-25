/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { useTranslation } from "@plane/i18n";
import { getMostOverdueProjects, sumProjectOverviews } from "@plane/services";
import type { TProjectOverview } from "@plane/types";
// components
import type { TOpenedProjectItems } from "@/components/planning/projects/values";
import { OverdueCount } from "@/components/planning/projects/values";
import { usePlanningFormat } from "@/components/planning/use-planning-format";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import type { useProjectsOverview } from "@/hooks/use-planning";
// local imports
import { HomeProjectList } from "./project-list";
import { HomeSection, HomeSectionError, HomeSectionLoader } from "./section";
import { TEXT_LINK_CLASS_NAME } from "./text-link";

const MAX_PROJECTS = 5;

type Props = {
  workspaceSlug: string;
  overview: ReturnType<typeof useProjectsOverview>;
  onOpenItems: (opened: TOpenedProjectItems) => void;
};

/** The state of all projects in a few numbers, for those who may see all of them. */
export const HomeCompany = observer(function HomeCompany(props: Props) {
  const { workspaceSlug, overview, onOpenItems } = props;
  const { data, error, mutate } = overview;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { canOpenTeamOverview } = useUserPermissions();

  const renderContent = () => {
    if (data) return <CompanyNumbers {...{ workspaceSlug, onOpenItems }} projects={data.projects} />;
    if (!error) return <HomeSectionLoader />;
    return <HomeSectionError title={t("planning.projects.load_error")} error={error} onRetry={() => void mutate()} />;
  };

  return (
    <HomeSection
      title={t("home.company.title")}
      actions={
        <>
          <Link href={`/${workspaceSlug}/projects-overview`} className={TEXT_LINK_CLASS_NAME}>
            {t("sidebar.project_overview")}
          </Link>
          {canOpenTeamOverview(workspaceSlug) && (
            <Link href={`/${workspaceSlug}/planning`} className={TEXT_LINK_CLASS_NAME}>
              {t("sidebar.team_overview")}
            </Link>
          )}
        </>
      }
    >
      {renderContent()}
    </HomeSection>
  );
});

type NumbersProps = Pick<Props, "workspaceSlug" | "onOpenItems"> & { projects: TProjectOverview[] };

function CompanyNumbers(props: NumbersProps) {
  const { workspaceSlug, projects, onOpenItems } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const sums = sumProjectOverviews(projects);
  const mostOverdue = getMostOverdueProjects(projects, MAX_PROJECTS, format.compareNames);
  const numbers: { key: string; label: string; value: ReactNode }[] = [
    { key: "projects", label: t("common.projects"), value: format.number(projects.length) },
    { key: "overdue", label: t("planning.projects.overdue"), value: <OverdueCount count={sums.overdue} /> },
    { key: "due", label: t("planning.projects.due_this_week"), value: format.number(sums.due_this_week) },
  ];

  return (
    <div className="flex flex-col gap-4 rounded-lg border border-subtle p-3">
      <dl className="flex flex-wrap gap-x-10 gap-y-3 px-2">
        {numbers.map(({ key, label, value }) => (
          <div key={key} className="flex flex-col gap-0.5">
            <dt className="text-body-xs-medium text-tertiary">{label}</dt>
            <dd className="text-body-md-semibold text-primary tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      {mostOverdue.length > 0 ? (
        <div className="flex flex-col gap-1">
          <h4 className="px-2 text-body-xs-medium text-secondary">{t("home.company.most_overdue")}</h4>
          <HomeProjectList
            workspaceSlug={workspaceSlug}
            projects={mostOverdue}
            kinds={["overdue"]}
            onOpenItems={onOpenItems}
          />
        </div>
      ) : (
        projects.length > 0 && (
          <p className="px-2 text-body-sm-regular text-secondary">{t("home.company.none_overdue")}</p>
        )
      )}
    </div>
  );
}
