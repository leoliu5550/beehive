/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getFilenameFromContentDisposition } from "./content-disposition";

describe("getFilenameFromContentDisposition", () => {
  it.each([
    ['attachment; filename="COR-work-items-template.xlsx"', "COR-work-items-template.xlsx"],
    ["attachment; filename=plain.xlsx", "plain.xlsx"],
    ['attachment; filename="a \\"b\\" c.xlsx"', 'a "b" c.xlsx'],
    // As Django writes them
    ["attachment; filename*=utf-8''%C5%9E%C4%9E-template.xlsx", "ŞĞ-template.xlsx"],
    ["attachment; filename*=utf-8''%E7%87%9F%E9%81%8B-template.xlsx", "營運-template.xlsx"],
    // The encoded one wins, wherever it is
    ["attachment; filename=\"_.xlsx\"; filename*=UTF-8'zh'%F0%A0%AE%B7.xlsx", "𠮷.xlsx"],
    ["attachment; filename*=UTF-8''%F0%A0%AE%B7.xlsx; filename=\"_.xlsx\"", "𠮷.xlsx"],
    // Big5 instead of UTF-8
    ["attachment; filename=\"_.xlsx\"; filename*=utf-8''%C0%E7.xlsx", "_.xlsx"],
    ["attachment", undefined],
    [undefined, undefined],
  ])("reads %s", (header, expected) => {
    expect(getFilenameFromContentDisposition(header)).toBe(expected);
  });
});
