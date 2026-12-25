/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { getBrowserLanguage } from "./browser-language";
import { initPromise, i18nInstance } from "./instance";
import { LANGUAGE_STORAGE_KEY } from "../constants/language";
import type { TLanguage } from "../types";

export async function setLanguage(lng: TLanguage): Promise<void> {
  await initPromise;
  await i18nInstance.changeLanguage(lng);
  if (typeof window !== "undefined") {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, lng);
    document.documentElement.lang = lng;
  }
}

/** Forgets the stored language and shows the one of the browser, for people who have not chosen any. */
export async function followBrowserLanguage(): Promise<void> {
  if (typeof window === "undefined") return;
  localStorage.removeItem(LANGUAGE_STORAGE_KEY);
  const language = getBrowserLanguage();
  await initPromise;
  await i18nInstance.changeLanguage(language);
  document.documentElement.lang = language;
}
