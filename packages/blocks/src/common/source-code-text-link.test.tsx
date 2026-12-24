/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SOURCE_CODE_URL } from "@plane/constants";
import { SourceCodeTextLink } from "./source-code-text-link";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

describe("SourceCodeTextLink", () => {
  it("opens the source code of the running app in a new tab", () => {
    render(<SourceCodeTextLink className="mt-4" />);
    const link = screen.getByRole("link", { name: "source_code" });
    expect(link.getAttribute("href")).toBe(SOURCE_CODE_URL);
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(link.className).toContain("mt-4");
  });
});
