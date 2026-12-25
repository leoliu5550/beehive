/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { SelectField } from "@makeplane/propel/components/select-field";
import { getClockTimeOptions } from "@plane/services";
import type { TClockTime } from "@plane/types";

type Props = {
  label: string;
  value: TClockTime;
  onChange: (time: TClockTime) => void;
  error?: string;
  disabled?: boolean;
};

/** Chooses a time in steps of half an hour. */
export function TimeField(props: Props) {
  const { label, value, onChange, error, disabled } = props;

  return (
    <SelectField<TClockTime>
      label={label}
      size="lg"
      // otherwise it is at least 18rem wide, which is more than half of a dialog or of a phone
      width="fit"
      options={getClockTimeOptions(value).map((time) => ({ value: time, label: time }))}
      value={value}
      onValueChange={(time) => {
        if (time !== null) onChange(time);
      }}
      error={error}
      disabled={disabled}
    />
  );
}
