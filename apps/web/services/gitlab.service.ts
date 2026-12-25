/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TGitlabConnection,
  TGitlabConnectionPayload,
  TGitlabLabel,
  TGitlabProjectSync,
  TGitlabProjectSyncPayload,
  TGitlabSource,
  TGitlabSourceType,
  TGitlabStateLabel,
  TGitlabStateLabelChoice,
  TGitlabWorkItem,
  TGitlabWorkItemPayload,
  TGitlabWorkItemSync,
} from "@plane/types";
import { APIService } from "@/services/api.service";

export class GitlabService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async getConnection(workspaceSlug: string, projectId: string): Promise<TGitlabConnection | null> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab/connection/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async createConnection(
    workspaceSlug: string,
    projectId: string,
    data: TGitlabConnectionPayload
  ): Promise<TGitlabConnection> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab/connection/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async updateConnection(
    workspaceSlug: string,
    projectId: string,
    data: Partial<TGitlabConnectionPayload>
  ): Promise<TGitlabConnection> {
    return this.patch(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab/connection/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async deleteConnection(workspaceSlug: string, projectId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab/connection/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async searchSources(
    workspaceSlug: string,
    projectId: string,
    type: TGitlabSourceType,
    search: string
  ): Promise<TGitlabSource[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab/sources/`, {
      params: { type, search },
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async getGroupProjects(workspaceSlug: string, projectId: string, groupId: number): Promise<TGitlabSource[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab/groups/${groupId}/projects/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async getProjectSync(workspaceSlug: string, projectId: string): Promise<TGitlabProjectSync | null> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab-sync/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async saveProjectSync(
    workspaceSlug: string,
    projectId: string,
    data: TGitlabProjectSyncPayload
  ): Promise<TGitlabProjectSync> {
    return this.put(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab-sync/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  /** Changes nothing else about the sync, and does not ask GitLab. */
  async updateNewItemsDefault(
    workspaceSlug: string,
    projectId: string,
    syncNewItemsByDefault: boolean
  ): Promise<TGitlabProjectSync> {
    return this.patch(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab-sync/`, {
      sync_new_items_by_default: syncNewItemsByDefault,
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async stopProjectSync(workspaceSlug: string, projectId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab-sync/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async runProjectSync(workspaceSlug: string, projectId: string): Promise<void> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab-sync/run/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async searchLabels(workspaceSlug: string, projectId: string, search: string): Promise<TGitlabLabel[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab-sync/labels/`, {
      params: { search },
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async getStateLabels(workspaceSlug: string, projectId: string): Promise<TGitlabStateLabel[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab-sync/states/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async updateStateLabels(
    workspaceSlug: string,
    projectId: string,
    states: TGitlabStateLabelChoice[]
  ): Promise<TGitlabStateLabel[]> {
    return this.patch(`/api/workspaces/${workspaceSlug}/projects/${projectId}/gitlab-sync/states/`, { states })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async getWorkItemSync(
    workspaceSlug: string,
    projectId: string,
    issueId: string
  ): Promise<TGitlabWorkItemSync | null> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/gitlab/sync/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async updateWorkItemSync(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    enabled: boolean
  ): Promise<TGitlabWorkItemSync> {
    return this.put(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/gitlab/sync/`, {
      enabled,
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async getWorkItem(workspaceSlug: string, projectId: string, issueId: string): Promise<TGitlabWorkItem | null> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/gitlab/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }

  async updateWorkItem(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    data: TGitlabWorkItemPayload
  ): Promise<TGitlabWorkItem> {
    return this.patch(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/gitlab/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data || error;
      });
  }
}
