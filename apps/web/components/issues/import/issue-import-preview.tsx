/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { useTranslation } from "@plane/i18n";
import type { TIssueImportError, TIssueImportPreviewItem } from "@plane/types";

type Props = {
  items: TIssueImportPreviewItem[];
  errors: TIssueImportError[];
};

const MAX_PREVIEW_ROWS = 100;

/** Shows validation errors (if any) and a table preview of the work items ready to be created. */
export function IssueImportPreview(props: Props) {
  const { items, errors } = props;
  const { t } = useTranslation();

  const visibleItems = items.slice(0, MAX_PREVIEW_ROWS);
  const hiddenCount = Math.max(0, items.length - visibleItems.length);

  return (
    <div className="flex flex-col gap-5">
      {errors.length > 0 && (
        <section className="flex flex-col gap-2">
          <h4 className="text-body-sm-semibold text-danger-primary">
            {t("issue.excel_import.errors_heading", { count: errors.length })}
          </h4>
          <div className="max-h-56 overflow-auto rounded-lg border border-subtle">
            <table className="w-full border-collapse text-left text-body-sm-regular">
              <thead className="sticky top-0 bg-layer-1 text-caption-md-medium text-secondary">
                <tr className="border-b border-subtle">
                  <th className="px-3 py-2">{t("issue.excel_import.columns.row")}</th>
                  <th className="px-3 py-2">{t("issue.excel_import.columns.column")}</th>
                  <th className="px-3 py-2">{t("issue.excel_import.columns.reason")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-subtle">
                {errors.map((err) => (
                  <tr key={`${err.row}-${err.column}-${err.code}-${err.message}`}>
                    <td className="px-3 py-2 whitespace-nowrap text-secondary tabular-nums">
                      {t("issue.excel_import.row_number", { row: err.row })}
                    </td>
                    <td className="px-3 py-2 font-medium whitespace-nowrap text-primary">{err.column}</td>
                    <td className="px-3 py-2 text-danger-primary">{err.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {items.length > 0 && (
        <section className="flex flex-col gap-2">
          <h4 className="text-body-sm-semibold text-primary">
            {t("issue.excel_import.preview_heading", { count: items.length })}
          </h4>
          <div className="max-h-64 overflow-auto rounded-lg border border-subtle">
            <table className="w-full border-collapse text-left text-body-sm-regular">
              <thead className="sticky top-0 bg-layer-1 text-caption-md-medium text-secondary">
                <tr className="border-b border-subtle">
                  <th className="px-3 py-2">{t("issue.excel_import.columns.row")}</th>
                  <th className="px-3 py-2">{t("issue.excel_import.columns.name")}</th>
                  <th className="px-3 py-2">{t("issue.excel_import.columns.state")}</th>
                  <th className="px-3 py-2">{t("issue.excel_import.columns.priority")}</th>
                  <th className="px-3 py-2">{t("issue.excel_import.columns.dates")}</th>
                  <th className="px-3 py-2">{t("issue.excel_import.columns.assignees")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-subtle">
                {visibleItems.map((item) => (
                  <tr key={item.row}>
                    <td className="px-3 py-2 whitespace-nowrap text-secondary tabular-nums">{item.row}</td>
                    <td className="max-w-56 truncate px-3 py-2 text-primary" title={item.name}>
                      {item.name}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap text-secondary">
                      {item.state ? <Badge size="sm" variant="neutral" label={item.state} /> : "—"}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap text-secondary capitalize">{item.priority}</td>
                    <td className="px-3 py-2 whitespace-nowrap text-secondary tabular-nums">
                      {item.start_date || item.target_date
                        ? `${item.start_date ?? "—"} → ${item.target_date ?? "—"}`
                        : "—"}
                    </td>
                    <td className="max-w-44 truncate px-3 py-2 text-secondary" title={item.assignees.join(", ")}>
                      {item.assignees.length > 0 ? item.assignees.join(", ") : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {hiddenCount > 0 && (
            <p className="text-caption-md-regular text-tertiary">
              {t("issue.excel_import.more_rows", { count: hiddenCount })}
            </p>
          )}
        </section>
      )}
    </div>
  );
}
