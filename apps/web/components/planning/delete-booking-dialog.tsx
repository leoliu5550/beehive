/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TResourceBooking } from "@plane/types";
// hooks
import { getPlanningErrorMessage, planningService, useRefreshPlanning } from "@/hooks/use-planning";
// local imports
import { useBookingUndo } from "./use-booking-undo";

type Props = {
  workspaceSlug: string;
  booking: TResourceBooking;
  isOpen: boolean;
  onClose: () => void;
  onDeleted?: () => void;
};

export function DeleteBookingDialog(props: Props) {
  const { workspaceSlug, booking, isOpen, onClose, onDeleted } = props;
  // states
  const [isDeleting, setIsDeleting] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const refreshPlanning = useRefreshPlanning(workspaceSlug);
  const announce = useBookingUndo(workspaceSlug);

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await planningService.deleteBooking(workspaceSlug, booking.project_id, booking.id);
      announce({ type: "deleted", booking });
      void refreshPlanning();
      onClose();
      onDeleted?.();
    } catch (error) {
      setToast({
        type: "error",
        title: t("planning.toast.delete_error"),
        message: getPlanningErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <ConfirmDialog
      isOpen={isOpen}
      handleClose={onClose}
      handleSubmit={handleDelete}
      isSubmitting={isDeleting}
      title={t("planning.delete.title")}
      content={t("planning.delete.description")}
      primaryButtonText={{ default: t("delete"), loading: t("planning.delete.loading") }}
    />
  );
}
