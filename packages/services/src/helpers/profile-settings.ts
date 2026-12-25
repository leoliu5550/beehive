/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { GROUPED_PROFILE_SETTINGS } from "@plane/constants";
import type { PROFILE_SETTINGS_CATEGORY } from "@plane/constants";
import type { IInstanceConfig, TProfileSettingsTabs } from "@plane/types";

type TConfig = Pick<IInstanceConfig, "is_ldap_enabled"> | undefined;

/** The security page only changes the password, which people cannot do here when the directory holds it. */
export const isProfileSettingAvailable = (tab: TProfileSettingsTabs, config: TConfig): boolean =>
  tab !== "security" || !config?.is_ldap_enabled;

export const getAvailableProfileSettings = (category: PROFILE_SETTINGS_CATEGORY, config: TConfig) =>
  GROUPED_PROFILE_SETTINGS[category].filter((item) => isProfileSettingAvailable(item.key, config));
