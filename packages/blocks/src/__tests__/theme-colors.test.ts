/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import propelCss from "@makeplane/propel/styles/variables?raw";
import beehiveCss from "@plane/tailwind-config/colors.css?raw";

/*
 * Resolves the color tokens of every theme from the real style sheets (propel's, then ours on top)
 * and checks the pairs that appear on screen.
 */

type TTheme = "light" | "dark" | "light-contrast" | "dark-contrast";
type TTokens = Record<string, string>;
/** Linear sRGB channels and alpha */
type TColor = [number, number, number, number];

const THEMES: TTheme[] = ["light", "dark", "light-contrast", "dark-contrast"];

const isDark = (theme: TTheme) => theme.startsWith("dark");

/** The declarations of the block that starts at the first occurrence of `start`, without nested blocks. */
const readBlock = (css: string, start: string): TTokens => {
  const from = css.indexOf(start);
  if (from === -1) throw new Error(`No block "${start}"`);
  let depth = 0;
  let own = "";
  for (let i = css.indexOf("{", from + start.length - 1); i < css.length; i++) {
    const char = css[i];
    if (char === "{") depth++;
    else if (char === "}") {
      depth--;
      if (depth === 0) break;
    } else if (depth === 1) own += char;
  }
  return Object.fromEntries(
    Array.from(own.replace(/@variant [\w-]+/g, "").matchAll(/(--[\w-]+):\s*([^;]+);/g), (match) => [match[1], match[2]])
  );
};

