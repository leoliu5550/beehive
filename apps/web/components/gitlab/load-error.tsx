/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
// hooks
import { getGitlabErrorMessage } from "@/hooks/use-gitlab";

type Props = {
  title: string;
  error: unknown;
  onRetry: () => void;
};

export function GitlabLoadError(props: Props) {
  const { title, error, onRetry } = props;
  const { t } = useTranslation();

  return (
    <Banner
      placement="inline"
      variant="danger"
      title={title}
      description={getGitlabErrorMessage(error)}
      actions={<Button variant="secondary" size="md" stretch="auto" label={t("common.retry")} onClick={onRetry} />}
    />
  );
}
