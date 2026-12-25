/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId } from "react";
import { observer } from "mobx-react";
// plane imports
import { CalendarOutline } from "@makeplane/propel/icons";
import { DateSelect } from "@plane/blocks/property-select";
import { toLocalDate, toPlainDate } from "@plane/services";
import type { TPlainDate } from "@plane/types";
// hooks
import { useUserProfile } from "@/hooks/store/user";

type Props = {
  label: string;
  value: TPlainDate;
  onChange: (date: TPlainDate) => void;
  disabled?: boolean;
};

/** Chooses one date, which cannot be empty. */
export const DateField = observer(function DateField(props: Props) {
  const { label, value, onChange, disabled } = props;
  const labelId = useId();
  // store hooks
  const { data: userProfile } = useUserProfile();

  return (
    <div role="group" aria-labelledby={labelId} className="flex min-w-0 flex-col items-start gap-1.5">
      <span id={labelId} className="text-body-sm-medium text-primary">
        {label}
      </span>
      <DateSelect
        variant="select-lg"
        className="w-full"
        icon={<CalendarOutline />}
        placeholder={label}
        value={value ? toLocalDate(value) : null}
        onChange={(date) => date && onChange(toPlainDate(date))}
        weekStartsOn={userProfile?.start_of_the_week}
        disabled={disabled}
      />
    </div>
  );
});
