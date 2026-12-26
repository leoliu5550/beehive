/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React from "react";
import { CloseOutline } from "@makeplane/propel/icons";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { Dialog, DialogClose, DialogCloseGroup, DialogContent } from "@makeplane/propel/components/dialog";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { useTranslation } from "@plane/i18n";
import type { IWorkspaceBulkInviteFormData } from "@plane/types";
// components
import { InvitationModalActions } from "@/components/workspace/invite-modal/actions";
import { InvitationFields } from "@/components/workspace/invite-modal/fields";
import { InvitationForm } from "@/components/workspace/invite-modal/form";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useWorkspaceInvitationActions } from "@/hooks/use-workspace-invitation";

export type TSendWorkspaceInvitationModalProps = {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (data: IWorkspaceBulkInviteFormData) => Promise<void> | undefined;
};

export const SendWorkspaceInvitationModal = observer(function SendWorkspaceInvitationModal(
  props: TSendWorkspaceInvitationModalProps
) {
  const { isOpen, onClose, onSubmit } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { workspaceInfoBySlug } = useUserPermissions();
  // router
  const { workspaceSlug } = useParams();
  // derived values
  const { control, fields, formState, remove, onFormSubmit, handleClose, appendField } = useWorkspaceInvitationActions({
    onSubmit,
    onClose,
  });

  return (
    <Dialog
      open={isOpen}
      // A stray click outside must not discard the email addresses typed so far.
      disablePointerDismissal
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      <DialogContent size="md">
        <DialogCloseGroup>
          <IconButton
            size="sm"
            variant="ghost"
            icon={<Icon icon={CloseOutline} />}
            aria-label={t("close")}
            render={<DialogClose />}
          />
        </DialogCloseGroup>
        <InvitationForm
          title={t("workspace_settings.settings.members.modal.title")}
          description={
            workspaceInfoBySlug(workspaceSlug.toString())?.directory_enabled
              ? t("workspace_settings.settings.directory.added_by_hand")
              : t("workspace_settings.settings.members.modal.description")
          }
          onSubmit={onFormSubmit}
          actions={
            <InvitationModalActions
              isSubmitting={formState.isSubmitting}
              handleClose={handleClose}
              appendField={appendField}
              // DialogMain already spaces its rows 16px apart; with this the gap stays the legacy 20px.
              className="mt-1"
            />
          }
        >
          <InvitationFields
            workspaceSlug={workspaceSlug.toString()}
            fields={fields}
            control={control}
            formState={formState}
            remove={remove}
          />
        </InvitationForm>
      </DialogContent>
    </Dialog>
  );
});
