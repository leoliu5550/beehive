/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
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
import { useTranslation } from "@plane/i18n";
import type { TResourceBooking } from "@plane/types";
// local imports
import { BookingItem } from "./booking-item";
import type { TBookingTarget } from "./use-booking-form";

type Props = {
  title: string;
  description?: string;
  bookings: TResourceBooking[];
  getProject?: (projectId: string) => { name: string; dot: string } | undefined;
  /** Opens the dialog that changes a booking. Without it, the bookings are read-only. */
  onChange?: (target: TBookingTarget) => void;
  /** Which bookings `onChange` is for. All, when it is left out. */
  canChange?: (booking: TResourceBooking) => boolean;
  onAdd?: () => void;
  onClose: () => void;
  /** Shown above the bookings. */
  children?: ReactNode;
};

/** A list of bookings, each of which can be opened. */
export function BookingsDialog(props: Props) {
  const { title, description, bookings, getProject, onChange, canChange, onAdd, onClose, children } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="sm">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{title}</DialogTitle>
              {description && <DialogDescription>{description}</DialogDescription>}
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-3">
              {children}
              {bookings.length === 0 && (
                <p className="text-body-sm-regular text-tertiary">{t("planning.nothing_planned")}</p>
              )}
              {bookings.map((booking) => (
                <BookingItem
                  key={booking.id}
                  booking={booking}
                  project={getProject?.(booking.project_id)}
                  actions={
                    onChange &&
                    (!canChange || canChange(booking)) && (
                      <>
                        {!booking.member_id && (
                          <Button
                            variant="primary"
                            size="md"
                            stretch="auto"
                            label={t("planning.assign")}
                            onClick={() => onChange({ mode: "assign", booking })}
                          />
                        )}
                        <Button
                          variant="secondary"
                          size="md"
                          stretch="auto"
                          label={t("edit")}
                          onClick={() => onChange({ mode: "edit", booking })}
                        />
                      </>
                    )
                  }
                />
              ))}
            </div>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button variant="secondary" size="md" stretch="auto" label={t("close")} onClick={onClose} />
          {onAdd && <Button variant="primary" size="md" stretch="auto" label={t("planning.add")} onClick={onAdd} />}
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
