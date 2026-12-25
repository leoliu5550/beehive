/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CompanySignIn } from "./company-sign-in";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

const requestCSRFToken = vi.fn(async () => ({ csrf_token: "token" }));
const submit = vi.fn();

const renderForm = (props: Partial<Parameters<typeof CompanySignIn>[0]> = {}) =>
  render(<CompanySignIn action="/auth/sign-in/" requestCSRFToken={requestCSRFToken} {...props} />);

const emailInput = () => screen.getByLabelText<HTMLInputElement>("auth.common.email.label");
const passwordInput = () => screen.getByLabelText<HTMLInputElement>("auth.common.password.label");

describe("CompanySignIn", () => {
  beforeEach(() => {
    // jsdom does not navigate; keep what the browser would have posted
    vi.spyOn(HTMLFormElement.prototype, "submit").mockImplementation(function (this: HTMLFormElement) {
      submit(this.getAttribute("action"), Object.fromEntries(new FormData(this)));
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    submit.mockClear();
    requestCSRFToken.mockClear();
  });

  it("posts email, password, next path and token when Enter is pressed", async () => {
    const user = userEvent.setup();
    renderForm({ nextPath: "/workspace-invitations?slug=bees&token=1" });

    await user.type(emailInput(), "bee@company.com");
    await user.type(passwordInput(), "honey{Enter}");

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit).toHaveBeenCalledWith("/auth/sign-in/", {
      csrfmiddlewaretoken: "token",
      next_path: "/workspace-invitations?slug=bees&token=1",
      email: "bee@company.com",
      password: "honey",
    });
  });

  it("can be filled in by a password manager", () => {
    renderForm();
    expect(emailInput().autocomplete).toBe("username");
    expect(passwordInput().autocomplete).toBe("current-password");
  });

  it("keeps the email after a failed attempt and says what to do", () => {
    renderForm({ defaultEmail: "bee@company.com", errorCode: "5065" });
    expect(emailInput().value).toBe("bee@company.com");
    expect(document.activeElement).toBe(passwordInput());
    expect(screen.getByRole("alert").textContent).toContain("auth.company_sign_in.errors.invalid_credentials");
  });

  it("asks for what is missing instead of posting", async () => {
    const user = userEvent.setup();
    renderForm();
    await user.click(screen.getByRole("button", { name: "auth.company_sign_in.submit" }));
    expect(screen.getByText("auth.common.email.errors.required")).toBeTruthy();
    expect(screen.getByText("auth.common.password.errors.empty")).toBeTruthy();
    expect(requestCSRFToken).not.toHaveBeenCalled();
  });

  it("shows and hides the password", async () => {
    const user = userEvent.setup();
    renderForm();
    await user.click(screen.getByRole("button", { name: "aria_labels.auth_forms.show_password" }));
    expect(passwordInput().type).toBe("text");
    await user.click(screen.getByRole("button", { name: "aria_labels.auth_forms.hide_password" }));
    expect(passwordInput().type).toBe("password");
  });

  it("lets people try again when the server does not answer", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    requestCSRFToken.mockRejectedValueOnce(new Error("offline"));
    const user = userEvent.setup();
    renderForm({ defaultEmail: "bee@company.com" });

    await user.type(passwordInput(), "honey{Enter}");
    expect((await screen.findByRole("alert")).textContent).toContain("something_went_wrong_please_try_again");
    expect(submit).not.toHaveBeenCalled();

    await user.type(passwordInput(), "{Enter}");
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
  });
});
