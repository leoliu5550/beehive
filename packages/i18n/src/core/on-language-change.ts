/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { i18nInstance } from "./instance";
import type { TLanguage } from "../types";

/** Tells the current language at once, if there is one yet, and each new one before components show it. */
export function onLanguageChange(listener: (language: TLanguage) => void): void {
  if (i18nInstance.language) listener(i18nInstance.language as TLanguage);
  i18nInstance.on("languageChanged", (language) => listener(language as TLanguage));
}
