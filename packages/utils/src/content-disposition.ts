/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * @description read the filename from a Content-Disposition header: filename*, which can hold any character, or filename
 * @param {string | undefined} disposition
 * @returns {string | undefined} the filename, if there is one
 */
export const getFilenameFromContentDisposition = (disposition: string | undefined): string | undefined => {
  const encoded = disposition?.match(/filename\*\s*=\s*utf-8'[^']*'([^;\s]+)/i)?.[1];
  if (encoded) {
    try {
      return decodeURIComponent(encoded);
    } catch {
      // Not valid UTF-8: use the plain one
    }
  }
  const quoted = disposition?.match(/filename\s*=\s*"((?:[^"\\]|\\.)+)"/i)?.[1];
  return quoted?.replace(/\\(.)/g, "$1") ?? disposition?.match(/filename\s*=\s*([^";\s]+)/i)?.[1];
};
