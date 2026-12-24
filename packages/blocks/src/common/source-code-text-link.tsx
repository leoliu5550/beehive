/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { SOURCE_CODE_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";

type SourceCodeTextLinkProps = {
  /** Classes for the place it stands in, e.g. its position. */
  className?: string;
};

/**
 * A quiet text link to the source code of the running app, for pages without the top bar. Section 13 of
 * the AGPL asks to offer the source to everyone who uses the app over a network: do not hide it.
 */
export function SourceCodeTextLink({ className }: SourceCodeTextLinkProps) {
  const { t } = useTranslation();

  return (
    <a
      href={SOURCE_CODE_URL}
      target="_blank"
      rel="noopener noreferrer"
      className={cn("text-caption-sm-regular text-tertiary hover:text-primary hover:underline", className)}
    >
      {t("source_code")}
    </a>
  );
}
