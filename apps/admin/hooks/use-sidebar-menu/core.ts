/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import {
  AiStarFourOutline,
  ImageOutline,
  LockOutline,
  MailOutline,
  SettingsOutline,
  WorkspaceOutline,
} from "@makeplane/propel/icons";
// types
import type { TSidebarMenuItem } from "./types";

export type TCoreSidebarMenuKey = "general" | "email" | "workspace" | "authentication" | "ai" | "image";

export const coreSidebarMenuLinks: Record<TCoreSidebarMenuKey, TSidebarMenuItem> = {
  general: {
    Icon: SettingsOutline,
    i18n_name: "common.general",
    i18n_description: "instance.admin.menu.general_description",
    href: `/general/`,
  },
  email: {
    Icon: MailOutline,
    i18n_name: "email",
    i18n_description: "instance.admin.menu.email_description",
    href: `/email/`,
  },
  workspace: {
    Icon: WorkspaceOutline,
    i18n_name: "instance.admin.menu.workspaces",
    i18n_description: "instance.admin.menu.workspaces_description",
    href: `/workspace/`,
  },
  authentication: {
    Icon: LockOutline,
    i18n_name: "instance.admin.menu.authentication",
    i18n_description: "instance.admin.menu.authentication_description",
    href: `/authentication/`,
  },
  ai: {
    Icon: AiStarFourOutline,
    i18n_name: "instance.admin.menu.ai",
    i18n_description: "instance.admin.menu.ai_description",
    href: `/ai/`,
  },
  image: {
    Icon: ImageOutline,
    i18n_name: "instance.admin.menu.images",
    i18n_description: "instance.admin.menu.images_description",
    href: `/image/`,
  },
};
