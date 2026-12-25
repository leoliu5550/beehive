/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { getProjectItemsFilter } from "@plane/services";
import type { TProjectsOverview } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
import { generateWorkItemLink } from "@plane/utils";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useAppRouter } from "@/hooks/use-app-router";
import { getPlanningErrorMessage, useProjectItems } from "@/hooks/use-planning";
// local imports
import { usePlanningFormat } from "../use-planning-format";
import { WorkItemLine } from "../work-item-line";
import type { TOpenedProjectItems } from "./values";

type Props = TOpenedProjectItems & {
  workspaceSlug: string;
  dates: Pick<TProjectsOverview, "today" | "week">;
  onClose: () => void;
};

/** The work items behind a number. Who is not in the project sees them, but cannot open them. */
export const ProjectItemsDialog = observer(function ProjectItemsDialog(props: Props) {
  const { workspaceSlug, project, kind, dates, onClose } = props;
  // states
  const [isOpening, setIsOpening] = useState(false);
  // router
  const router = useAppRouter();
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { issuesFilter } = useIssues(EIssuesStoreType.PROJECT);
  // hooks
  const format = usePlanningFormat();
  // data
  const { data, error, mutate } = useProjectItems(workspaceSlug, project.id, kind);

  /** The list of a project always opens with the filter that was last used there, so this becomes that filter. */
  const handleOpenInProject = async () => {
    setIsOpening(true);
    try {
      await issuesFilter.fetchFilters(workspaceSlug, project.id);
      await issuesFilter.updateFilterExpression(workspaceSlug, project.id, getProjectItemsFilter(kind, dates));
      router.push(`/${workspaceSlug}/projects/${project.id}/issues`);
    } catch {
      setIsOpening(false);
      setToast({ type: "error", title: t("planning.projects.open_error"), message: t("something_went_wrong") });
    }
  };

  const renderItems = () => {
    if (!data)
      return error ? (
        <Banner
          placement="inline"
          variant="danger"
          title={t("planning.projects.items_load_error")}
          description={getPlanningErrorMessage(error)}
          actions={
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              label={t("common.retry")}
              onClick={() => void mutate()}
            />
          }
        />
      ) : (
        <Loader className="flex flex-col gap-2">
          {["a", "b", "c"].map((key) => (
            <Loader.Item key={key} height="36px" />
          ))}
        </Loader>
      );
    if (data.items.length === 0)
      return <p className="text-body-sm-regular text-tertiary">{t("planning.projects.no_items")}</p>;
    return (
      <>
        <ul className="-mx-2 flex flex-col divide-y divide-subtle-1">
          {data.items.map((workItem) => (
            <li key={workItem.id}>
              <WorkItemLine
                workItem={workItem}
                projectIdentifier={project.identifier}
                today={dates.today}
                hasState={project.is_member}
                hasAssignees
                href={
                  project.is_member
                    ? generateWorkItemLink({
                        workspaceSlug,
                        projectId: project.id,
                        issueId: workItem.id,
                        projectIdentifier: project.identifier,
                        sequenceId: workItem.sequence_id,
                      })
                    : undefined
                }
              />
            </li>
          ))}
        </ul>
        {data.total > data.items.length && (
          <p className="text-body-xs-regular text-tertiary">
            {t("planning.projects.items_first", {
              shown: format.number(data.items.length),
              total: format.number(data.total),
            })}
          </p>
        )}
      </>
    );
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="lg">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{`${project.name} · ${t(`planning.projects.${kind}`)}`}</DialogTitle>
              <DialogDescription>
                {t("planning.projects.items_total", { count: format.number(data?.total ?? project[kind]) })}
              </DialogDescription>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-3">
              {!project.is_member && (
                <p className="text-body-xs-regular text-secondary">{t("planning.projects.not_in_project")}</p>
              )}
              {renderItems()}
            </div>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button variant="secondary" size="md" stretch="auto" label={t("close")} onClick={onClose} />
          {project.is_member && (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={t("planning.projects.open_in_project")}
              loading={isOpening}
              onClick={() => void handleOpenInProject()}
            />
          )}
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
