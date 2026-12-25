/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { DIRECTORY_SIGN_IN_ONLY_ERROR_CODE, EAuthErrorCodes } from "@plane/constants";

const ERROR_KEYS: Record<string, string> = {
  // These three come only after the directory accepted the password, so they give nothing away
  [EAuthErrorCodes.SIGNUP_DISABLED]: "auth.company_sign_in.errors.no_access",
  [EAuthErrorCodes.BOT_USER_LOGIN_FORBIDDEN]: "auth.company_sign_in.errors.no_access",
  [EAuthErrorCodes.USER_ACCOUNT_DEACTIVATED]: "auth.company_sign_in.errors.no_access",
  // One text for all of these: it must not tell whether the account exists
  [EAuthErrorCodes.INVALID_EMAIL]: "auth.company_sign_in.errors.invalid_credentials",
  [EAuthErrorCodes.INVALID_PASSWORD]: "auth.company_sign_in.errors.invalid_credentials",
  [EAuthErrorCodes.USER_DOES_NOT_EXIST]: "auth.company_sign_in.errors.invalid_credentials",
  [EAuthErrorCodes.AUTHENTICATION_FAILED_SIGN_IN]: "auth.company_sign_in.errors.invalid_credentials",
  [EAuthErrorCodes.REQUIRED_EMAIL_PASSWORD_SIGN_IN]: "auth.company_sign_in.errors.invalid_credentials",
  [EAuthErrorCodes.INVALID_EMAIL_SIGN_IN]: "auth.company_sign_in.errors.invalid_credentials",
  [DIRECTORY_SIGN_IN_ONLY_ERROR_CODE]: "auth.company_sign_in.errors.directory_only",
  [EAuthErrorCodes.RATE_LIMIT_EXCEEDED]: "auth.company_sign_in.errors.too_many_attempts",
};

export const UNKNOWN_SIGN_IN_ERROR_KEY = "something_went_wrong_please_try_again";

/** The translation key for the `error_code` that a failed sign-in brings back in the address. */
export function getCompanySignInErrorKey(errorCode: string | null | undefined): string | undefined {
  if (!errorCode) return undefined;
  return ERROR_KEYS[errorCode] ?? UNKNOWN_SIGN_IN_ERROR_KEY;
}
