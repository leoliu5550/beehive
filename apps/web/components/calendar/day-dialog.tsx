/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { InputField } from "@makeplane/propel/components/input-field";
import { RadioGroupField, RadioGroupFieldOption } from "@makeplane/propel/components/radio-group-field";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { MAX_CALENDAR_DAY_NAME_LENGTH } from "@plane/services";
import type { TCalendarDayKind, TPlainDate } from "@plane/types";
// hooks
import { getPlanningErrorMessage } from "@/hooks/use-planning";
import { useRefreshWorkCalendar, useWorkCalendar, workCalendarService } from "@/hooks/use-work-calendar";
// local imports
import { DateField } from "./date-field";

type Props = {
  workspaceSlug: string;
  initialDate: TPlainDate;
  onSaved: (date: TPlainDate) => void;
  onClose: () => void;
};

/** Adds a holiday, or a day that is worked although it is not one of the weekly working days. */
export function CalendarDayDialog(props: Props) {
  const { workspaceSlug, initialDate, onSaved, onClose } = props;
  // states
  const [date, setDate] = useState(initialDate);
  const [kind, setKind] = useState<TCalendarDayKind>("off");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const refreshCalendar = useRefreshWorkCalendar(workspaceSlug);
  // data
  const { data: calendar } = useWorkCalendar(workspaceSlug, { from: date, to: date });
  // derived values
  const existing = calendar?.days.find((day) => day.date === date);
  const canSubmit = name.trim() !== "" && !isSaving;

  const submit = async () => {
    setIsSaving(true);
    setError(null);
    try {
      await workCalendarService.addDay(workspaceSlug, { date, kind, name: name.trim() });
      setToast({ type: "success", title: t("calendar.days.saved") });
      void refreshCalendar();
      onSaved(date);
      onClose();
    } catch (err) {
      setError(getPlanningErrorMessage(err) ?? t("something_went_wrong_please_try_again"));
      setIsSaving(false);
    }
  };

  return (
    <Dialog
      open
      disablePointerDismissal
      onOpenChange={(open) => {
        if (!open && !isSaving) onClose();
      }}
    >
      <DialogContent size="sm">
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(e) => {
            e.preventDefault();
            if (canSubmit) void submit();
          }}
        >
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{t("calendar.days.add")}</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-5">
                <div aria-live="polite" className="empty:sr-only">
                  {error && (
                    <Banner
                      placement="inline"
                      variant="danger"
                      title={t("calendar.days.save_error")}
                      description={error}
                    />
                  )}
                </div>
                <div className="flex flex-col gap-1.5">
                  <DateField label={t("date")} value={date} onChange={setDate} disabled={isSaving} />
                  <p aria-live="polite" className="text-body-xs-regular text-secondary empty:sr-only">
                    {existing &&
                      t("calendar.days.replaces", { name: existing.name || t(`calendar.kinds.${existing.kind}`) })}
                  </p>
                </div>
                <InputField
                  size="lg"
                  orientation="vertical"
                  name="calendar-day-name"
                  label={t("name")}
                  required
                  maxLength={MAX_CALENDAR_DAY_NAME_LENGTH}
                  value={name}
                  onValueChange={setName}
                  disabled={isSaving}
                />
                <RadioGroupField<TCalendarDayKind>
                  name="calendar-day-kind"
                  size="lg"
                  density="comfortable"
                  label={t("calendar.days.kind")}
                  value={kind}
                  onValueChange={setKind}
                  disabled={isSaving}
                >
                  <RadioGroupFieldOption
                    value="off"
                    label={t("calendar.kinds.off")}
                    description={t("calendar.days.off_description")}
                  />
                  <RadioGroupFieldOption
                    value="working"
                    label={t("calendar.kinds.working")}
                    description={t("calendar.days.working_description")}
                  />
                </RadioGroupField>
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              label={t("cancel")}
              onClick={onClose}
              disabled={isSaving}
            />
            <Button
              type="submit"
              variant="primary"
              size="md"
              stretch="auto"
              label={t("save")}
              loading={isSaving}
              disabled={!isSaving && !canSubmit}
            />
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
}
