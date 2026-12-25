/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TAbsence, TAbsencePayload, TAbsenceTime, TPlanningColumn, TSavedAbsence } from "@plane/types";
import { APIService } from "@/services/api.service";

/** When people are not there. */
export class AbsenceService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async list(workspaceSlug: string, range: TPlanningColumn, memberId?: string): Promise<TAbsence[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/absences/`, { params: { ...range, member_id: memberId } })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async create(workspaceSlug: string, data: TAbsencePayload): Promise<TSavedAbsence> {
    return this.post(`/api/workspaces/${workspaceSlug}/absences/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async update(workspaceSlug: string, absenceId: string, data: TAbsenceTime): Promise<TSavedAbsence> {
    return this.patch(`/api/workspaces/${workspaceSlug}/absences/${absenceId}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async remove(workspaceSlug: string, absenceId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/absences/${absenceId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }
}
