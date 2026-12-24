/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { REPORT_BUG_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// ui
import { Button } from "@makeplane/propel/components/button";

const handleRetry = () => {
  window.location.reload();
};

function ErrorPage() {
  // plane hooks
  const { t } = useTranslation();

  return (
    <div className="grid h-screen place-items-center bg-surface-1 p-4">
      <div className="space-y-8 text-center">
        <div className="space-y-2">
          <h3 className="text-h6-semibold">{t("something_went_wrong")}</h3>
          <p className="mx-auto text-body-xs-regular text-secondary md:w-1/2">{t("instance.error.description")}</p>
          <a
            href={REPORT_BUG_URL}
            target="_blank"
            className="text-body-xs-regular text-accent-primary"
            rel="noopener noreferrer"
          >
            {t("power_k.help_actions.report_bug")}
          </a>
        </div>
        <div className="flex items-center justify-center gap-2">
          <Button variant="primary" size="md" stretch="auto" label={t("instance.error.reload")} onClick={handleRetry} />
          {/* <Button variant="secondary" size="lg" onClick={() => {}}>
            Sign out
          </Button> */}
        </div>
      </div>
    </div>
  );
}

export default ErrorPage;
