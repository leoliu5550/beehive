/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const API_BASE_URL = process.env.VITE_API_BASE_URL || "";
export const API_BASE_PATH = process.env.VITE_API_BASE_PATH || "";
export const API_URL = encodeURI(`${API_BASE_URL}${API_BASE_PATH}`);
// God Mode Admin App Base Url
export const ADMIN_BASE_URL = process.env.VITE_ADMIN_BASE_URL || "";
export const ADMIN_BASE_PATH = process.env.VITE_ADMIN_BASE_PATH || "";
export const GOD_MODE_URL = encodeURI(`${ADMIN_BASE_URL}${ADMIN_BASE_PATH}`);
// Publish App Base Url
export const SPACE_BASE_URL = process.env.VITE_SPACE_BASE_URL || "";
export const SPACE_BASE_PATH = process.env.VITE_SPACE_BASE_PATH || "";
export const SITES_URL = encodeURI(`${SPACE_BASE_URL}${SPACE_BASE_PATH}`);
// Live App Base Url
export const LIVE_BASE_URL = process.env.VITE_LIVE_BASE_URL || "";
export const LIVE_BASE_PATH = process.env.VITE_LIVE_BASE_PATH || "";
export const LIVE_URL = encodeURI(`${LIVE_BASE_URL}${LIVE_BASE_PATH}`);
// Web App Base Url
export const WEB_BASE_URL = process.env.VITE_WEB_BASE_URL || "";
export const WEB_BASE_PATH = process.env.VITE_WEB_BASE_PATH || "";
export const WEB_URL = encodeURI(`${WEB_BASE_URL}${WEB_BASE_PATH}`);
/**
 * Repository with the source of the version that is running. The AGPL (section 13) asks to offer it to
 * everyone who uses the app over a network: whoever deploys a further modified version sets
 * VITE_SOURCE_CODE_URL at build time.
 */
export const SOURCE_CODE_URL = (process.env.VITE_SOURCE_CODE_URL || "https://github.com/leoliu5550/beehive").replace(
  /\/+$/,
  ""
);
// What changed in Beehive, version by version
export const RELEASE_NOTES_URL = `${SOURCE_CODE_URL}/blob/HEAD/CHANGELOG.md`;
export const REPORT_BUG_URL = `${SOURCE_CODE_URL}/issues`;
// product website url
export const WEBSITE_URL = process.env.VITE_WEBSITE_URL || SOURCE_CODE_URL;
// support email of whoever runs this instance; when empty, messages name the administrator instead
export const SUPPORT_EMAIL = process.env.VITE_SUPPORT_EMAIL || "";
// marketing links
export const MARKETING_PRICING_PAGE_LINK = "https://plane.so/pricing";
export const MARKETING_CONTACT_US_PAGE_LINK = "https://plane.so/contact";
export const MARKETING_PLANE_ONE_PAGE_LINK = "https://plane.so/one";
