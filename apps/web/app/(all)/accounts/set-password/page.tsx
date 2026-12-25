/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { SourceCodeTextLink } from "@plane/blocks/common";
import { EAuthModes } from "@plane/constants";
// components
import { SetPasswordForm } from "@/components/account/auth-forms/set-password";
import { AuthHeader } from "@/components/auth-screens/header";
// helpers
import { EPageTypes } from "@/helpers/authentication.helper";
// layouts
import DefaultLayout from "@/layouts/default-layout";
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";
import { LocalPasswordWrapper } from "@/lib/wrappers/local-password-wrapper";

function SetPasswordPage() {
  return (
    <DefaultLayout>
      <LocalPasswordWrapper>
        <AuthenticationWrapper pageType={EPageTypes.SET_PASSWORD}>
          <div className="relative z-10 flex h-screen w-screen flex-col items-center overflow-hidden overflow-y-auto px-8 pt-6 pb-10">
            <AuthHeader type={EAuthModes.SIGN_IN} />
            <SetPasswordForm />
            <SourceCodeTextLink />
          </div>
        </AuthenticationWrapper>
      </LocalPasswordWrapper>
    </DefaultLayout>
  );
}

export default SetPasswordPage;
