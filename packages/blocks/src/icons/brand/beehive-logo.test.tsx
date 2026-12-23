/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BeehiveLogo } from "./beehive-logo";

describe("BeehiveLogo", () => {
  it("shows the mark and the name by default", () => {
    render(<BeehiveLogo />);
    const logo = screen.getByRole("img", { name: "Beehive" });
    expect(logo.textContent).toBe("Beehive");
    expect(logo.querySelector("path")).not.toBeNull();
  });

  it("shows only the mark, still named", () => {
    render(<BeehiveLogo variant="mark" />);
    const logo = screen.getByRole("img", { name: "Beehive" });
    expect(logo.textContent).toBe("");
    expect(logo.getAttribute("viewBox")).toBe("0 0 32 32");
  });

  it("can be sized, and hidden where the name is next to it", () => {
    const { container } = render(<BeehiveLogo variant="mark" className="h-3 w-auto" aria-hidden />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(container.querySelector("svg")?.getAttribute("class")).toBe("h-3 w-auto");
  });
});
