/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TFilterConfig } from "@plane/types";
import { COLLECTION_OPERATOR } from "@plane/types";
import { getPriorityFilterConfig } from "./priority";
import { getStateGroupFilterConfig } from "./state";

const params = { isEnabled: true, allowedOperators: new Set([COLLECTION_OPERATOR.IN]) };

const getLabels = async (config: TFilterConfig<string>) => {
  const field = config.supportedOperatorConfigsMap.get(COLLECTION_OPERATOR.IN);
  if (!field || !("getOptions" in field) || typeof field.getOptions !== "function") throw new Error("No options");
  return (await field.getOptions()).map(({ label }) => label);
};

const getOptionLabel = (key: string) => `t:${key}`;

describe("names of the options", () => {
  it("are English unless given", async () => {
    expect(await getLabels(getPriorityFilterConfig("priority")(params))).toContain("Urgent");
    expect(await getLabels(getStateGroupFilterConfig("state_group")(params))).toContain("Started");
  });

  it("can be translated", async () => {
    expect(await getLabels(getPriorityFilterConfig("priority")({ ...params, getOptionLabel }))).toContain("t:urgent");
    expect(await getLabels(getStateGroupFilterConfig("state_group")({ ...params, getOptionLabel }))).toContain(
      "t:started"
    );
  });
});
