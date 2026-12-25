/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { FALLBACK_LANGUAGE, SUPPORTED_LANGUAGES } from "../constants/language";
import type { TLanguage } from "../types";

const LANGUAGES = SUPPORTED_LANGUAGES.map((language) => language.value);

/** Finds the translation for one language tag of a browser, such as `zh-Hant-HK` or `de-AT`. */
function matchLanguage(tag: string): TLanguage | undefined {
  const [base, ...subtags] = tag.toLowerCase().replaceAll("_", "-").split("-");

  if (base === "zh") {
    // A script that is named says more than the region: zh-Hans-HK is simplified
    if (subtags.includes("hans")) return "zh-CN";
    return ["hant", "tw", "hk", "mo"].some((subtag) => subtags.includes(subtag)) ? "zh-TW" : "zh-CN";
  }
  // The app calls Ukrainian "ua"; the language code is "uk"
  if (base === "uk") return "ua";

  const exact = LANGUAGES.find((language) => language.toLowerCase() === [base, ...subtags].join("-"));
  // pt and pt-PT find pt-BR, the only Portuguese there is
  return exact ?? LANGUAGES.find((language) => language.toLowerCase().split("-")[0] === base);
}

/** The first language a person set in their browser that we have a translation for, else English. */
export function pickLanguage(browserLanguages: readonly string[]): TLanguage {
  for (const tag of browserLanguages) {
    const language = matchLanguage(tag);
    if (language) return language;
  }
  return FALLBACK_LANGUAGE;
}

export function getBrowserLanguage(): TLanguage {
  // Node.js has a navigator too, but there the language is that of the server
  if (typeof window === "undefined") return FALLBACK_LANGUAGE;
  return pickLanguage(navigator.languages ?? [navigator.language]);
}
