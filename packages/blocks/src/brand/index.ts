/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Kept apart from `icons`: the logo imports pictures, which only a bundler can load, and the live server
// loads `icons` in plain Node.
export { BeehiveLoader } from "./beehive-loader";
export type { BeehiveLoaderProps } from "./beehive-loader";
export { BeehiveLogo } from "./beehive-logo";
export type { BeehiveLogoProps } from "./beehive-logo";
