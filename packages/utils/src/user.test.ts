/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getFullName } from "./user";

describe("getFullName", () => {
  it("puts the family name first, without a space, when either part has CJK characters", () => {
    expect(getFullName({ first_name: "國華", last_name: "趙" })).toBe("趙國華");
    expect(getFullName({ first_name: "John", last_name: "王" })).toBe("王John");
    expect(getFullName({ first_name: "さくら", last_name: "Mori" })).toBe("Moriさくら");
    expect(getFullName({ first_name: "민준", last_name: "김" })).toBe("김민준");
  });

  it("puts the given name first otherwise", () => {
    expect(getFullName({ first_name: "John", last_name: "Smith" })).toBe("John Smith");
    expect(getFullName({ first_name: " José ", last_name: "Núñez" })).toBe("José Núñez");
  });

  it("does with one part, and then with the display name", () => {
    expect(getFullName({ first_name: "趙國華", last_name: "", display_name: "chao" })).toBe("趙國華");
    expect(getFullName({ first_name: null, last_name: "Smith" })).toBe("Smith");
    expect(getFullName({ first_name: "", last_name: " ", display_name: "chao" })).toBe("chao");
    expect(getFullName({})).toBe("");
    expect(getFullName(undefined)).toBe("");
  });
});
