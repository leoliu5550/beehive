/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TUserProfile } from "@plane/types";

/** What the server gives every new account, whoever it belongs to. */
const DEFAULT_LANGUAGE = "en";
const DEFAULT_TIMEZONE = "UTC";

/**
 * Whether the language of a profile was chosen. Before the onboarding is finished, English is only
 * the default of the server.
 */
export const isLanguageChosen = (profile: Pick<TUserProfile, "is_onboarded" | "language">): boolean =>
  !!profile.is_onboarded || (!!profile.language && profile.language !== DEFAULT_LANGUAGE);

/** Old names that browsers still report, and that the server does not accept. */
const RENAMED_TIMEZONES: Record<string, string> = {
  "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
  "America/Indianapolis": "America/Indiana/Indianapolis",
  "Asia/Calcutta": "Asia/Kolkata",
  "Asia/Katmandu": "Asia/Kathmandu",
  "Asia/Rangoon": "Asia/Yangon",
  "Asia/Saigon": "Asia/Ho_Chi_Minh",
  "Atlantic/Faeroe": "Atlantic/Faroe",
  "Europe/Kiev": "Europe/Kyiv",
};

/** The time zone of the browser to save for a new account, or `undefined` when there is nothing to save. */
export const getTimezoneToSave = (
  savedTimezone: string | undefined,
  browserTimezone: string | undefined
): string | undefined => {
  if (savedTimezone && savedTimezone !== DEFAULT_TIMEZONE) return undefined;
  if (!browserTimezone || browserTimezone === DEFAULT_TIMEZONE) return undefined;
  return RENAMED_TIMEZONES[browserTimezone] ?? browserTimezone;
};
