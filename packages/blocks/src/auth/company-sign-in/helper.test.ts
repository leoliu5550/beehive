/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getCompanySignInErrorKey } from "./helper";

const INVALID = "auth.company_sign_in.errors.invalid_credentials";

describe("getCompanySignInErrorKey", () => {
  it("shows nothing without an error", () => {
    expect(getCompanySignInErrorKey(undefined)).toBeUndefined();
    expect(getCompanySignInErrorKey(null)).toBeUndefined();
    expect(getCompanySignInErrorKey("")).toBeUndefined();
  });

  it("does not tell an unknown account from a wrong password", () => {
    expect(getCompanySignInErrorKey("5060")).toBe(INVALID);
    expect(getCompanySignInErrorKey("5065")).toBe(INVALID);
  });

  it("explains a closed account, a refused detour and too many attempts", () => {
    expect(getCompanySignInErrorKey("5019")).toBe("auth.company_sign_in.errors.no_access");
    expect(getCompanySignInErrorKey("5195")).toBe("auth.company_sign_in.errors.directory_only");
    expect(getCompanySignInErrorKey("5900")).toBe("auth.company_sign_in.errors.too_many_attempts");
  });

  it("still says that something failed for a code it does not know", () => {
    expect(getCompanySignInErrorKey("9999")).toBe("something_went_wrong_please_try_again");
  });
});
