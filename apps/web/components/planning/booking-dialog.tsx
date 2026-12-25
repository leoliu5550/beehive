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
import { BookingChanges } from "./booking-changes";
import { BookingFields } from "./booking-fields";
import { ConflictDays } from "./conflict-days";
import { DeleteBookingDialog } from "./delete-booking-dialog";
import { BookingPeopleField } from "./people-field";
import { usePersonName } from "./person-name";
import type { TBookingForm, TBookingTarget } from "./use-booking-form";
import { useBookingForm } from "./use-booking-form";
import { usePlanningFormat } from "./use-planning-format";

const TITLES = {
  create: "planning.add",
  edit: "planning.form.edit_title",
  assign: "planning.assign",
} as const;

/** What the user can agree to in order to save after all. */
const QUESTIONS = {
  days_off: { label: "planning.form.count_as_overtime", answer: "overtime" },
  absence: { label: "planning.form.book_anyway", answer: "absence" },
} as const;

type ObstacleProps = {
  form: TBookingForm;
};

/** Why the booking cannot simply be saved, and what there is to agree to. */
const BookingObstacle = observer(function BookingObstacle(props: ObstacleProps) {
  const { form } = props;
  const { obstacle, draft } = form;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();

  if (form.isStranger && draft.memberId)
    return (
      <Banner
        placement="inline"
        variant="warning"
        title={t("planning.form.not_member", { name: getPersonName(draft.memberId) })}
      />
    );
  if (!obstacle) return null;
  if (obstacle.type === "days_off")
    return (
      <Banner
        placement="inline"
        variant="warning"
        title={t("planning.form.days_off_title")}
        description={
          <span className="flex flex-col gap-1">
            <span>{format.list(format.namedDays(obstacle.daysOff))}</span>
            <span>{t("planning.form.overtime_description")}</span>
          </span>
        }
      />
    );
  if (!draft.memberId) return null;

  const name = getPersonName(draft.memberId);
  const isAbsence = obstacle.type === "absence";
  return (
    <Banner
      placement="inline"
      variant={isAbsence ? "warning" : "danger"}
      title={t(isAbsence ? "planning.form.absence_title" : "planning.form.conflict_title", { name })}
      description={
        <span className="flex flex-col gap-1">
          <span>
            {isAbsence
              ? t("planning.form.absence_description")
              : t("planning.form.conflict_description", { count: obstacle.conflict_count })}
          </span>
          {!form.isConflictListed && (
            <ConflictDays
              conflicts={obstacle.conflicts}
              count={obstacle.conflict_count}
              schedule={form.payload}
              calendar={form.calendar}
            />
          )}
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
  // what everybody may agree to takes the place of saving
  const question = form.obstacle && form.obstacle.type !== "limit" && !form.isStranger ? form.obstacle.type : null;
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
          {booking && !isAssigning && form.changes && Object.keys(form.changes).length > 0 && (
            <div className="max-h-40 shrink-0 overflow-y-auto">
              <BookingChanges booking={booking} draft={form.payload} changes={form.changes} />
            </div>
          )}
          <div aria-live="polite" className="max-h-52 shrink-0 overflow-y-auto">
            <BookingObstacle form={form} />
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
              onClick={() => void form.submit("force")}
              disabled={form.isSubmitting}
            />
          )}
          {question ? (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={t(QUESTIONS[question].label)}
              onClick={() => void form.submit(QUESTIONS[question].answer)}
              loading={form.isSubmitting}
            />
          ) : (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={isAssigning ? t("planning.assign") : t("save")}
              onClick={() => void form.submit()}
              loading={form.isSubmitting}
              disabled={!form.canSubmit}
            />
          )}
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
