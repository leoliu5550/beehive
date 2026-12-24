/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
// hooks
import { getPlanningErrorMessage } from "@/hooks/use-planning";

type Props = {
  /** What could not be loaded, the planning unless given. */
  title?: string;
  error: unknown;
  onRetry: () => void;
};

export function PlanningLoadError(props: Props) {
  const { title, error, onRetry } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <div className="p-page-x">
      <Banner
        placement="inline"
        variant="danger"
        title={title ?? t("planning.load_error")}
        description={getPlanningErrorMessage(error)}
        actions={<Button variant="secondary" size="md" stretch="auto" label={t("common.retry")} onClick={onRetry} />}
      />
    </div>
  );
}
