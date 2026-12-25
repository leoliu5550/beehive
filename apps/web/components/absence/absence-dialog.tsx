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
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TAbsenceDraft } from "@plane/services";
import {
  DEFAULT_WORKING_TIME,
  getAbsenceHours,
  getAbsenceKind,
  getAbsencePayload,
  getAbsenceProblems,
  getAbsenceTime,
  isSameAbsenceTime,
  toPlainDate,
} from "@plane/services";
import type { TAbsence, TAbsenceCollision, TPlanningColumn } from "@plane/types";
// components
import { usePersonName } from "@/components/planning/person-name";
import { usePlanningFormat } from "@/components/planning/use-planning-format";
// hooks
import { useUser } from "@/hooks/store/user";
import { absenceService, useRefreshAbsences } from "@/hooks/use-absences";
import { getPlanningErrorMessage } from "@/hooks/use-planning";
import { useWorkCalendar } from "@/hooks/use-work-calendar";
// local imports
import { AbsenceFields } from "./absence-fields";
import { useAbsenceFormat } from "./use-absence-format";

/** For the button that replaces the one that had the focus. */
const focusOnMount = (element: HTMLElement | null) => element?.focus();

export type TAbsenceDialogProps = {
  workspaceSlug: string;
  /** Whose absence it is. */
  memberId: string;
  /** The absence to change, none for a new one. */
  absence?: TAbsence;
  /** The dates that a new absence starts with, today unless given. */
  range?: TPlanningColumn;
  onClose: () => void;
  /**
   * After something was saved or deleted, when the dialog closes: it stays open to name the planned work that an absence
   * collides with. Lists that use the hooks of the planning, the calendar and the absences refresh by themselves.
   */
  onSaved?: () => void;
};

