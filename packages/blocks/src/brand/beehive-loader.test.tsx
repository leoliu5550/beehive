/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BeehiveLoader } from "./beehive-loader";

describe("BeehiveLoader", () => {
  it("has the name of the product, and a moving and a still picture for each theme", () => {
    render(<BeehiveLoader />);
    const { style } = screen.getByRole("img", { name: "Beehive" });
    expect(style.getPropertyValue("--beehive-light")).toContain("beehive-loading.webp");
    expect(style.getPropertyValue("--beehive-dark")).toContain("beehive-loading-dark.webp");
    expect(style.getPropertyValue("--beehive-light-still")).toContain("beehive-loading-still.webp");
    expect(style.getPropertyValue("--beehive-dark-still")).toContain("beehive-loading-still-dark.webp");
  });

  it("shows the moving pictures only to people who did not ask for less motion", () => {
    render(<BeehiveLoader />);
    const pictures = [...screen.getByRole("img").classList].filter((name) => name.includes("bg-[image:"));
    expect(pictures.toSorted()).toEqual([
      "dark:motion-reduce:bg-[image:var(--beehive-dark-still)]",
      "dark:motion-safe:bg-[image:var(--beehive-dark)]",
      "motion-reduce:bg-[image:var(--beehive-light-still)]",
      "motion-safe:bg-[image:var(--beehive-light)]",
    ]);
  });

  it("can be sized", () => {
    render(<BeehiveLoader className="h-10 sm:h-10" />);
    const { classList } = screen.getByRole("img");
    expect(classList.contains("h-10")).toBe(true);
    expect(classList.contains("h-16")).toBe(false);
    expect(classList.contains("sm:h-24")).toBe(false);
  });
});
