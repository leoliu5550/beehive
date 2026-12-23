/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BeehiveLogo } from "./beehive-logo";

describe("BeehiveLogo", () => {
  it("shows the bee and the name by default", () => {
    render(<BeehiveLogo />);
    const logo = screen.getByRole("img", { name: "Beehive" });
    expect(logo.textContent).toBe("Beehive");
    expect(logo.querySelector("span")?.style.getPropertyValue("--beehive-light")).toContain("beehive-icon.webp");
  });

  it.each([
    ["mark", "beehive-icon"],
    ["logo", "beehive-logo"],
  ] as const)("names the %s and gives it a picture for each theme", (variant, file) => {
    render(<BeehiveLogo variant={variant} />);
    const logo = screen.getByRole("img", { name: "Beehive" });
    expect(logo.textContent).toBe("");
    expect(logo.style.getPropertyValue("--beehive-light")).toContain(`${file}.webp`);
    expect(logo.style.getPropertyValue("--beehive-dark")).toContain(`${file}-dark.webp`);
  });

  it("can be sized, and hidden where the name is next to it", () => {
    const { container } = render(<BeehiveLogo variant="mark" className="h-3" aria-hidden />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(container.querySelector("span")?.classList.contains("h-3")).toBe(true);
  });
});
