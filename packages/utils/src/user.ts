/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

type TNamedPerson = {
  first_name?: string | null;
  last_name?: string | null;
  display_name?: string | null;
};

const CJK_CHARACTER = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]/u;

/** The full name of a person: "王小明", but "John Smith". The display name for somebody without either part. */
export function getFullName(person: TNamedPerson | null | undefined): string {
  const given = person?.first_name?.trim() ?? "";
  const family = person?.last_name?.trim() ?? "";
  if (!given || !family) return given || family || (person?.display_name?.trim() ?? "");
  return CJK_CHARACTER.test(given + family) ? `${family}${given}` : `${given} ${family}`;
}
