/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type {
  TCalendarDay,
  TCalendarDayPayload,
  TCalendarImport,
  TPlanningColumn,
  TWorkCalendar,
  TWorkingTime,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/** The working time of the workspace, its holidays and the special days that are worked. */
export class WorkCalendarService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  /** Without a range, all special days. */
  async retrieve(workspaceSlug: string, range?: TPlanningColumn): Promise<TWorkCalendar> {
    return this.get(`/api/workspaces/${workspaceSlug}/calendar/`, { params: { ...range } })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async update(workspaceSlug: string, data: TWorkingTime): Promise<Omit<TWorkCalendar, "days">> {
    return this.patch(`/api/workspaces/${workspaceSlug}/calendar/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  /** Replaces what is already there for the date. */
  async addDay(workspaceSlug: string, data: TCalendarDayPayload): Promise<TCalendarDay> {
    return this.post(`/api/workspaces/${workspaceSlug}/calendar/days/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async removeDay(workspaceSlug: string, dayId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/calendar/days/${dayId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  /** Reads a file. Nothing is saved while `isDryRun`. */
  async importDays(workspaceSlug: string, file: File, isDryRun: boolean): Promise<TCalendarImport> {
    const data = new FormData();
    data.append("file", file);
    data.append("dry_run", String(isDryRun));
    return this.post(`/api/workspaces/${workspaceSlug}/calendar/import/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }
}
