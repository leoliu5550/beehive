/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TAbsenceTime } from "./absence";
import type { TLogoProps } from "./common";
import type { TWantedRole, TWorkItemHours } from "./issues/issue";
import type { TStateGroups } from "./state";
import type { TCalendarDayPayload, TWorkCalendar } from "./work-calendar";

/** A calendar date as `YYYY-MM-DD`. It has no time and no time zone. */
export type TPlainDate = string;

/** ISO weekday: 1 is Monday, 7 is Sunday. */
export type TIsoWeekday = 1 | 2 | 3 | 4 | 5 | 6 | 7;

/** A stretch of days, both included. Planning shows each one as a column. */
export type TPlanningColumn = {
  from: TPlainDate;
  to: TPlainDate;
};

/** What the planning needs to know about the working days, with the special days of the shown range. */
export type TPlanningCalendar = Pick<TWorkCalendar, "daily_hours" | "weekdays"> & { days: TCalendarDayPayload[] };

/** When a booking takes place: on the weekdays between both dates, which are included. */
export type TBookingSchedule = {
  start_date: TPlainDate;
  end_date: TPlainDate;
  weekdays: TIsoWeekday[];
  hours_per_day: number;
};

/**
 * Whether the hours come on top of the working time. Overtime takes place on every chosen weekday, also on days off,
 * and takes nothing from the available hours. Ordinary hours skip days off.
 */
export type TOvertime = { is_overtime: boolean };

/** Planned hours of a person, or of an open position that nobody is assigned to yet. */
export type TResourceBooking = TBookingSchedule &
  TOvertime & {
    id: string;
    project_id: string;
    /** `null` for an open position. */
    member_id: string | null;
    /** The role or purpose. Never empty for an open position. */
    title: string;
    note: string;
    /** In a project the user may not look into: only its dates and hours are known, the texts are empty. */
    is_other?: boolean;
    /** Saved over the daily limit. */
    is_forced: boolean;
    /** `false` when the person left the project, `null` for an open position. */
    is_member_active: boolean | null;
    created_by: string | null;
    /** `null` when `is_other`. */
    created_at: string | null;
    updated_at: string | null;
  };

export type TResourceBookingPayload = TBookingSchedule &
  TOvertime & {
    member_id: string | null;
    title: string;
    note: string;
  };

/** What the user agreed to after a refusal. */
export type TBookingConfirmation = {
  /** Save over the daily limit. Needs the right `bookings.manage`. */
  force?: boolean;
  /** Save although the person is away. */
  accept_absence?: boolean;
};

export type TResourceBookingCreatePayload = TResourceBookingPayload &
  TBookingConfirmation & {
    /** Creates that many open positions. */
    count?: number;
  };

export type TResourceBookingUpdatePayload = Partial<TResourceBookingPayload> & TBookingConfirmation;

/** A day on which a person has less time left than requested. */
export type TBookingConflictDay = {
  date: TPlainDate;
  taken_hours: number;
  free_hours: number;
  requested_hours: number;
  /** Working hours of the day without the time the person is away. */
  available_hours: number;
  absent_hours: number;
  taken_by: {
    project_name: string;
    managers: string[];
    hours: number;
    is_this_project: boolean;
  }[];
};

export type TBookingConflictError = {
  /** `BOOKING_ABSENCE`: there would be enough time if the person were not away. */
  code: "BOOKING_CONFLICT" | "BOOKING_ABSENCE";
  error: string;
  daily_limit: number;
  /** The first days only; `conflict_count` has the number of all. */
  conflicts: TBookingConflictDay[];
  conflict_count: number;
};

/** An ordinary booking none of whose dates is a working day. */
export type TNoWorkingDayError = {
  code: "NO_WORKING_DAY";
  error: string;
  /** The first days only. */
  days_off: { date: TPlainDate; name: string }[];
};

/** What takes the time of a person. Of other projects, only the name and who manages them is known. */
export type TBookingTaken = TBookingSchedule &
  TOvertime & {
    project_name: string;
    managers: string[];
    is_this_project: boolean;
  };

export type TBookingAvailability = {
  member_id: string;
  is_available: boolean;
  daily_limit?: number;
  /** On the requested day with the least time left. */
  free_hours_min: number;
  /** The first days only; `conflict_count` has the number of all. */
  conflicts: TBookingConflictDay[];
  conflict_count: number;
  taken: TBookingTaken[];
  absent: TAbsenceTime[];
  is_system_engineer: boolean;
};

/**
 * A work item that takes time by itself, since it has hours and dates. There is one for each assignee, with their part
 * of the hours, or one without a person when nobody is assigned.
 */
export type TPlannedWorkItem = TBookingSchedule &
  TOvertime & {
    id: string;
    project_id: string;
    sequence_id: number;
    name: string;
    /** `null` when nobody is assigned. */
    member_id: string | null;
    wanted_role: TWantedRole;
    /** All hours of this person, also outside of the range that was asked for. */
    hours: number;
    /** The days after it was completed are free again, so `end_date` can be earlier than the due date. */
    is_completed: boolean;
    /** `false` when the person left the project, `null` when nobody is assigned. */
    is_member_active: boolean | null;
    /** In a project the user may not look into: it has no id, name or number. */
    is_other?: boolean;
  };

