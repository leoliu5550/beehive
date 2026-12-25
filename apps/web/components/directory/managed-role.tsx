/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";

type Props = {
  role: string;
  groups: string[] | undefined;
};

/** The role of somebody whom groups of the Active Directory gave it. It is changed there, not here. */
export function DirectoryManagedRole(props: Props) {
  const { role, groups } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <div className="flex w-40 flex-col gap-0.5 whitespace-normal">
      <span className="break-words">{role}</span>
      <span className="text-caption-md-regular break-words text-tertiary">
        {t("workspace_settings.settings.directory.managed_by", {
          groups: (groups ?? []).join(t("workspace_settings.changes.separator")),
        })}
      </span>
    </div>
  );
}
