/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Controller, useForm } from "react-hook-form";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TGitlabConnection, TGitlabConnectionPayload } from "@plane/types";
// hooks
import { getGitlabErrorMessage, gitlabService } from "@/hooks/use-gitlab";

const URL_PLACEHOLDER = "https://gitlab.example.com";

/** The URL as the backend stores it. */
const normalizeUrl = (value: string) => value.trim().replace(/\/+$/, "");

const isHttpUrl = (value: string) => /^https?:\/\//i.test(value) && URL.canParse(value);

type Props = {
  workspaceSlug: string;
  projectId: string;
  /** The current connection when editing it. Its token is never available here. */
  connection: TGitlabConnection | null;
  onSaved: (connection: TGitlabConnection) => void;
  onCancel?: () => void;
  cancelLabel?: string;
};

export function GitlabConnectionForm(props: Props) {
  const { workspaceSlug, projectId, connection, onSaved, onCancel, cancelLabel } = props;
  // plane hooks
  const { t } = useTranslation();
  // form info
  const {
    control,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<TGitlabConnectionPayload>({ defaultValues: { url: connection?.url ?? "", token: "" } });
  // derived values
  const isNewUrl = (url: string) => normalizeUrl(url) !== normalizeUrl(connection?.url ?? "");
  const isUrlChanged = isNewUrl(watch("url"));
  const hasChanges = isUrlChanged || Boolean(watch("token").trim());

  // The backend never sends the stored token to another URL, so a new URL needs the token again
  const validateToken = (token: string, { url }: TGitlabConnectionPayload) => {
    if (token.trim()) return true;
    if (!connection) return t("project_settings.gitlab.connection.token_required");
    return !isNewUrl(url) || t("project_settings.gitlab.connection.token_required_for_url");
  };

  const getTokenHint = () => {
    if (!connection) return undefined;
    return isUrlChanged
      ? t("project_settings.gitlab.connection.token_required_for_url")
      : t("project_settings.gitlab.connection.token_keep");
  };

  const onSubmit = async (formData: TGitlabConnectionPayload) => {
    const url = normalizeUrl(formData.url);
    const token = formData.token.trim();
    try {
      const saved = connection
        ? await gitlabService.updateConnection(workspaceSlug, projectId, {
            ...(isNewUrl(url) && { url }),
            ...(token && { token }),
          })
        : await gitlabService.createConnection(workspaceSlug, projectId, { url, token });
      setToast({
        type: "success",
        title: connection
          ? t("project_settings.gitlab.connection.toast.updated")
          : t("project_settings.gitlab.connection.toast.connected"),
      });
      onSaved(saved);
    } catch (error) {
      setToast({
        type: "error",
        title: t("project_settings.gitlab.connection.toast.save_error"),
        message: getGitlabErrorMessage(error) ?? t("something_went_wrong_please_try_again"),
      });
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(onSubmit)(e)} className="flex flex-col gap-5">
      <Controller
        control={control}
        name="url"
        rules={{
          validate: (value) => isHttpUrl(value.trim()) || t("project_settings.gitlab.connection.url_invalid"),
          deps: ["token"],
        }}
        render={({ field: { value, onChange, onBlur, ref } }) => (
          <InputField
            ref={ref}
            size="lg"
            orientation="vertical"
            name="gitlab-url"
            inputMode="url"
            label={t("project_settings.gitlab.connection.url_label")}
            placeholder={URL_PLACEHOLDER}
            required
            value={value}
            onChange={onChange}
            onBlur={onBlur}
            error={errors.url?.message}
          />
        )}
      />
      <Controller
        control={control}
        name="token"
        rules={{ validate: validateToken }}
        render={({ field: { value, onChange, onBlur, ref } }) => (
          <InputField
            ref={ref}
            size="lg"
            orientation="vertical"
            name="gitlab-token"
            type="password"
            autoComplete="new-password"
            label={t("project_settings.gitlab.connection.token_label")}
            description={t("project_settings.gitlab.connection.token_description")}
            hint={getTokenHint()}
            required={!connection || isUrlChanged}
            value={value}
            onChange={onChange}
            onBlur={onBlur}
            error={errors.token?.message}
          />
        )}
      />
      <div className="flex items-center gap-2">
        <Button
          type="submit"
          variant="primary"
          size="md"
          stretch="auto"
          label={connection ? t("save_changes") : t("project_settings.gitlab.connection.connect")}
          loading={isSubmitting}
          disabled={!hasChanges}
        />
        {onCancel && (
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label={cancelLabel ?? t("common.cancel")}
            onClick={onCancel}
            disabled={isSubmitting}
          />
        )}
      </div>
    </form>
  );
}
