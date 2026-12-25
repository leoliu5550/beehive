/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { UndoOutline } from "@makeplane/propel/icons";
import { toastManager, setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { getUndoValues } from "@plane/services";
import type { TBookingConfirmation, TResourceBooking, TResourceBookingUpdatePayload } from "@plane/types";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import {
  getPlanningErrorMessage,
  getUndoProblem,
  isTooManyHours,
  planningService,
  useRefreshPlanning,
} from "@/hooks/use-planning";

/** Long enough to read the message, notice the mistake and reach the button. */
const UNDO_TIMEOUT = 12_000;

/** What was done, and what is needed to take it back. */
export type TBookingAction =
  | { type: "created"; bookings: TResourceBooking[] }
  /** `booking` is what it was before the changes. */
  | { type: "changed"; booking: TResourceBooking; changes: TResourceBookingUpdatePayload }
  | { type: "deleted"; booking: TResourceBooking };

/** Tells what was done to a booking and offers to take it back. When that is not possible, it says so and why. */
export const useBookingUndo = (workspaceSlug: string) => {
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { hasRight } = useUserPermissions();
  // hooks
  const refreshPlanning = useRefreshPlanning(workspaceSlug);
  // derived values
  const mayForce = hasRight(workspaceSlug, "bookings.manage");

  return useCallback(
    (action: TBookingAction) => {
      // What is taken back was already agreed to when it was planned. It still is refused when others took the time.
      const getConfirmation = (booking: TResourceBooking): TBookingConfirmation => ({
        accept_absence: true,
        ...(booking.is_forced && mayForce && { force: true }),
      });

      /** The reasons why bookings could not be taken back. */
      const undo = async (): Promise<unknown[]> => {
        const requests = (): Promise<unknown>[] => {
          switch (action.type) {
            case "created":
              return action.bookings.map(({ id, project_id }) =>
                planningService.deleteBooking(workspaceSlug, project_id, id)
              );
            case "changed": {
              const { booking, changes } = action;
              return [
                planningService.updateBooking(workspaceSlug, booking.project_id, booking.id, {
                  ...getUndoValues(booking, changes),
                  ...getConfirmation(booking),
                }),
              ];
            }
            case "deleted": {
              const { booking } = action;
              return [
                planningService.restoreBooking(workspaceSlug, booking.project_id, booking.id, getConfirmation(booking)),
              ];
            }
          }
        };
        const results = await Promise.allSettled(requests());
        return results.flatMap((result) => (result.status === "rejected" ? [result.reason] : []));
      };

      const getReason = (error: unknown) => {
        if (isTooManyHours(error)) return t("planning.form.too_many_hours");
        const problem = getUndoProblem(error);
        if (problem) return t(`planning.undo.${problem}`);
        return getPlanningErrorMessage(error) ?? t("something_went_wrong_please_try_again");
      };

      const handleUndo = async () => {
        // the button works once
        toastManager.close(toastId);
        const errors = await undo();
        void refreshPlanning();
        if (errors.length === 0) {
          setToast({ type: "success", title: t("planning.undo.done") });
          return;
        }
        const total = action.type === "created" ? action.bookings.length : 1;
        setToast({
          type: "error",
          title:
            errors.length < total
              ? t("planning.undo.partly", { count: errors.length, total })
              : t("planning.undo.failed"),
          message: getReason(errors[0]),
        });
      };

      const toastId = toastManager.add({
        title: t(action.type === "deleted" ? "planning.toast.deleted" : "planning.toast.saved"),
        timeout: UNDO_TIMEOUT,
        // the actions of a toast look like plain text, so this one brings a button of its own
        description: (
          <span className="block pt-1.5">
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              icon={<Icon icon={UndoOutline} />}
              label={t("planning.undo.action")}
              onClick={() => void handleUndo()}
            />
          </span>
        ),
        data: { variant: "success" },
      });
    },
    [mayForce, refreshPlanning, t, workspaceSlug]
  );
};
