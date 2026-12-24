/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Pictures are not bundled here: the app that uses the component gives them their URL. */
declare module "@plane/blocks/assets/*.webp" {
  const url: string;
  export default url;
}

declare module "*?raw" {
  const content: string;
  export default content;
}
