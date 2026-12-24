/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { REPORT_BUG_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";

export function MaintenanceMessage() {
  // plane hooks
  const { t } = useTranslation();

  return (
    <>
      <div className="flex flex-col gap-2.5">
        <h1 className="text-left text-h5-semibold text-primary">{t("instance.maintenance.title")}</h1>
        <span className="text-left text-body-sm-medium text-secondary">{t("instance.maintenance.description")}</span>
      </div>
      <div className="mt-1 flex items-center justify-start gap-6">
        <a
          href={REPORT_BUG_URL}
          target="_blank"
          rel="noopener noreferrer"
          className="text-body-xs-regular text-accent-primary hover:underline"
        >
          {t("power_k.help_actions.report_bug")}
        </a>
      </div>
    </>
  );
}
