/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Transaction } from "@tiptap/pm/state";
// constants
import { CORE_EDITOR_META } from "@/constants/meta";

/**
 * Marks a change the editor makes to a document on its own, such as adding the ids of blocks.
 * It is not reported through `onChange` and cannot be undone; it is saved with the next edit.
 */
export const markAsNormalization = (tr: Transaction): Transaction =>
  tr.setMeta(CORE_EDITOR_META.ADD_TO_HISTORY, false).setMeta(CORE_EDITOR_META.NORMALIZATION, true);

/**
 * Whether an update of the editor comes from the editor itself rather than from an edit.
 * @param tr the dispatched transaction. When it leaves the document alone (it moves the cursor, say), what did change
 * was appended by plugins, such as the empty paragraph after a table at the end.
 */
export const isNormalization = (tr: Transaction): boolean =>
  !tr.docChanged || tr.getMeta(CORE_EDITOR_META.NORMALIZATION) === true;
