/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { pickLanguage } from "../../src/core/browser-language.js";

const picks = (cases: Record<string, string>) => {
  for (const [tag, language] of Object.entries(cases)) assert.equal(pickLanguage([tag]), language, tag);
};

test("Chinese follows the script, and the region where no script is named", () => {
  picks({ "zh-TW": "zh-TW", "zh-Hant": "zh-TW", "zh-HK": "zh-TW", "zh-MO": "zh-TW", "zh-Hant-HK": "zh-TW" });
  picks({ zh: "zh-CN", "zh-CN": "zh-CN", "zh-Hans": "zh-CN", "zh-SG": "zh-CN", "zh-Hans-HK": "zh-CN" });
});

test("a region without its own translation gets the language", () => {
  picks({ "en-GB": "en", "de-AT": "de", "fr-CA": "fr", pt: "pt-BR", "pt-PT": "pt-BR", tr: "tr-TR", vi: "vi-VN" });
});

test("codes that the app spells differently are found", () => {
  picks({ uk: "ua", "uk-UA": "ua", ka: "ka-ge", "ka-GE": "ka-ge", "PT-br": "pt-BR", zh_TW: "zh-TW" });
});

test("the first language with a translation wins", () => {
  assert.equal(pickLanguage(["sv-SE", "zh-TW", "en-US"]), "zh-TW");
  assert.equal(pickLanguage(["en-US", "zh-TW"]), "en");
});

test("English is left when nothing fits, also for codes that only start alike", () => {
  assert.equal(pickLanguage([]), "en");
  assert.equal(pickLanguage(["sv", "fil", ""]), "en");
});
