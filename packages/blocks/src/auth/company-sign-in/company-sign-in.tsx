/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { HideOutline, ShowOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { checkEmailValidity } from "@plane/utils";
import { getCompanySignInErrorKey, UNKNOWN_SIGN_IN_ERROR_KEY } from "./helper";

type TCompanySignInProps = {
  /** Where the form posts to; the answer is a redirect. */
  action: string;
  defaultEmail?: string;
  /** The `error_code` that the last attempt brought back. */
  errorCode?: string;
  nextPath?: string;
  requestCSRFToken: () => Promise<{ csrf_token: string }>;
  /** Other ways to sign in, shown above the form. */
  children?: ReactNode;
};

type TFieldErrors = { email?: string; password?: string };

/** The sign-in window when a company directory (LDAP, Active Directory) holds the passwords. */
export function CompanySignIn(props: TCompanySignInProps) {
  const { action, defaultEmail = "", errorCode, nextPath, requestCSRFToken, children } = props;
  // translation
  const { t } = useTranslation();
  // refs
  const csrfRef = useRef<HTMLInputElement>(null);
  // states
  const [errorKey, setErrorKey] = useState(() => getCompanySignInErrorKey(errorCode));
  const [fieldErrors, setFieldErrors] = useState<TFieldErrors>({});
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) return;
    const form = event.currentTarget;

    // Read from the form, not from state: a password manager may fill it in without a change event
    const formData = new FormData(form);
    const email = String(formData.get("email") ?? "").trim();
    const errors: TFieldErrors = {};
    if (!email) errors.email = "auth.common.email.errors.required";
    else if (!checkEmailValidity(email)) errors.email = "auth.common.email.errors.invalid";
    if (!formData.get("password")) errors.password = "auth.common.password.errors.empty";
    setFieldErrors(errors);
    if (errors.email || errors.password) {
      form.querySelector<HTMLInputElement>(`input[name=${errors.email ? "email" : "password"}]`)?.focus();
      return;
    }

    setErrorKey(undefined);
    setIsSubmitting(true);
    try {
      const { csrf_token } = await requestCSRFToken();
      if (!csrf_token || !csrfRef.current) throw new Error("csrf token not found");
      csrfRef.current.value = csrf_token;
      form.submit();
    } catch (error) {
      console.error(error);
      setErrorKey(UNKNOWN_SIGN_IN_ERROR_KEY);
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <h1 className="text-h4-semibold text-primary">{t("auth.company_sign_in.title")}</h1>
      {errorKey && <Banner placement="inline" variant="danger" role="alert" description={t(errorKey)} />}
      {children}
      <form className="flex flex-col gap-4" method="POST" action={action} onSubmit={handleSubmit} noValidate>
        <input ref={csrfRef} type="hidden" name="csrfmiddlewaretoken" />
        {nextPath && <input type="hidden" name="next_path" value={nextPath} />}
        <InputField
          size="xl"
          orientation="vertical"
          label={t("auth.common.email.label")}
          id="email"
          name="email"
          type="email"
          defaultValue={defaultEmail}
          onChange={() => setFieldErrors((prev) => ({ ...prev, email: undefined }))}
          placeholder={t("auth.common.email.placeholder")}
          autoComplete="username"
          // oxlint-disable-next-line jsx-a11y/no-autofocus -- the first field of a page that only signs people in
          autoFocus={!defaultEmail}
          error={fieldErrors.email && t(fieldErrors.email)}
        />
        <InputField
          size="xl"
          orientation="vertical"
          label={t("auth.common.password.label")}
          id="password"
          name="password"
          type={showPassword ? "text" : "password"}
          onChange={() => setFieldErrors((prev) => ({ ...prev, password: undefined }))}
          placeholder={t("auth.common.password.placeholder")}
          autoComplete="current-password"
          // oxlint-disable-next-line jsx-a11y/no-autofocus -- after a failed attempt only the password is left to type
          autoFocus={!!defaultEmail}
          error={fieldErrors.password && t(fieldErrors.password)}
          endIcon={
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              className="grid size-5 shrink-0 place-items-center"
              aria-label={t(
                showPassword ? "aria_labels.auth_forms.hide_password" : "aria_labels.auth_forms.show_password"
              )}
            >
              {showPassword ? (
                <HideOutline className="size-5 text-placeholder" />
              ) : (
                <ShowOutline className="size-5 text-placeholder" />
              )}
            </button>
          }
        />
        <Button
          type="submit"
          variant="primary"
          size="lg"
          stretch="full"
          loading={isSubmitting}
          label={t("auth.company_sign_in.submit")}
        />
        <p className="text-body-xs-regular text-tertiary">{t("auth.company_sign_in.forgot_password")}</p>
      </form>
    </>
  );
}
