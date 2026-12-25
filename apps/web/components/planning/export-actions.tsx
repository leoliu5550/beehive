/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { DownloadOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TCsvCell } from "@plane/services";
import { toCsv } from "@plane/services";

const download = (fileName: string, text: string) => {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
};

type Props = {
  fileName: string;
  /** The rows that are on screen, with the heading. */
  getRows: () => TCsvCell[][];
  /** While other dates load, the page is not what it says it is. */
  isDisabled: boolean;
};

/** Takes what is on screen along, as a file or on paper. */
export function ExportActions(props: Props) {
  const { fileName, getRows, isDisabled } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <>
      <Button
        variant="secondary"
        size="md"
        stretch="auto"
        icon={<Icon icon={DownloadOutline} />}
        label={t("planning.export.csv")}
        onClick={() => download(fileName, toCsv(getRows()))}
        disabled={isDisabled}
      />
      <Button
        variant="secondary"
        size="md"
        stretch="auto"
        label={t("planning.export.print")}
        onClick={() => window.print()}
        disabled={isDisabled}
      />
    </>
  );
}
