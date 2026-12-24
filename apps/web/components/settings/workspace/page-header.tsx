/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { WORKSPACE_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TWorkspaceSettingsTabs } from "@plane/types";
// components
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { SettingsPageHeader } from "@/components/settings/page-header";
// local imports
import { WORKSPACE_SETTINGS_ICONS } from "./sidebar/item-icon";

type Props = {
  setting: TWorkspaceSettingsTabs;
};

export function WorkspaceSettingsPageHeader(props: Props) {
  const { setting } = props;
  // translation
  const { t } = useTranslation();
  // derived values
  const Icon = WORKSPACE_SETTINGS_ICONS[setting];

  return (
    <SettingsPageHeader
      leftItem={
        <div className="flex items-center gap-2">
          <Breadcrumbs>
            <Breadcrumbs.Item
              component={
                <BreadcrumbLink
                  label={t(WORKSPACE_SETTINGS[setting].i18n_label)}
                  icon={<Icon className="size-4 text-tertiary" />}
                />
              }
            />
          </Breadcrumbs>
        </div>
      }
    />
  );
}
