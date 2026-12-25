/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getTimezoneToSave, isLanguageChosen } from "./account-defaults";

describe("isLanguageChosen", () => {
  it("does not take the default of a new account for a choice", () => {
    expect(isLanguageChosen({ is_onboarded: false, language: "en" })).toBe(false);
    expect(isLanguageChosen({ is_onboarded: false, language: "" })).toBe(false);
  });

  it("respects every other language, and English once the onboarding is finished", () => {
    expect(isLanguageChosen({ is_onboarded: false, language: "zh-TW" })).toBe(true);
    expect(isLanguageChosen({ is_onboarded: true, language: "en" })).toBe(true);
  });
});

describe("getTimezoneToSave", () => {
  it("replaces the default of a new account", () => {
    expect(getTimezoneToSave("UTC", "Asia/Taipei")).toBe("Asia/Taipei");
    expect(getTimezoneToSave(undefined, "Asia/Taipei")).toBe("Asia/Taipei");
  });

  it("keeps a time zone that was chosen", () => {
    expect(getTimezoneToSave("Europe/Berlin", "Asia/Taipei")).toBeUndefined();
  });

  it("saves nothing when the browser knows no other", () => {
    expect(getTimezoneToSave("UTC", "UTC")).toBeUndefined();
    expect(getTimezoneToSave("UTC", undefined)).toBeUndefined();
  });

  it("uses the name that the server knows", () => {
    expect(getTimezoneToSave("UTC", "Asia/Saigon")).toBe("Asia/Ho_Chi_Minh");
  });
});
