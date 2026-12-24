/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Banner } from "@makeplane/propel/components/banner";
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
import type { TPlanningProject } from "@plane/types";
// local imports
import { BookingFields } from "./booking-fields";
import { DeleteBookingDialog } from "./delete-booking-dialog";
import { BookingPeopleField } from "./people-field";
import { usePersonName } from "./person-name";
import type { TBookingForm, TBookingTarget } from "./use-booking-form";
import { useBookingForm } from "./use-booking-form";
import { usePlanningFormat } from "./use-planning-format";

const SHOWN_CONFLICTS = 5;

const TITLES = {
  create: "planning.add",
  edit: "planning.form.edit_title",
  assign: "planning.assign",
} as const;

type ConflictProps = {
  form: TBookingForm;
};

/** Why the booking cannot be saved for the chosen person. */
const BookingConflict = observer(function BookingConflict(props: ConflictProps) {
  const { form } = props;
  const { conflict, draft } = form;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();

  if (!draft.memberId) return null;
  const name = getPersonName(draft.memberId);
  if (form.isStranger)
    return <Banner placement="inline" variant="warning" title={t("planning.form.not_member", { name })} />;
  if (!conflict) return null;

  const shown = form.isConflictListed ? [] : conflict.conflicts.slice(0, SHOWN_CONFLICTS);
  const hiddenCount = form.isConflictListed ? 0 : conflict.conflict_count - shown.length;

  return (
    <Banner
      placement="inline"
      variant="danger"
      title={t("planning.form.conflict_title", { name })}
      description={
        <span className="flex flex-col gap-1">
          <span>{t("planning.form.conflict_description", { count: conflict.conflict_count })}</span>
          {shown.map((day) => (
            <span key={day.date}>{format.conflict(day)}</span>
          ))}
          {hiddenCount > 0 && <span>{t("planning.form.more_days", { count: hiddenCount })}</span>}
          {form.canForce && <span>{t("planning.form.conflict_admin")}</span>}
        </span>
      }
    />
  );
});

type Props = {
  workspaceSlug: string;
  target: TBookingTarget;
  /** The projects to choose from, when the page is not about one project. */
  projects?: TPlanningProject[];
  onClose: () => void;
};

/** Plans hours, changes them, or assigns a person to an open position. */
export const BookingDialog = observer(function BookingDialog(props: Props) {
  const { workspaceSlug, target, projects, onClose } = props;
  // states
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const form = useBookingForm({ workspaceSlug, target, onClose });
  const format = usePlanningFormat();
  // derived values
  const { booking } = form;
  const isAssigning = form.mode === "assign";
  const projectName = projects?.find((project) => project.id === booking?.project_id)?.name;

  return (
    <Dialog
      open
      disablePointerDismissal
      onOpenChange={(open) => {
        if (!open && !form.isSubmitting) onClose();
      }}
    >
      <DialogContent size={isAssigning ? "sm" : "lg"}>
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t(TITLES[form.mode])}</DialogTitle>
              {booking && (
                <DialogDescription>
                  {[projectName, isAssigning && booking.title, isAssigning && format.schedule(booking)]
                    .filter(Boolean)
                    .join(" · ")}
                </DialogDescription>
              )}
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            {isAssigning ? (
              <BookingPeopleField form={form} />
            ) : (
              <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                <BookingFields form={form} projects={projects} />
                <BookingPeopleField form={form} />
              </div>
            )}
          </DialogBody>
          <div aria-live="polite" className="max-h-52 shrink-0 overflow-y-auto">
            <BookingConflict form={form} />
          </div>
        </DialogMain>
        <DialogActions>
          {booking && !isAssigning && (
            <div className="mr-auto">
              <Button
                variant="danger-outline"
                size="md"
                stretch="auto"
                label={t("delete")}
                onClick={() => setIsDeleteOpen(true)}
                disabled={form.isSubmitting}
              />
            </div>
          )}
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label={t("cancel")}
            onClick={onClose}
            disabled={form.isSubmitting}
          />
          {form.canForce && (
            <Button
              variant="danger"
              size="md"
              stretch="auto"
              label={t("planning.form.book_anyway")}
              onClick={() => void form.submit(true)}
              disabled={form.isSubmitting}
            />
          )}
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={isAssigning ? t("planning.assign") : t("save")}
            onClick={() => void form.submit()}
            loading={form.isSubmitting}
            disabled={!form.canSubmit}
          />
        </DialogActions>
        {booking && (
          <DeleteBookingDialog
            workspaceSlug={workspaceSlug}
            booking={booking}
            isOpen={isDeleteOpen}
            onClose={() => setIsDeleteOpen(false)}
            onDeleted={onClose}
          />
        )}
      </DialogContent>
    </Dialog>
  );
});
