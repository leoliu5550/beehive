/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";
import loadingDark from "@plane/blocks/assets/beehive-loading-dark.webp";
import stillDark from "@plane/blocks/assets/beehive-loading-still-dark.webp";
import stillLight from "@plane/blocks/assets/beehive-loading-still.webp";
import loadingLight from "@plane/blocks/assets/beehive-loading.webp";
import { SITE_SHORT_NAME } from "@plane/constants";
import { cn } from "@plane/utils";

export type BeehiveLoaderProps = Omit<React.ComponentPropsWithoutRef<"span">, "children">;

const PICTURES = {
  "--beehive-light": `url("${loadingLight}")`,
  "--beehive-dark": `url("${loadingDark}")`,
  "--beehive-light-still": `url("${stillLight}")`,
  "--beehive-dark-still": `url("${stillDark}")`,
} as React.CSSProperties;

/**
 * The bee that is shown while something loads. The pictures are backgrounds, as in `BeehiveLogo`: CSS picks
 * one by theme and by `prefers-reduced-motion`, so the markup is always the same and the browser loads
 * only that one. Another size is a height (`className="h-10 sm:h-10"`); the width follows.
 */
export function BeehiveLoader({ className, style, ...props }: BeehiveLoaderProps) {
  return (
    <span
      role="img"
      aria-label={SITE_SHORT_NAME}
      className={cn(
        "inline-block aspect-[182/192] h-16 shrink-0 bg-contain bg-center bg-no-repeat sm:h-24",
        "motion-safe:bg-[image:var(--beehive-light)] motion-reduce:bg-[image:var(--beehive-light-still)]",
        "dark:motion-safe:bg-[image:var(--beehive-dark)] dark:motion-reduce:bg-[image:var(--beehive-dark-still)]",
        className
      )}
      style={{ ...PICTURES, ...style }}
      {...props}
    />
  );
}