/** Why a work item takes no time in the planning, although somebody has begun to plan it. */
export type TUnscheduledReason = "no_hours" | "no_dates" | "days_off";

export type TUnscheduledWorkItem = {
  id: string;
  sequence_id: number;
  name: string;
  assignee_ids: string[];
  wanted_role: TWantedRole;
  estimated_hours: number | null;
  start_date: TPlainDate | null;
  target_date: TPlainDate | null;
  reason: TUnscheduledReason;
};

export type TPlannedWork = {
  /** Those that take time in the range. */
  items: TPlannedWorkItem[];
  /** The first ones only, whatever the range. */
  unscheduled: TUnscheduledWorkItem[];
  unscheduled_total: number;
};

/** The state of a work item that is asked about, saved or not. */
export type TPlannedWorkCheckPayload = Pick<TWorkItemHours, "estimated_hours" | "is_overtime" | "hour_shares"> & {
  /** Its saved hours do not count. */
  issue_id?: string;
  start_date: TPlainDate | null;
  target_date: TPlainDate | null;
  assignee_ids: string[];
};

export type TPlannedWorkPerson = {
  member_id: string;
  hours: number;
  hours_per_day: number;
  is_available: boolean;
  /** The first days only; `conflict_count` has the number of all. */
  conflicts: TBookingConflictDay[];
  conflict_count: number;
};

export type TPlannedWorkCheck = {
  status: "scheduled" | TUnscheduledReason;
  /** On how many days the hours are spread. */
  days: number;
  /** The first days only. Empty unless there is nothing but days off. */
  days_off: { date: TPlainDate; name: string }[];
  /** Empty unless it is scheduled. */
  people: TPlannedWorkPerson[];
};

export type TPlanningProject = {
  id: string;
  name: string;
  identifier: string;
  logo_props: TLogoProps;
  /** Only takes time of the people shown: the user may not look into it. */
  is_other?: boolean;
};

export type TPlanningDay = {
  /** Ordinary hours, like `by_project`. */
  hours: number;
  by_project: Record<string, number>;
  overtime_by_project: Record<string, number>;
};

/** The time of a person on a day that differs from what the calendar says. */
export type TPlanningTime = {
  available_hours: number;
  absent_hours: number;
  overtime_hours: number;
};

export type TPlanningMember = {
  member_id: string;
  /** Effective daily working hours of this member (override or workspace default). */
  daily_hours?: number;
  bookings: TResourceBooking[];
  work_items: TPlannedWorkItem[];
  /** Only the days with planned hours. */
  days: Record<TPlainDate, TPlanningDay>;
  /** Only the days on which the person is away or works overtime. */
  time: Record<TPlainDate, TPlanningTime>;
  /** Ordinary hours. */
  total_hours: number;
  overtime_hours: number;
  /** All available hours. */
  capacity_hours: number;
};

export type TPlanningOverview = {
  /** `joined`: only the projects of the user, and their people. */
  scope: "all" | "joined";
  daily_limit: number;
  calendar: TPlanningCalendar;
  projects: TPlanningProject[];
  members: TPlanningMember[];
  open_positions: TResourceBooking[];
  /** Work items with hours that nobody is assigned to yet. */
  open_work_items: TPlannedWorkItem[];
};

/** The state of a project, in numbers only. */
export type TProjectOverview = TPlanningProject & {
  /** Whether the user is a member of the project, in any role. */
  is_member: boolean;
  /** Whether the user, who is no member, may join by oneself. */
  can_join: boolean;
  /** The project lead, or the project admins when there is none. */
  leads: { id: string; display_name: string; avatar_url: string | null }[];
  /** All work items that are not cancelled. */
  total: number;
  completed: number;
  in_progress: number;
  overdue: number;
  due_this_week: number;
  /** Not done, and nobody is assigned. */
  unassigned: number;
  /** Hours planned for people this week. */
  week_hours: number;
  /** Hours of this week that nobody is assigned to yet. */
  week_open_hours: number;
};

export type TProjectsOverview = {
  today: TPlainDate;
  /** Monday to Sunday. */
  week: { start: TPlainDate; end: TPlainDate };
  projects: TProjectOverview[];
};

/** The numbers of a project that can be opened as a list. */
export type TProjectItemsKind = "overdue" | "due_this_week" | "in_progress" | "unassigned";

/** What everybody who sees the numbers of a project may know about its work items. */
export type TOverviewWorkItem = {
  id: string;
  sequence_id: number;
  name: string;
  target_date: TPlainDate | null;
  /** `null` when the state is gone. */
  state: { name: string; group: TStateGroups; color: string } | null;
  assignees: { id: string; display_name: string; avatar_url: string | null }[];
};

export type TProjectItems = {
  kind: TProjectItemsKind;
  /** The number of all, also when `items` has only the first ones. */
  total: number;
  items: TOverviewWorkItem[];
};

export type TMyWorkItem = TOverviewWorkItem & {
  project: { id: string; name: string; identifier: string; logo_props: TLogoProps };
};

export type TMyWorkItemsGroup = { total: number; items: TMyWorkItem[] };

/** The open work items of the user that are late or due until Sunday. */
export type TMyWorkItems = {
  today: TPlainDate;
  overdue: TMyWorkItemsGroup;
  today_items: TMyWorkItemsGroup;
  this_week: TMyWorkItemsGroup;
};
