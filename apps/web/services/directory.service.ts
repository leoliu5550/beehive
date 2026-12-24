/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type {
  TDirectoryGroupLite,
  TDirectoryMapping,
  TDirectoryMappingPayload,
  TDirectoryPreview,
  TDirectoryProjectRole,
  TDirectoryRole,
  TDirectoryStatus,
  TLogoProps,
} from "@plane/types";
import { APIService } from "@/services/api.service";

type TProjectDirectory = {
  mappings: TDirectoryMapping<TDirectoryProjectRole>[];
  /** For those who are not in the project, and so do not know it from the list of projects. */
  project?: { id: string; name: string; logo_props: TLogoProps };
};

/** The groups of the Active Directory, and the roles that they give. */
export class DirectoryService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async retrieve(workspaceSlug: string): Promise<TDirectoryStatus> {
    return this.get(`/api/workspaces/${workspaceSlug}/directory/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async update(
    workspaceSlug: string,
    data: { enabled: boolean; mappings?: TDirectoryMappingPayload<TDirectoryRole>[] }
  ): Promise<TDirectoryStatus> {
    return this.put(`/api/workspaces/${workspaceSlug}/directory/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async preview(
    workspaceSlug: string,
    mappings: TDirectoryMappingPayload<TDirectoryRole>[]
  ): Promise<TDirectoryPreview> {
    return this.post(`/api/workspaces/${workspaceSlug}/directory/preview/`, { mappings })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async sync(workspaceSlug: string): Promise<void> {
    return this.post(`/api/workspaces/${workspaceSlug}/directory/sync/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async searchGroups(workspaceSlug: string, search: string): Promise<TDirectoryGroupLite[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/directory/groups/`, { params: { search } })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async retrieveProject(workspaceSlug: string, projectId: string): Promise<TProjectDirectory> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/directory/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async updateProject(
    workspaceSlug: string,
    projectId: string,
    mappings: TDirectoryMappingPayload<TDirectoryProjectRole>[]
  ): Promise<TProjectDirectory> {
    return this.put(`/api/workspaces/${workspaceSlug}/projects/${projectId}/directory/`, { mappings })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }
}
