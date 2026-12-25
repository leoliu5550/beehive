/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { IUser } from "@plane/types";
// hooks
import { useCurrentTime } from "@/hooks/use-current-time";

const GREETING_KEYS = {
  morning: "good_morning",
  afternoon: "good_afternoon",
  evening: "good_evening",
};

export interface IUserGreetingsView {
  user: IUser;
}

export function UserGreetingsView(props: IUserGreetingsView) {
  const { user } = props;
  // current time hook
  const { currentTime } = useCurrentTime();
  // store hooks
  const { t, currentLocale } = useTranslation();

  const formatter = useMemo(
    () =>
      // the app calls Ukrainian "ua", which is not a language code
      new Intl.DateTimeFormat(currentLocale === "ua" ? "uk" : currentLocale, {
        weekday: "long",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
      }),
    [currentLocale]
  );

  const hour = currentTime.getHours();
  const greeting = hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening";

  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(" ");

  return (
    <div className="my-6 flex flex-col items-center">
      <h2 className="text-center text-h4-semibold">
        {t(GREETING_KEYS[greeting], { name: fullName || user?.display_name })}
      </h2>
      <h5 className="flex items-center gap-2 font-medium text-placeholder">
        <div>{greeting === "morning" ? "🌤️" : greeting === "afternoon" ? "🌥️" : "🌙️"}</div>
        <div>{formatter.format(currentTime)}</div>
      </h5>
    </div>
  );
}
