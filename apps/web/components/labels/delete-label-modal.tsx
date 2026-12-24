/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { IIssueLabel } from "@plane/types";
// hooks
import { useLabel } from "@/hooks/store/use-label";
import { useActiveGitlabSync } from "@/hooks/use-gitlab";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  data: IIssueLabel | null;
};

export const DeleteLabelModal = observer(function DeleteLabelModal(props: Props) {
  const { isOpen, onClose, data } = props;
  // router
  const { workspaceSlug, projectId } = useParams();
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { deleteLabel } = useLabel();
  // data, read before the dialog opens so that it does not wait for it
  const gitlabSync = useActiveGitlabSync(workspaceSlug?.toString(), projectId?.toString());
  // states
  const [isDeleteLoading, setIsDeleteLoading] = useState(false);

  const handleClose = () => {
    onClose();
    setIsDeleteLoading(false);
  };

  const handleDeletion = async () => {
    if (!workspaceSlug || !projectId || !data) return;

    setIsDeleteLoading(true);

    try {
      await deleteLabel(workspaceSlug.toString(), projectId.toString(), data.id);
      handleClose();
    } catch (err) {
      setIsDeleteLoading(false);
      const error =
        err && typeof err === "object" && "error" in err && typeof err.error === "string" && err.error
          ? err.error
          : t("project_settings.labels.delete_error");
      setToast({
        type: "error",
        title: t("toast.error"),
        message: error,
      });
    }
  };

  return (
    <ConfirmDialog
      handleClose={handleClose}
      handleSubmit={handleDeletion}
      isSubmitting={isDeleteLoading}
      isOpen={isOpen}
      title={t("project_settings.labels.delete_title")}
      content={
        <>
          {t("project_settings.labels.delete_confirm", { name: data?.name ?? "" })}
          {gitlabSync && (
            <span className="mt-2 block">
              {t("project_settings.labels.gitlab_delete_note", { source: gitlabSync.source_path })}
            </span>
          )}
        </>
      }
    />
  );
});
