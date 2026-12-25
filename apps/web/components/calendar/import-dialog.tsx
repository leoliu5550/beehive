/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef, useState } from "react";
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
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import {
  getCalendarFileProblem,
  getCalendarImportProblem,
  getFirstImportedDate,
  groupImportDays,
} from "@plane/services";
import type { TCalendarImport, TPlainDate } from "@plane/types";
// hooks
import { getPlanningErrorMessage } from "@/hooks/use-planning";
import { useRefreshWorkCalendar, workCalendarService } from "@/hooks/use-work-calendar";
// local imports
import { CalendarImportHelp } from "./import-help";
import { CalendarImportPreview } from "./import-preview";

type Props = {
  workspaceSlug: string;
  /** Gets the first day that was new or changed. */
  onSaved: (date: TPlainDate) => void;
  onClose: () => void;
};

/** Reads special days from a file and shows what would change before anything is saved. */
export function CalendarImportDialog(props: Props) {
  const { workspaceSlug, onSaved, onClose } = props;
  // refs
  const inputRef = useRef<HTMLInputElement>(null);
  // states
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<TCalendarImport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<"read" | "save" | null>(null);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const refreshCalendar = useRefreshWorkCalendar(workspaceSlug);
  // derived values
  const groups = preview && groupImportDays(preview.days);
  const changeCount = groups ? groups.new.length + groups.changed.length : 0;

  const getErrorText = (err: unknown): string => {
    const problem = getCalendarImportProblem(err);
    if (problem === "too_many_days") return t("calendar.import.help.limits");
    if (problem) return t(`calendar.import.problems.${problem}`);
    return getPlanningErrorMessage(err) ?? t("something_went_wrong_please_try_again");
  };

  const read = async (chosen: File) => {
    setFile(chosen);
    setPreview(null);
    setError(null);
    const problem = getCalendarFileProblem(chosen);
    if (problem) {
      setError(t(`calendar.import.problems.${problem}`));
      return;
    }
    setPending("read");
    try {
      setPreview(await workCalendarService.importDays(workspaceSlug, chosen, true));
    } catch (err) {
      setError(getErrorText(err));
    } finally {
      setPending(null);
    }
  };

  const save = async () => {
    if (!file || !preview) return;
    setPending("save");
    setError(null);
    try {
      await workCalendarService.importDays(workspaceSlug, file, false);
      setToast({ type: "success", title: t("calendar.import.saved") });
      void refreshCalendar();
      const first = getFirstImportedDate(preview.days);
      if (first) onSaved(first);
      onClose();
    } catch (err) {
      setError(getErrorText(err));
      setPending(null);
    }
  };

  return (
    <Dialog
      open
      disablePointerDismissal
      onOpenChange={(open) => {
        if (!open && pending !== "save") onClose();
      }}
    >
      <DialogContent size="lg">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t("calendar.import.title")}</DialogTitle>
              <DialogDescription>{t("calendar.import.description")}</DialogDescription>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-5">
              <div className="flex flex-wrap items-center gap-3">
                <input
                  ref={inputRef}
                  type="file"
                  accept=".ics,.csv"
                  className="hidden"
                  onChange={(e) => {
                    const chosen = e.target.files?.[0];
                    // the same file can be chosen again after it was corrected
                    e.target.value = "";
                    if (chosen) void read(chosen);
                  }}
                />
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  label={file ? t("calendar.import.choose_other") : t("calendar.import.choose")}
                  onClick={() => inputRef.current?.click()}
                  loading={pending === "read"}
                  disabled={pending === "save"}
                />
                {file && <span className="min-w-0 text-body-sm-regular break-all text-secondary">{file.name}</span>}
              </div>
              <div aria-live="polite" className="empty:sr-only">
                {error && (
                  <Banner placement="inline" variant="danger" title={t("calendar.import.error")} description={error} />
                )}
                {preview && changeCount === 0 && (
                  <p className="text-body-sm-regular text-secondary">{t("calendar.import.nothing_new")}</p>
                )}
                {changeCount > 0 && (
                  <p className="text-body-sm-regular text-secondary">
                    {t("calendar.import.ready", { count: changeCount })}
                  </p>
                )}
              </div>
              {preview && groups ? (
                <CalendarImportPreview groups={groups} skipped={preview.skipped} />
              ) : (
                <CalendarImportHelp />
              )}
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
            disabled={pending === "save"}
          />
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={t("calendar.import.confirm")}
            onClick={() => void save()}
            loading={pending === "save"}
            disabled={changeCount === 0 || pending === "read"}
          />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
