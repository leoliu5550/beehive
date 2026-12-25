/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { GROUPED_PROFILE_SETTINGS, PROFILE_SETTINGS_CATEGORY } from "@plane/constants";
import { getAvailableProfileSettings, isProfileSettingAvailable } from "./profile-settings";

describe("profile settings", () => {
  it("has every page when Beehive holds the passwords", () => {
    const category = PROFILE_SETTINGS_CATEGORY.YOUR_PROFILE;
    expect(getAvailableProfileSettings(category, { is_ldap_enabled: false })).toEqual(
      GROUPED_PROFILE_SETTINGS[category]
    );
    expect(isProfileSettingAvailable("security", undefined)).toBe(true);
  });

  it("leaves out only the password page when the directory holds them", () => {
    const keys = getAvailableProfileSettings(PROFILE_SETTINGS_CATEGORY.YOUR_PROFILE, { is_ldap_enabled: true }).map(
      (item) => item.key
    );
    expect(keys).toEqual(["general", "preferences", "notifications"]);
    expect(isProfileSettingAvailable("security", { is_ldap_enabled: true })).toBe(false);
  });
});
