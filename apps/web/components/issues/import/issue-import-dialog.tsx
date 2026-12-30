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
import { DownloadOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TIssueImportResponse } from "@plane/types";
// services
import { IssueService } from "@/services/issue/issue.service";
// local imports
import { IssueImportHelp } from "./issue-import-help";
import { IssueImportPreview } from "./issue-import-preview";

const MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024;
const issueService = new IssueService();

const FILE_ERROR_CODES = new Set([
  "NO_FILE",
  "FILE_TOO_LARGE",
  "INVALID_FILE",
  "INVALID_TEMPLATE",
  "EMPTY_FILE",
  "TOO_MANY_ROWS",
  "SHEET_TOO_LARGE",
]);

type Props = {
  workspaceSlug: string;
  projectId: string;
  onImported: () => void;
  onClose: () => void;
};

/** Downloads the project Excel template, previews an uploaded workbook, and creates work items on confirmation. */
export function IssueImportDialog(props: Props) {
  const { workspaceSlug, projectId, onImported, onClose } = props;
  // refs
  const inputRef = useRef<HTMLInputElement>(null);
  // states
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<TIssueImportResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<"template" | "read" | "save" | null>(null);
  // i18n
  const { t } = useTranslation();

  const canImport = Boolean(file && preview && preview.error_count === 0 && preview.valid_count > 0);

  const resolveErrorText = (err: unknown): string => {
    if (err && typeof err === "object" && "code" in err) {
      const code = String((err as { code?: unknown }).code ?? "");
      if (FILE_ERROR_CODES.has(code)) {
        return t(`issue.excel_import.problems.${code.toLowerCase()}`);
      }
    }
    if (err && typeof err === "object" && "error" in err && typeof (err as { error?: unknown }).error === "string") {
      return (err as { error: string }).error;
    }
    return t("something_went_wrong_please_try_again");
  };

  const handleDownloadTemplate = async () => {
    setPending("template");
    setError(null);
    try {
      const { blob, filename } = await issueService.downloadImportTemplate(workspaceSlug, projectId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(resolveErrorText(err));
    } finally {
      setPending(null);
    }
  };

  const handleFileSelected = async (chosen: File) => {
    setFile(chosen);
    setPreview(null);
    setError(null);

    if (!chosen.name.toLowerCase().endsWith(".xlsx")) {
      setError(t("issue.excel_import.problems.invalid_file"));
      return;
    }
    if (chosen.size > MAX_FILE_SIZE_BYTES) {
      setError(t("issue.excel_import.problems.file_too_large"));
      return;
    }

    setPending("read");
    try {
      const result = await issueService.importIssues(workspaceSlug, projectId, chosen, true);
      setPreview(result);
    } catch (err) {
      setError(resolveErrorText(err));
    } finally {
      setPending(null);
    }
  };

  const handleImport = async () => {
    if (!file || !canImport) return;
    setPending("save");
    setError(null);
    try {
      const result = await issueService.importIssues(workspaceSlug, projectId, file, false);
      setToast({
        type: "success",
        title: t("issue.excel_import.imported_toast", { count: result.created_count }),
      });
      onImported();
      onClose();
    } catch (err) {
      setError(resolveErrorText(err));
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
              <DialogTitle>{t("issue.excel_import.title")}</DialogTitle>
              <DialogDescription>{t("issue.excel_import.description")}</DialogDescription>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-5">
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  icon={<DownloadOutline className="size-4" />}
                  iconPosition="start"
                  label={t("issue.excel_import.download_template")}
                  onClick={() => void handleDownloadTemplate()}
                  loading={pending === "template"}
                  disabled={pending === "read" || pending === "save"}
                />
                <input
                  ref={inputRef}
                  type="file"
                  accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                  className="hidden"
                  onChange={(e) => {
                    const chosen = e.target.files?.[0];
                    e.target.value = "";
                    if (chosen) void handleFileSelected(chosen);
                  }}
                />
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  label={file ? t("issue.excel_import.choose_other") : t("issue.excel_import.choose_file")}
                  onClick={() => inputRef.current?.click()}
                  loading={pending === "read"}
                  disabled={pending === "save" || pending === "template"}
                />
                {file && <span className="min-w-0 text-body-sm-regular break-all text-secondary">{file.name}</span>}
              </div>

              <div aria-live="polite" className="empty:sr-only">
                {error && (
                  <Banner
                    placement="inline"
                    variant="danger"
                    title={t("issue.excel_import.error_title")}
                    description={error}
                  />
                )}
                {preview && preview.error_count > 0 && (
                  <Banner
                    placement="inline"
                    variant="danger"
                    title={t("issue.excel_import.fix_errors_title")}
                    description={t("issue.excel_import.fix_errors_description", {
                      errorCount: preview.error_count,
                      total: preview.total,
                    })}
                  />
                )}
                {preview && preview.error_count === 0 && preview.valid_count > 0 && (
                  <p className="text-body-sm-regular text-secondary">
                    {t("issue.excel_import.ready", { count: preview.valid_count })}
                  </p>
                )}
              </div>

              {preview ? <IssueImportPreview items={preview.items} errors={preview.errors} /> : <IssueImportHelp />}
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
            label={
              canImport && preview
                ? t("issue.excel_import.confirm_with_count", { count: preview.valid_count })
                : t("issue.excel_import.confirm")
            }
            onClick={() => void handleImport()}
            loading={pending === "save"}
            disabled={!canImport || pending !== null}
          />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
