/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getCalloutEmoji } from "../callout/utils";

describe("getCalloutEmoji", () => {
  it("turns the stored code points into the emoji", () => {
    expect(getCalloutEmoji("128161")).toBe("💡");
    expect(getCalloutEmoji("127470-127475")).toBe("🇮🇳");
  });

  it("gives nothing for a value that is not an emoji", () => {
    for (const value of [undefined, "", "abc", "99999999", "-1"]) expect(getCalloutEmoji(value)).toBe("");
  });
});