/** Enters, changes or deletes when somebody is not there. It never asks why. */
export const AbsenceDialog = observer(function AbsenceDialog(props: TAbsenceDialogProps) {
  const { workspaceSlug, memberId, absence, range, onClose, onSaved } = props;
  // states
  const [changes, setChanges] = useState<Partial<TAbsenceDraft>>({});
  const [collisions, setCollisions] = useState<TAbsenceCollision[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [pending, setPending] = useState<"save" | "delete" | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { data: currentUser } = useUser();
  // hooks
  const refreshAbsences = useRefreshAbsences(workspaceSlug);
  const getPersonName = usePersonName();
  const format = usePlanningFormat();
  const absenceFormat = useAbsenceFormat();
  // derived values
  const today = toPlainDate(new Date());
  const startDate = changes.startDate ?? absence?.start_date ?? range?.from ?? today;
  const endDate = changes.endDate ?? absence?.end_date ?? range?.to ?? today;
  // data
  const {
    data: calendar,
    error: calendarError,
    isLoading: isCalendarLoading,
  } = useWorkCalendar(workspaceSlug, { from: startDate, to: endDate });
  const workingTime = calendar ?? DEFAULT_WORKING_TIME;
  const draft: TAbsenceDraft = {
    kind: absence ? getAbsenceKind(absence, workingTime) : "whole_day",
    startTime: absence?.start_time ?? workingTime.day_start,
    endTime: absence?.end_time ?? workingTime.day_end,
    ...changes,
    startDate,
    endDate,
  };
  const time = getAbsenceTime(draft, workingTime);
  const problems = getAbsenceProblems(time);
  // the halves of the day are not known before
  const isReady = Boolean(calendar ?? calendarError);
  const isChanged = !absence || !isSameAbsenceTime(absence, time);
  const canSubmit = isReady && isChanged && problems.length === 0 && pending === null;
  const isOneself = currentUser?.id === memberId;

  const finish = () => {
    onSaved?.();
    onClose();
  };

  const close = () => {
    if (pending !== null) return;
    if (collisions) finish();
    else onClose();
  };

  const submit = async () => {
    setPending("save");
    setError(null);
    try {
      const saved = absence
        ? await absenceService.update(workspaceSlug, absence.id, time)
        : await absenceService.create(workspaceSlug, getAbsencePayload(draft, workingTime, memberId));
      void refreshAbsences();
      if (saved.collisions.length > 0) setCollisions(saved.collisions);
      else {
        setToast({
          type: "success",
          title: t("absence.saved"),
          message: saved.hours === 0 ? t("absence.no_hours") : undefined,
        });
        finish();
      }
    } catch (err) {
      setError(getPlanningErrorMessage(err) ?? t("something_went_wrong_please_try_again"));
    } finally {
      setPending(null);
    }
  };

  const handleDelete = async () => {
    if (!absence) return;
    setPending("delete");
    try {
      await absenceService.remove(workspaceSlug, absence.id);
      setToast({ type: "success", title: t("absence.deleted") });
      void refreshAbsences();
      finish();
    } catch (err) {
      setToast({
        type: "error",
        title: t("absence.delete_error"),
        message: getPlanningErrorMessage(err) ?? t("something_went_wrong_please_try_again"),
      });
      setIsDeleteOpen(false);
    } finally {
      setPending(null);
    }
  };

  const getHoursText = () => {
    if (!calendar || isCalendarLoading || problems.length > 0) return null;
    const hours = getAbsenceHours(time, calendar);
    return hours > 0 ? t("absence.hours", { hours: format.number(hours) }) : t("absence.no_hours");
  };

  return (
    <Dialog
      open
      disablePointerDismissal
      onOpenChange={(open) => {
        if (!open) close();
      }}
    >
      <DialogContent size="sm">
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(e) => {
            e.preventDefault();
            // React hands on what is submitted in a dialog to a form around it
            e.stopPropagation();
            if (canSubmit && !collisions) void submit();
          }}
        >
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{absence ? t("absence.edit") : t("absence.add")}</DialogTitle>
                {!isOneself && <DialogDescription>{getPersonName(memberId)}</DialogDescription>}
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div aria-live="polite">
                {error && !collisions && (
                  <div className="mb-5">
                    <Banner placement="inline" variant="danger" title={t("absence.save_error")} description={error} />
                  </div>
                )}
                {collisions && (
                  <Banner
                    placement="inline"
                    variant="warning"
                    title={t("absence.collisions.title")}
                    description={t("absence.collisions.description")}
                  />
                )}
              </div>
              {collisions ? (
                <div className="mt-4 flex flex-col gap-2">
                  <p className="text-body-sm-regular text-secondary">{absenceFormat.when(time)}</p>
                  <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
                    {collisions.map(({ date, project_name, hours }) => (
                      <li
                        key={`${date} ${project_name}`}
                        className="flex flex-wrap justify-between gap-x-4 px-3 py-2 text-body-sm-regular text-primary"
                      >
                        <span className="min-w-0 break-words">{project_name}</span>
                        <span className="text-secondary">{`${format.weekdayDate(date)} · ${format.hours(hours)}`}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <div className="flex flex-col gap-5">
                  <AbsenceFields
                    draft={draft}
                    onChange={(data) => setChanges((current) => ({ ...current, ...data }))}
                    workingTime={workingTime}
                    problems={problems}
                    disabled={pending !== null}
                  />
                  <div className="flex flex-col gap-1 text-body-xs-regular text-secondary">
                    <p aria-live="polite">{getHoursText()}</p>
                    <p>{t("absence.privacy")}</p>
                  </div>
                </div>
              )}
            </DialogBody>
          </DialogMain>
          <DialogActions>
            {collisions ? (
              <Button
                key="close"
                ref={focusOnMount}
                variant="primary"
                size="md"
                stretch="auto"
                label={t("close")}
                onClick={finish}
              />
            ) : (
              <>
                {absence && (
                  <div className="mr-auto">
                    <Button
                      variant="danger-outline"
                      size="md"
                      stretch="auto"
                      label={t("delete")}
                      onClick={() => setIsDeleteOpen(true)}
                      disabled={pending !== null}
                    />
                  </div>
                )}
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  label={t("cancel")}
                  onClick={close}
                  disabled={pending !== null}
                />
                <Button
                  key="save"
                  type="submit"
                  variant="primary"
                  size="md"
                  stretch="auto"
                  label={t("save")}
                  loading={pending === "save"}
                  disabled={!canSubmit && pending !== "save"}
                />
              </>
            )}
          </DialogActions>
        </form>
        {absence && (
          <ConfirmDialog
            isOpen={isDeleteOpen}
            handleClose={() => setIsDeleteOpen(false)}
            handleSubmit={handleDelete}
            isSubmitting={pending === "delete"}
            title={t("absence.delete_title")}
            content={t("absence.delete_description")}
            primaryButtonText={{ default: t("delete"), loading: t("deleting") }}
          />
        )}
      </DialogContent>
    </Dialog>
  );
});
