/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TDirectorySkippedPerson } from "@plane/types";

type Props = { skipped: TDirectorySkippedPerson[] };

/** Who is in a group but gets no access, and why. */
export function DirectorySkippedList(props: Props) {
  const { skipped } = props;
  // plane hooks
  const { t } = useTranslation();

  if (skipped.length === 0) return null;
  return (
    <section className="flex flex-col gap-2">
      <h4 className="text-body-sm-semibold text-primary">
        {`${t("workspace_settings.settings.directory.skipped.title")} (${skipped.length})`}
      </h4>
      <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
        {skipped.map(({ name, reason }) => (
          <li key={`${name} ${reason}`} className="flex flex-col gap-0.5 px-3 py-2">
            <p className="text-body-sm-regular break-words text-primary">{name}</p>
            <p className="text-body-xs-regular text-secondary">
              {t(`workspace_settings.settings.directory.skipped.${reason}`)}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
