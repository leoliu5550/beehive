/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TPlainDate } from "./planning";
import type { TClockTime } from "./work-calendar";

/** When somebody is not there: on every day between both dates, which are included. */
export type TAbsenceTime = {
  start_date: TPlainDate;
  end_date: TPlainDate;
  /** Both are `null` for whole days. Otherwise they hold for each day. */
  start_time: TClockTime | null;
  end_time: TClockTime | null;
};

export type TAbsence = TAbsenceTime & {
  id: string;
  member_id: string;
  /** Working hours that fall away. */
  hours: number;
  may_change: boolean;
};

/** `member_id` is oneself unless given. */
export type TAbsencePayload = TAbsenceTime & { member_id?: string };

/** Planned work on a day on which the person is not there. */
export type TAbsenceCollision = {
  date: TPlainDate;
  absent_hours: number;
  project_name: string;
  hours: number;
};

export type TSavedAbsence = TAbsence & { collisions: TAbsenceCollision[] };
