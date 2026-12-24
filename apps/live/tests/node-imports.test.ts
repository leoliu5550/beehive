/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { execFile } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { promisify } from "node:util";
import { describe, expect, it } from "vitest";

const run = promisify(execFile);
const LIVE_ROOT = path.resolve(__dirname, "..");
const SRC = path.join(LIVE_ROOT, "src");

/** Every workspace entry the source imports at run time; `import type` leaves nothing behind in the build. */
const findWorkspaceEntries = () => {
  const entries = new Set<string>();
  for (const file of readdirSync(SRC, { recursive: true, encoding: "utf8" })) {
    if (!/\.tsx?$/.test(file)) continue;
    const source = readFileSync(path.join(SRC, file), "utf8").replace(/^(?:import|export) type [^;]*;/gm, "");
    for (const [, entry] of source.matchAll(/(?:\bfrom|\bimport)\s*\(?\s*["'](@plane\/[^"']+)["']/g)) {
      entries.add(entry);
    }
  }
  return [...entries].toSorted();
};

/**
 * The server runs in plain Node, which cannot import images or CSS. Vitest transforms them away, so each entry
 * is loaded in a Node process of its own, from the same built files that the server uses.
 */
describe("workspace packages in plain Node", () => {
  const entries = findWorkspaceEntries();

  it("finds the entries of the editor", () => {
    expect(entries).toEqual(expect.arrayContaining(["@plane/editor", "@plane/editor/lib", "@plane/editor/server"]));
  });

  it.each(entries)(
    "loads %s",
    async (entry) => {
      const script = `await import(${JSON.stringify(entry)}); process.exit(0);`;
      const { NODE_OPTIONS: _, ...env } = process.env;
      await run(process.execPath, ["--input-type=module", "--eval", script], { cwd: LIVE_ROOT, env });
    },
    30_000
  );
});
