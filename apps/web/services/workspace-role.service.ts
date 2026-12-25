/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TWorkspaceChangesPage, TWorkspaceChangeTopic, TWorkspaceRole, TWorkspaceRolePayload } from "@plane/types";
import { APIService } from "@/services/api.service";

export class WorkspaceRoleService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async list(workspaceSlug: string): Promise<TWorkspaceRole[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/roles/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async create(workspaceSlug: string, data: TWorkspaceRolePayload): Promise<TWorkspaceRole> {
    return this.post(`/api/workspaces/${workspaceSlug}/roles/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async update(workspaceSlug: string, roleId: string, data: TWorkspaceRolePayload): Promise<TWorkspaceRole> {
    return this.patch(`/api/workspaces/${workspaceSlug}/roles/${roleId}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async remove(workspaceSlug: string, roleId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/roles/${roleId}/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async listChanges(
    workspaceSlug: string,
    topic: TWorkspaceChangeTopic,
    projectId: string | undefined,
    cursor: string | undefined
  ): Promise<TWorkspaceChangesPage> {
    return this.get(`/api/workspaces/${workspaceSlug}/changes/`, {
      params: { kind: topic, project: projectId, cursor },
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }
}
