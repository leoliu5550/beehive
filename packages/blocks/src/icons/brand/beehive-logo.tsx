/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";
import { SITE_SHORT_NAME } from "@plane/constants";

export type BeehiveLogoProps = Omit<React.ComponentPropsWithoutRef<"svg">, "viewBox" | "children"> & {
  /** `lockup` is the square mark with the name next to it, `mark` the square alone. */
  variant?: "lockup" | "mark";
};

/**
 * The square with the letter B cut out, on a 32 x 32 grid. The favicons, app icons, og-image and the
 * mark in the emails are drawn from the same shape.
 */
const MARK_PATH =
  "M6 0h20a6 6 0 0 1 6 6v20a6 6 0 0 1-6 6H6a6 6 0 0 1-6-6V6a6 6 0 0 1 6-6Z" +
  "M10 7v18h8.1a5.2 5.2 0 0 0 2.9-9.5A4.8 4.8 0 0 0 17.4 7Z" +
  "M13.6 10.2h3.5a1.9 1.9 0 0 1 0 3.8h-3.5Z" +
  "M13.6 17.1h4.1a2.3 2.3 0 0 1 0 4.6h-4.1Z";

/**
 * The text mark of Beehive, for as long as there is no designed logo. It takes the text color around it
 * and scales with its height, e.g. `className="h-5 w-auto text-primary"`. It is announced by the product
 * name; pass `aria-hidden` where that name stands next to it.
 */
export function BeehiveLogo({ variant = "lockup", ...props }: BeehiveLogoProps) {
  const width = variant === "lockup" ? 132 : 32;
  return (
    <svg
      width={width}
      height={32}
      viewBox={`0 0 ${width} 32`}
      fill="currentColor"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label={SITE_SHORT_NAME}
      {...props}
    >
      <path fillRule="evenodd" clipRule="evenodd" d={MARK_PATH} />
      {variant === "lockup" && (
        // textLength keeps the name inside the viewBox while a fallback font is shown
        <text x={41} y={24.5} fontSize={25} fontWeight={600} textLength={89} lengthAdjust="spacingAndGlyphs">
          {SITE_SHORT_NAME}
        </text>
      )}
    </svg>
  );
}
