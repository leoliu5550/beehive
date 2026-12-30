/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { BlockingOutline } from "@makeplane/propel/icons";
import { ControlLink } from "@plane/blocks/layout";
import { useTranslation } from "@plane/i18n";
import { generateWorkItemLink } from "@plane/utils";
// helpers
import { formatDependencyItemLabel, getIncompleteBlockers } from "@/helpers/issue-dependency.helper";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useAppRouter } from "@/hooks/use-app-router";

type Props = {
  workspaceSlug: string;
  issueId: string;
};

export const IssueDependencyBanner = observer(function IssueDependencyBanner(props: Props) {
  const { workspaceSlug, issueId } = props;
  const { t } = useTranslation();
  const router = useAppRouter();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getStateById } = useProjectState();
  const { getProjectIdentifierById } = useProject();

  const issue = getIssueById(issueId);
  const incompleteBlockers = getIncompleteBlockers(issue, getIssueById, getStateById, getProjectIdentifierById);

  if (incompleteBlockers.length === 0) return null;

  return (
    <div
      data-testid="issue-dependency-banner"
      role="status"
      className="flex flex-col gap-2 rounded-md border border-danger-subtle bg-danger-subtle/50 px-3 py-2.5 text-body-xs-regular text-danger-primary"
    >
      <div className="flex items-start gap-2">
        <BlockingOutline className="mt-0.5 size-4 shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="text-body-xs-medium">
            {t("issue.dependency.banner_title", { count: incompleteBlockers.length })}
          </p>
          <p className="text-caption-md-regular text-secondary">{t("issue.dependency.banner_description")}</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-1.5 pl-6">
        {incompleteBlockers.map((blocker) => {
          const href = generateWorkItemLink({
            workspaceSlug,
            projectId: blocker.project_id,
            issueId: blocker.id,
            projectIdentifier: blocker.project_identifier,
            sequenceId: blocker.sequence_id,
          });
          const label = formatDependencyItemLabel(blocker);
          return (
            <ControlLink
              key={blocker.id}
              href={href}
              onClick={() => router.push(href)}
              className="inline-flex max-w-full items-center gap-1.5 rounded-sm border border-danger-subtle bg-surface-1 px-2 py-0.5 text-caption-md-medium text-primary transition-colors hover:bg-layer-1"
            >
              <span className="truncate">{label}</span>
              {blocker.state_name && (
                <span className="shrink-0 rounded-xs bg-layer-2 px-1 py-0.5 text-caption-sm-regular text-secondary">
                  {blocker.state_name}
                </span>
              )}
            </ControlLink>
          );
        })}
      </div>
    </div>
  );
});