const stripComments = (css: string) => css.replace(/\/\*[\s\S]*?\*\//g, "");
const propel = stripComments(propelCss);
const beehive = stripComments(beehiveCss);

const readPropelTokens = (theme: TTheme): TTokens => ({
  ...readBlock(propel, ":root,"),
  ...(isDark(theme) ? readBlock(propel, "@variant dark {") : {}),
  ...(theme === "dark-contrast" ? readBlock(propel, "@variant dark-high-contrast {") : {}),
  ...(theme === "light-contrast" ? readBlock(propel, "@variant light-high-contrast {") : {}),
});

const readBeehiveTokens = (theme: TTheme): TTokens => ({
  ...readPropelTokens(theme),
  ...readBlock(beehive, ":root {"),
  ...(isDark(theme)
    ? readBlock(beehive, ':root[data-theme*="dark"] {')
    : readBlock(beehive, ':root:not([data-theme*="dark"], [data-theme="custom"]) {')),
  ...(theme === "dark-contrast" ? readBlock(beehive, ':root[data-theme="dark-contrast"] {') : {}),
  ...(theme === "light-contrast" ? readBlock(beehive, ':root[data-theme="light-contrast"] {') : {}),
});

/** The tokens inside a fill that carries its own text, such as a primary button. */
const readFillTokens = (theme: TTheme): TTokens => {
  const tokens = readBeehiveTokens(theme);
  if (isDark(theme)) return { ...tokens, "--txt-on-color": tokens["--txt-on-accent"] };
  return { ...tokens, ...readBlock(beehive, ':not([aria-pressed="true"]) {') };
};

const toOklab = (tokens: TTokens, name: string): [number, number, number, number] => {
  let value = tokens[name];
  for (let i = 0; value?.startsWith("var("); i++) {
    if (i > 10) throw new Error(`${name} does not resolve`);
    value = tokens[value.slice(4, -1)];
  }
  const match = /^oklch\(([\d.]+) ([\d.]+) ([\d.]+)(?: \/ ([\d.]+)%)?\)$/.exec(value ?? "");
  if (!match) throw new Error(`${name} is not a color: ${value}`);
  const [l, c, h] = match.slice(1, 4).map(Number);
  const angle = (h * Math.PI) / 180;
  return [l, c * Math.cos(angle), c * Math.sin(angle), match[4] ? Number(match[4]) / 100 : 1];
};

const clamp = (channel: number) => Math.min(1, Math.max(0, channel));

const toLinearRgb = ([l, a, b, alpha]: [number, number, number, number]): TColor => {
  const long = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const medium = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const short = (l - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [
    clamp(4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short),
    clamp(-1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short),
    clamp(-0.0041960863 * long - 0.7034186147 * medium + 1.707614701 * short),
    alpha,
  ];
};

const encode = (channel: number) => (channel <= 0.0031308 ? 12.92 * channel : 1.055 * channel ** (1 / 2.4) - 0.055);
const decode = (channel: number) => (channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);

/** Browsers blend transparent colors in gamma-encoded sRGB. */
const blend = (top: TColor, bottom: TColor, alpha: number): TColor => {
  const mix = (index: 0 | 1 | 2) => decode(encode(top[index]) * alpha + encode(bottom[index]) * (1 - alpha));
  return [mix(0), mix(1), mix(2), 1];
};

/** `--token`, or `--token/20 on --other` for a tint */
const readColor = (tokens: TTokens, expression: string): TColor => {
  const [top, bottom] = expression.split(" on ");
  const [name, percent] = top.split("/");
  const color = toLinearRgb(toOklab(tokens, name));
  const alpha = percent ? Number(percent) / 100 : color[3];
  return bottom ? blend(color, readColor(tokens, bottom), alpha) : color;
};

const luminance = ([r, g, b]: TColor) => 0.2126 * r + 0.7152 * g + 0.0722 * b;

const contrast = (tokens: TTokens, foreground: string, background: string) => {
  const values = [luminance(readColor(tokens, foreground)), luminance(readColor(tokens, background))];
  return (Math.max(...values) + 0.05) / (Math.min(...values) + 0.05);
};

/** Distance in OKLab; about 0.02 is just noticeable. */
const distance = (tokens: TTokens, first: string, second: string) => {
  const [a, b] = [toOklab(tokens, first), toOklab(tokens, second)];
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
};

const GROUNDS = [
  "--bg-canvas",
  "--bg-surface-1",
  "--bg-surface-2",
  "--bg-layer-1",
  "--bg-layer-1-hover",
  "--bg-layer-1-selected",
  "--bg-layer-2",
  "--bg-layer-2-hover",
  "--bg-layer-3",
  "--bg-layer-transparent-hover on --bg-canvas",
  "--bg-layer-transparent-selected on --bg-canvas",
];

const TEXT_PAIRS: [string, string][] = [
  ...GROUNDS.flatMap((ground): [string, string][] =>
    [
      "--txt-primary",
      "--txt-secondary",
      "--txt-tertiary",
      "--txt-placeholder",
      "--txt-accent-primary",
      "--txt-accent-secondary",
      "--txt-link-primary",
      "--txt-link-primary-hover",
    ].map((text) => [text, ground])
  ),
  ...["--bg-accent-subtle", "--bg-accent-subtle-hover", "--bg-accent-subtle-active"].flatMap(
    (ground): [string, string][] => [
      ["--txt-primary", ground],
      ["--txt-accent-primary", ground],
    ]
  ),
  // Today in a timeline, selected rows, and what is dragged or selected in the editor
  ...[
    "--bg-accent-subtle/40 on --bg-surface-1",
    "--bg-accent-subtle/60 on --bg-surface-1",
    "--bg-accent-subtle-active/40 on --bg-surface-1",
  ].flatMap((ground): [string, string][] => [
    ["--txt-primary", ground],
    ["--txt-placeholder", ground],
    ["--txt-accent-primary", ground],
  ]),
  ["--txt-accent-primary", "--bg-accent-primary/20 on --bg-surface-1"],
  ["--txt-accent-secondary", "--bg-accent-primary/10 on --bg-surface-1"],
  ["--txt-primary", "--brand-500/40 on --bg-surface-1"],
  ["--txt-tertiary", "--brand-500/40 on --bg-surface-1"],
  // The selected day of propel's calendar and pressed toggles
  ["--txt-inverse", "--bg-accent-primary"],
  ["--txt-on-accent", "--bg-accent-primary"],
];

const GRAPHIC_PAIRS: [string, string][] = [
  ...["--bg-canvas", "--bg-surface-1", "--bg-surface-2", "--bg-layer-1", "--bg-layer-2", "--bg-layer-3"].flatMap(
    (ground): [string, string][] => [
      ["--bg-accent-primary", ground],
      ["--border-accent-strong", ground],
      ["--txt-icon-accent-primary", ground],
      ["--txt-icon-accent-subtle", ground],
      ["--txt-icon-tertiary", ground],
      ["--txt-icon-placeholder", ground],
    ]
  ),
  // Bar on its track
  ["--bg-accent-primary", "--bg-layer-3-selected"],
  // Tick of a checkbox and thumb of a switch
  ["--txt-icon-on-color", "--bg-accent-primary"],
  ["--txt-icon-on-color", "--txt-icon-placeholder"],
];

const MEANINGS = [
  "--txt-warning-primary",
  "--txt-warning-secondary",
  "--bg-warning-primary",
  "--priority-high",
  "--priority-medium",
  "--state-amber",
];

describe.each(THEMES)("colors of the %s theme", (theme) => {
  const tokens = readBeehiveTokens(theme);

  it("keeps text readable", () => {
    const failures = TEXT_PAIRS.map(([text, ground]) => ({ text, ground, ratio: contrast(tokens, text, ground) }));
    expect(failures.filter(({ ratio }) => ratio < 4.5)).toEqual([]);
  });

  it("keeps controls, icons and bars visible", () => {
    const failures = GRAPHIC_PAIRS.map(([mark, ground]) => ({ mark, ground, ratio: contrast(tokens, mark, ground) }));
    expect(failures.filter(({ ratio }) => ratio < 3)).toEqual([]);
  });

  it("keeps the text of buttons and badges readable in every state", () => {
    const fill = readFillTokens(theme);
    const failures = ["--bg-accent-primary", "--bg-accent-primary-hover", "--bg-accent-primary-active"]
      .flatMap((ground) => ["--txt-inverse", "--txt-on-color"].map((text) => ({ text, ground })))
      .map(({ text, ground }) => ({ text, ground, ratio: contrast(fill, text, ground) }));
    expect(failures.filter(({ ratio }) => ratio < 4.5)).toEqual([]);
  });

  it("does not let the accent look like a warning or a priority", () => {
    const distances = ["--bg-accent-primary", "--txt-accent-primary"].flatMap((accent) =>
      MEANINGS.map((meaning) => ({ accent, meaning, distance: distance(tokens, accent, meaning) }))
    );
    expect(distances.filter((pair) => pair.distance < 0.07)).toEqual([]);
  });
});

describe.each(["light-contrast", "dark-contrast"] as const)("colors of the %s theme", (theme) => {
  it("have at least the contrast of propel's", () => {
    const [ours, theirs] = [readBeehiveTokens(theme), readPropelTokens(theme)];
    const borders = ["--border-subtle", "--border-subtle-1", "--border-strong", "--border-strong-1"];
    const lower = [
      ...TEXT_PAIRS.filter(([text]) => text !== "--txt-on-accent"),
      ...GRAPHIC_PAIRS,
      ...borders.map((border): [string, string] => [border, "--bg-surface-1"]),
    ]
      .map(([mark, ground]) => ({
        mark,
        ground,
        ours: contrast(ours, mark, ground),
        theirs: contrast(theirs, mark, ground),
      }))
      .filter((pair) => pair.ours < pair.theirs);
    expect(lower).toEqual([]);
  });
});
