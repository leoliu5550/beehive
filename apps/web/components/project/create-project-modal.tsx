/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Dialog, DialogBody, DialogContent, DialogMain } from "@makeplane/propel/components/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { getAssetIdFromUrl, checkURLValidity } from "@plane/utils";
// plane ui
// helpers
// plane web components
import { CreateProjectForm } from "@/components/projects/create/root";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useGitlabConnection } from "@/hooks/use-gitlab";
// plane web types
import type { TProject } from "@plane/types";
// services
import { FileService } from "@/services/file.service";
const fileService = new FileService();
import { ProjectFeatureUpdate } from "./project-feature-update";
import { ProjectGitlabConnect } from "./project-gitlab-connect";
import { ProjectGitlabLink } from "./project-gitlab-link";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  setToFavorite?: boolean;
  workspaceSlug: string;
  data?: Partial<TProject>;
  templateId?: string;
};

enum EProjectCreationSteps {
  CREATE_PROJECT = "CREATE_PROJECT",
  GITLAB_LINK = "GITLAB_LINK",
  FEATURE_SELECTION = "FEATURE_SELECTION",
}

export const CreateProjectModal = observer(function CreateProjectModal(props: Props) {
  const { t } = useTranslation();
  const { isOpen, onClose, setToFavorite = false, workspaceSlug, data, templateId } = props;
  // states
  const [currentStep, setCurrentStep] = useState<EProjectCreationSteps>(EProjectCreationSteps.CREATE_PROJECT);
  const [createdProjectId, setCreatedProjectId] = useState<string | null>(null);
  // store hooks
  const { allowPermissions } = useUserPermissions();
  // derived values
  const isWorkspaceAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  // data
  const {
    data: gitlabConnection,
    error: gitlabConnectionError,
    mutate: mutateGitlabConnection,
  } = useGitlabConnection(isOpen && isWorkspaceAdmin ? workspaceSlug : undefined);
  // derived values
  const isGitlabStep = currentStep === EProjectCreationSteps.GITLAB_LINK;
  // only a workspace admin connects GitLab and chooses what a project syncs with; everybody else goes on to the features
  const isGitlabStepSkipped =
    isGitlabStep && (!isWorkspaceAdmin || (gitlabConnection === undefined && Boolean(gitlabConnectionError)));

  useEffect(() => {
    if (isOpen) {
      setCurrentStep(EProjectCreationSteps.CREATE_PROJECT);
      setCreatedProjectId(null);
    }
  }, [isOpen]);

  // Moves on for good: a connection that shows up later must not bring the user back from the features
  useEffect(() => {
    if (isGitlabStepSkipped) setCurrentStep(EProjectCreationSteps.FEATURE_SELECTION);
  }, [isGitlabStepSkipped]);

  const handleNextStep = (projectId: string) => {
    if (!projectId) return;
    setCreatedProjectId(projectId);
    setCurrentStep(EProjectCreationSteps.GITLAB_LINK);
  };

  const handleCoverImageStatusUpdate = async (projectId: string, coverImage: string) => {
    if (!checkURLValidity(coverImage)) {
      await fileService.updateBulkProjectAssetsUploadStatus(workspaceSlug, projectId, projectId, {
        asset_ids: [getAssetIdFromUrl(coverImage)],
      });
    }
  };

  return (
    <Dialog
      open={isOpen}
      disablePointerDismissal
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="lg" aria-label={t("create_project")}>
        {currentStep === EProjectCreationSteps.CREATE_PROJECT && (
          <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
            <CreateProjectForm
              setToFavorite={setToFavorite}
              workspaceSlug={workspaceSlug}
              onClose={onClose}
              updateCoverImageStatus={handleCoverImageStatusUpdate}
              handleNextStep={handleNextStep}
              data={data}
              templateId={templateId}
            />
          </div>
        )}
        {isGitlabStep && gitlabConnection === undefined && !isGitlabStepSkipped && (
          <DialogMain>
            <DialogBody>
              <Loader>
                <Loader.Item height="240px" />
              </Loader>
            </DialogBody>
          </DialogMain>
        )}
        {isGitlabStep && gitlabConnection === null && !isGitlabStepSkipped && createdProjectId && (
          <ProjectGitlabConnect
            workspaceSlug={workspaceSlug}
            projectId={createdProjectId}
            onConnected={(connection) => void mutateGitlabConnection(connection, { revalidate: false })}
            onSkip={() => setCurrentStep(EProjectCreationSteps.FEATURE_SELECTION)}
          />
        )}
        {isGitlabStep && gitlabConnection && createdProjectId && (
          <ProjectGitlabLink
            workspaceSlug={workspaceSlug}
            projectId={createdProjectId}
            onNext={() => setCurrentStep(EProjectCreationSteps.FEATURE_SELECTION)}
          />
        )}
        {(currentStep === EProjectCreationSteps.FEATURE_SELECTION || isGitlabStepSkipped) && (
          <ProjectFeatureUpdate
            projectId={createdProjectId}
            workspaceSlug={workspaceSlug}
            onClose={onClose}
            note={isWorkspaceAdmin ? undefined : t("project_settings.gitlab.create_step.ask_admin")}
          />
        )}
      </DialogContent>
    </Dialog>
  );
});
