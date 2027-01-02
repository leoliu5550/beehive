/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * Whether a keydown belongs to an input method (Chinese, Japanese, Korean), such as the Enter that picks a word.
 * Safari ends the composition before this event, so there only the key code 229 tells.
 */
export const isImeKeyEvent = (event: Pick<KeyboardEvent, "isComposing" | "keyCode">): boolean =>
  event.isComposing || event.keyCode === 229;
