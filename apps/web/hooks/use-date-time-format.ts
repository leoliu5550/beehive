/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";

/** Shows a point in time, such as `2026-03-04T05:06:07Z`, in the language of the user. */
export const useDateTimeFormat = (): ((time: string) => string) => {
  const { currentLocale } = useTranslation();

  return useMemo(() => {
    const format = new Intl.DateTimeFormat(currentLocale === "ua" ? "uk" : currentLocale, {
      dateStyle: "medium",
      timeStyle: "short",
    });
    return (time) => format.format(new Date(time));
  }, [currentLocale]);
};
