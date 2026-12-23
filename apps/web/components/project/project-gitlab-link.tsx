/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import {
  DialogActions,
  DialogBody,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { useTranslation } from "@plane/i18n";
// components
import { GitlabSyncFields } from "@/components/gitlab/sync-fields";
import { useGitlabSyncForm } from "@/components/gitlab/use-sync-form";
// hooks
import { useProject } from "@/hooks/store/use-project";

type Props = {
  workspaceSlug: string;
  projectId: string;
  /** Called once the project is linked, or the question is skipped. */
  onNext: () => void;
};

/** Asks, right after a project is created, whether to link it to GitLab. */
export const ProjectGitlabLink = observer(function ProjectGitlabLink(props: Props) {
  const { workspaceSlug, projectId, onNext } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { getProjectById } = useProject();
  // form
  const form = useGitlabSyncForm({ workspaceSlug, projectId, sync: null, onSaved: onNext });

  return (
    <>
      <DialogMain>
        <DialogHeader>
          <DialogHeading>
            <DialogTitle>{t("project_settings.gitlab.create_step.title")}</DialogTitle>
            <DialogDescription>
              {t("project_settings.gitlab.create_step.description", { project: getProjectById(projectId)?.name ?? "" })}
            </DialogDescription>
          </DialogHeading>
        </DialogHeader>
        <DialogBody tabIndex={0}>
          <GitlabSyncFields form={form} />
        </DialogBody>
      </DialogMain>
      <DialogActions>
        <Button
          variant="secondary"
          size="md"
          stretch="auto"
          label={t("project_settings.gitlab.create_step.skip")}
          onClick={onNext}
          disabled={form.isSubmitting}
        />
        <Button
          variant="primary"
          size="md"
          stretch="auto"
          label={t("project_settings.gitlab.create_step.link")}
          onClick={() => void form.submit()}
          loading={form.isSubmitting}
          disabled={!form.canSubmit}
        />
      </DialogActions>
    </>
  );
});
