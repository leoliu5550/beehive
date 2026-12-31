/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";

/** Explains how to prepare and upload the project Excel template. */
export function IssueImportHelp() {
  const { t } = useTranslation();

  return (
    <section className="flex flex-col gap-3 rounded-lg border border-subtle p-4 text-body-sm-regular text-secondary">
      <h4 className="text-body-sm-semibold text-primary">{t("issue.excel_import.help.title")}</h4>
      <ol className="flex list-decimal flex-col gap-2 pl-5">
        <li>{t("issue.excel_import.help.step_download")}</li>
        <li>{t("issue.excel_import.help.step_fill")}</li>
        <li>{t("issue.excel_import.help.step_upload")}</li>
      </ol>
      <p>{t("issue.excel_import.help.limits")}</p>
    </section>
  );
}
