/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";

// i18n-ignore: sample of a file, whose first line and kinds must be written like this
const CSV_EXAMPLE = `date,name,kind
2027-01-01,New Year,off
2027-02-20,Make-up day,working`;

/** Which files can be imported. */
export function CalendarImportHelp() {
  // plane hooks
  const { t } = useTranslation();

  return (
    <section className="flex flex-col gap-3 rounded-lg border border-subtle p-4 text-body-sm-regular text-secondary">
      <h4 className="text-body-sm-semibold text-primary">{t("calendar.import.help.title")}</h4>
      <ul className="flex list-disc flex-col gap-2 pl-5">
        <li>{t("calendar.import.help.ics")}</li>
        <li>
          {t("calendar.import.help.csv")}
          <pre className="mt-2 overflow-x-auto rounded-md bg-layer-1 p-3 text-caption-md-regular" tabIndex={0}>
            {CSV_EXAMPLE}
          </pre>
        </li>
        <li>{t("calendar.import.help.taiwan")}</li>
      </ul>
      <p>{t("calendar.import.help.limits")}</p>
    </section>
  );
}
