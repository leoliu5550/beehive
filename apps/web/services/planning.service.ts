/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TBookingAvailability,
  TBookingConfirmation,
  TBookingSchedule,
  TMyWorkItems,
  TPlainDate,
  TPlannedWork,
  TPlannedWorkCheck,
  TPlannedWorkCheckPayload,
  TPlanningOverview,
  TProjectItems,
  TProjectItemsKind,
  TProjectsOverview,
  TResourceBooking,
  TResourceBookingCreatePayload,
  TResourceBookingUpdatePayload,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/** The answer of the server with its status, since a booking that is gone has no code of its own. */
const throwWithStatus = (error: { response?: { data?: unknown; status?: number } } | undefined): never => {
  const data = error?.response?.data;
  if (typeof data === "object" && data !== null) throw { ...data, status: error?.response?.status };
  throw error;
};

export class PlanningService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async getBookings(
    workspaceSlug: string,
    projectId: string,
    from: TPlainDate,
    to: TPlainDate
  ): Promise<TResourceBooking[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/bookings/`, { params: { from, to } })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async createBookings(
    workspaceSlug: string,
    projectId: string,
    data: TResourceBookingCreatePayload
  ): Promise<TResourceBooking[]> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/bookings/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async updateBooking(
    workspaceSlug: string,
    projectId: string,
    bookingId: string,
    data: TResourceBookingUpdatePayload
  ): Promise<TResourceBooking> {
    return this.patch(`/api/workspaces/${workspaceSlug}/projects/${projectId}/bookings/${bookingId}/`, data)
      .then((response) => response?.data)
      .catch(throwWithStatus);
  }

  async deleteBooking(workspaceSlug: string, projectId: string, bookingId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/projects/${projectId}/bookings/${bookingId}/`)
      .then(() => undefined)
      .catch(throwWithStatus);
  }

  /** Takes back that a booking was deleted, which is possible for an hour. */
  async restoreBooking(
    workspaceSlug: string,
    projectId: string,
    bookingId: string,
    confirmation: TBookingConfirmation
  ): Promise<TResourceBooking> {
    return this.post(
      `/api/workspaces/${workspaceSlug}/projects/${projectId}/bookings/${bookingId}/restore/`,
      confirmation
    )
      .then((response) => response?.data)
      .catch(throwWithStatus);
  }

  /** Who in the project has time for a schedule. `exclude` is a booking whose own hours do not count. */
  async getAvailability(
    workspaceSlug: string,
    projectId: string,
    schedule: TBookingSchedule,
    exclude?: string
  ): Promise<TBookingAvailability[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/bookings/availability/`, {
      params: {
        from: schedule.start_date,
        to: schedule.end_date,
        weekdays: schedule.weekdays.join(","),
        hours_per_day: schedule.hours_per_day,
        exclude,
      },
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  /** The work items of a project that take time in the range, and those that lack something for it. */
  async getPlannedWork(
    workspaceSlug: string,
    projectId: string,
    from: TPlainDate,
    to: TPlainDate
  ): Promise<TPlannedWork> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/planned-work/`, { params: { from, to } })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  /** What the hours and dates of a work item would mean for the planning. Saves nothing. */
  async checkPlannedWork(
    workspaceSlug: string,
    projectId: string,
    data: TPlannedWorkCheckPayload
  ): Promise<TPlannedWorkCheck> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/planned-work/check/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async getOverview(
    workspaceSlug: string,
    from: TPlainDate,
    to: TPlainDate,
    projectId?: string
  ): Promise<TPlanningOverview> {
    return this.get(`/api/workspaces/${workspaceSlug}/bookings/overview/`, {
      params: { from, to, project_id: projectId },
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async getProjectsOverview(workspaceSlug: string): Promise<TProjectsOverview> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects-overview/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  /** The work items behind a number of the overview, the first hundred of them. */
  async getProjectItems(workspaceSlug: string, projectId: string, kind: TProjectItemsKind): Promise<TProjectItems> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects-overview/${projectId}/items/`, { params: { kind } })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async getMyWorkItems(workspaceSlug: string): Promise<TMyWorkItems> {
    return this.get(`/api/workspaces/${workspaceSlug}/home/my-items/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }
}
