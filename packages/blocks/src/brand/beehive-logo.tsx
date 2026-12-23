/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";
import iconDark from "@plane/blocks/assets/beehive-icon-dark.webp";
import iconLight from "@plane/blocks/assets/beehive-icon.webp";
import logoDark from "@plane/blocks/assets/beehive-logo-dark.webp";
import logoLight from "@plane/blocks/assets/beehive-logo.webp";
import { SITE_SHORT_NAME } from "@plane/constants";
import { cn } from "@plane/utils";

export type BeehiveLogoProps = Omit<React.ComponentPropsWithoutRef<"span">, "children"> & {
  /**
   * `lockup` is the bee with the name next to it in the font of the app, for bars; `mark` is the bee alone;
   * `logo` is the full drawing with its own lettering, which needs a height of 48 px or more to be legible.
   */
  variant?: "lockup" | "mark" | "logo";
};

/** The picture is a background, so the theme picks the file in CSS and the browser loads only that one. */
const picture = (light: string, dark: string) =>
  ({ "--beehive-light": `url("${light}")`, "--beehive-dark": `url("${dark}")` }) as React.CSSProperties;

const PICTURE_CLASS =
  "bg-[image:var(--beehive-light)] bg-contain bg-center bg-no-repeat dark:bg-[image:var(--beehive-dark)]";
const ICON = picture(iconLight, iconDark);
const LOGO = picture(logoLight, logoDark);

/**
 * The logo of Beehive. Give it a height (`className="h-5"`); the width follows. It is announced by the
 * product name; pass `aria-hidden` where that name stands next to it.
 */
export function BeehiveLogo({ variant = "lockup", className, style, ...props }: BeehiveLogoProps) {
  if (variant === "lockup")
    return (
      <span
        role="img"
        aria-label={SITE_SHORT_NAME}
        className={cn("inline-flex h-5 items-center gap-1.5 text-h6-semibold text-primary", className)}
        style={style}
        {...props}
      >
        <span className={cn("aspect-square h-full shrink-0", PICTURE_CLASS)} style={ICON} />
        {SITE_SHORT_NAME}
      </span>
    );
  return (
    <span
      role="img"
      aria-label={SITE_SHORT_NAME}
      className={cn(
        "inline-block shrink-0",
        PICTURE_CLASS,
        variant === "logo" ? "aspect-[2330/1200]" : "aspect-square",
        className
      )}
      style={{ ...(variant === "logo" ? LOGO : ICON), ...style }}
      {...props}
    />
  );
}
