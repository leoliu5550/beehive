/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { listLocales, loadLocale } from "./locale-io.js";

// The capital P and the lookahead leave out words such as the Spanish "Planes" and the German "Planen".
const UPSTREAM_NAME = /(?<!\p{Script=Latin})(Plane(?!\p{Script=Latin})|PLANE\b)|\bplane\.so\b/u;

function* values(node: Record<string, unknown>, prefix = ""): Generator<[key: string, value: string]> {
  for (const [name, value] of Object.entries(node)) {
    const key = prefix ? `${prefix}.${name}` : name;
    if (typeof value === "string") yield [key, value];
    else if (value !== null && typeof value === "object") yield* values(value as Record<string, unknown>, key);
  }
}

test("the pattern finds the name with suffixes and leaves other words alone", () => {
  for (const s of ["Open Plane", "Plane's", "Plane-ის", "Planeのデータ", "在Plane中", "Plane을", "docs.plane.so"]) {
    assert.match(s, UPSTREAM_NAME);
  }
  for (const s of ["Facturación y Planes", "Planen Sie", "Planejado", "a different plane"]) {
    assert.doesNotMatch(s, UPSTREAM_NAME);
  }
});

test("no translation calls the product Plane", () => {
  const found = listLocales().flatMap((locale) =>
    loadLocale(locale).namespaces.flatMap(({ name, data }) =>
      [...values(data)]
        .filter(([, value]) => UPSTREAM_NAME.test(value))
        .map(([key, value]) => `${locale}/${name}.json ${key}: ${value}`)
    )
  );
  assert.deepEqual(found, []);
});
