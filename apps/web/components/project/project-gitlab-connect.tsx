/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import {
  DialogBody,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { useTranslation } from "@plane/i18n";
import type { TGitlabConnection } from "@plane/types";
// components
import { GitlabConnectionForm } from "@/components/gitlab/connection-form";
// hooks
import { useProject } from "@/hooks/store/use-project";

type Props = {
  workspaceSlug: string;
  projectId: string;
  onConnected: (connection: TGitlabConnection) => void;
  onSkip: () => void;
};

/** Asks a workspace admin, right after a project is created, to connect GitLab when that was not done yet. */
export const ProjectGitlabConnect = observer(function ProjectGitlabConnect(props: Props) {
  const { workspaceSlug, projectId, onConnected, onSkip } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { getProjectById } = useProject();

  return (
    <DialogMain>
      <DialogHeader>
        <DialogHeading>
          <DialogTitle>{t("project_settings.gitlab.create_step.connect_title")}</DialogTitle>
          <DialogDescription>
            {t("project_settings.gitlab.create_step.connect_description", {
              project: getProjectById(projectId)?.name ?? "",
            })}
          </DialogDescription>
        </DialogHeading>
      </DialogHeader>
      <DialogBody tabIndex={0}>
        <GitlabConnectionForm
          workspaceSlug={workspaceSlug}
          connection={null}
          onSaved={onConnected}
          onCancel={onSkip}
          cancelLabel={t("project_settings.gitlab.create_step.skip")}
        />
      </DialogBody>
    </DialogMain>
  );
});
