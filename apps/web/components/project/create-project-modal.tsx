/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import { Dialog, DialogContent } from "@makeplane/propel/components/dialog";
import { getAssetIdFromUrl, checkURLValidity } from "@plane/utils";
// plane ui
// helpers
// plane web components
import { CreateProjectForm } from "@/components/projects/create/root";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
// plane web types
import type { TProject } from "@plane/types";
// services
import { FileService } from "@/services/file.service";
const fileService = new FileService();
import { ProjectDirectoryStep } from "./directory-groups";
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
  GITLAB_CONNECT = "GITLAB_CONNECT",
  GITLAB_LINK = "GITLAB_LINK",
  FEATURE_SELECTION = "FEATURE_SELECTION",
  DIRECTORY_GROUPS = "DIRECTORY_GROUPS",
}

export const CreateProjectModal = observer(function CreateProjectModal(props: Props) {
  const { t } = useTranslation();
  const { isOpen, onClose, setToFavorite = false, workspaceSlug, data, templateId } = props;
  // states
  const [currentStep, setCurrentStep] = useState<EProjectCreationSteps>(EProjectCreationSteps.CREATE_PROJECT);
  const [createdProjectId, setCreatedProjectId] = useState<string | null>(null);
  // store hooks
  const { canManageDirectoryGroups, getProjectAbilities } = useUserPermissions();
  // derived values
  // nobody is system engineer of a new project yet, so this is for platform admins
  const { canManageGitlab } = getProjectAbilities(workspaceSlug, createdProjectId);

  useEffect(() => {
    if (isOpen) {
      setCurrentStep(EProjectCreationSteps.CREATE_PROJECT);
      setCreatedProjectId(null);
    }
  }, [isOpen]);

  const handleNextStep = (projectId: string) => {
    if (!projectId) return;
    setCreatedProjectId(projectId);
    setCurrentStep(canManageGitlab ? EProjectCreationSteps.GITLAB_CONNECT : EProjectCreationSteps.FEATURE_SELECTION);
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
        {currentStep === EProjectCreationSteps.GITLAB_CONNECT && createdProjectId && (
          <ProjectGitlabConnect
            workspaceSlug={workspaceSlug}
            projectId={createdProjectId}
            onConnected={() => setCurrentStep(EProjectCreationSteps.GITLAB_LINK)}
            onSkip={() => setCurrentStep(EProjectCreationSteps.FEATURE_SELECTION)}
          />
        )}
        {currentStep === EProjectCreationSteps.GITLAB_LINK && createdProjectId && (
          <ProjectGitlabLink
            workspaceSlug={workspaceSlug}
            projectId={createdProjectId}
            onNext={() => setCurrentStep(EProjectCreationSteps.FEATURE_SELECTION)}
          />
        )}
        {currentStep === EProjectCreationSteps.FEATURE_SELECTION && (
          <ProjectFeatureUpdate
            projectId={createdProjectId}
            workspaceSlug={workspaceSlug}
            onClose={onClose}
            onNext={
              canManageDirectoryGroups(workspaceSlug)
                ? () => setCurrentStep(EProjectCreationSteps.DIRECTORY_GROUPS)
                : undefined
            }
            note={canManageGitlab ? undefined : t("project_settings.gitlab.create_step.name_engineer")}
          />
        )}
        {currentStep === EProjectCreationSteps.DIRECTORY_GROUPS && createdProjectId && (
          <ProjectDirectoryStep workspaceSlug={workspaceSlug} projectId={createdProjectId} onNext={onClose} />
        )}
      </DialogContent>
    </Dialog>
  );
});
