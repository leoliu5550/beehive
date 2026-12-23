/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { useTranslation } from "@plane/i18n";
import { parseGitlabDuration } from "@plane/services";
// hooks
import { getGitlabErrorMessage } from "@/hooks/use-gitlab";

const EXAMPLE = "1d 2h 30m";
// i18n-ignore: GitLab's units, the same in every language
const UNITS = "1mo = 4w, 1w = 5d, 1d = 8h";

type Props = {
  name: string;
  label: string;
  hint: string;
  submitLabel: string;
  defaultValue?: string;
  /** Turns the text into seconds. `null` means that it is not valid. */
  parse: (text: string) => number | null;
  /** The form shows the backend's message when this rejects. */
  onSubmit: (seconds: number) => Promise<void>;
  onCancel: () => void;
};

/** An estimate may be left empty, which removes it. */
export const parseEstimate = (text: string) => {
  if (!text.trim()) return 0;
  const seconds = parseGitlabDuration(text);
  return seconds !== null && seconds >= 0 ? seconds : null;
};

/** Time to add may be negative, but not nothing. */
export const parseTimeToAdd = (text: string) => parseGitlabDuration(text) || null;

export function GitlabDurationForm(props: Props) {
  const { name, label, hint, submitLabel, defaultValue = "", parse, onSubmit, onCancel } = props;
  // plane hooks
  const { t } = useTranslation();
  // form info
  const {
    control,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<{ duration: string }>({ defaultValues: { duration: defaultValue } });

  // The form replaces the button that had the focus
  useEffect(() => setFocus("duration"), [setFocus]);

  const submit = async ({ duration }: { duration: string }) => {
    const seconds = parse(duration);
    if (seconds === null) return;
    try {
      await onSubmit(seconds);
    } catch (error) {
      setError("duration", { message: getGitlabErrorMessage(error) ?? t("something_went_wrong_please_try_again") });
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(submit)(e)} className="flex flex-col gap-3 pb-2">
      <Controller
        control={control}
        name="duration"
        rules={{
          validate: (value) => parse(value) !== null || t("issue.gitlab.duration_invalid", { example: EXAMPLE }),
        }}
        render={({ field: { value, onChange, onBlur, ref } }) => (
          <InputField
            ref={ref}
            size="lg"
            orientation="vertical"
            name={name}
            label={label}
            description={UNITS}
            hint={hint}
            placeholder={EXAMPLE}
            autoComplete="off"
            value={value}
            onChange={onChange}
            onBlur={onBlur}
            error={errors.duration?.message}
          />
        )}
      />
      <div className="flex items-center gap-2">
        <Button
          type="submit"
          variant="primary"
          size="sm"
          stretch="auto"
          label={submitLabel}
          loading={isSubmitting}
          disabled={!isDirty}
        />
        <Button
          variant="secondary"
          size="sm"
          stretch="auto"
          label={t("common.cancel")}
          onClick={onCancel}
          disabled={isSubmitting}
        />
      </div>
    </form>
  );
}
