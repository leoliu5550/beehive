/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";
import type { TFilterConfig, TWorkItemFilterExpression, TWorkItemFilterProperty } from "@plane/types";
import { EQUALITY_OPERATOR, FILTER_FIELD_TYPE, LOGICAL_OPERATOR } from "@plane/types";
import { FilterInstance } from "../rich-filters/filter";
import { workItemFiltersAdapter } from "./adapter";

const flagConfig = (id: TWorkItemFilterProperty): TFilterConfig<TWorkItemFilterProperty> => ({
  id,
  label: id,
  isEnabled: true,
  supportedOperatorConfigsMap: new Map([
    [
      EQUALITY_OPERATOR.EXACT,
      { type: FILTER_FIELD_TYPE.SINGLE_SELECT, isOperatorEnabled: true, defaultValue: "true", getOptions: [] },
    ],
  ]),
});

const createFilter = (initialExpression?: TWorkItemFilterExpression) => {
  const onExpressionChange = vi.fn<(expression: TWorkItemFilterExpression) => void>();
  const filter = new FilterInstance<TWorkItemFilterProperty, TWorkItemFilterExpression>({
    adapter: workItemFiltersAdapter,
    initialExpression,
    onExpressionChange,
  });
  filter.configManager.registerAll([flagConfig("is_overdue"), flagConfig("is_unassigned")]);
  return { filter, onExpressionChange };
};

const roundTrip = (expression: TWorkItemFilterExpression) => {
  const internal = workItemFiltersAdapter.toInternal(expression);
  return internal && workItemFiltersAdapter.toExternal(internal);
};

describe("filters that are only true or false", () => {
  it.each<TWorkItemFilterExpression>([
    { is_overdue: true },
    { is_unassigned: false },
    { and: [{ is_overdue: true }, { state_group__in: "backlog,started" }] },
  ])("stay the same when they are read and written: %j", (expression) => {
    expect(roundTrip(expression)).toEqual(expression);
  });

  it("are also read with an operator and as text", () => {
    expect(roundTrip({ is_overdue__exact: "true" })).toEqual({ is_overdue: true });
    expect(roundTrip({ is_unassigned: "False" })).toEqual({ is_unassigned: false });
  });

  it("apply as soon as they are chosen", () => {
    const { filter, onExpressionChange } = createFilter();
    filter.addCondition(
      LOGICAL_OPERATOR.AND,
      { property: "is_overdue", operator: EQUALITY_OPERATOR.EXACT, value: undefined },
      false
    );
    expect(onExpressionChange).toHaveBeenLastCalledWith({ is_overdue: true });
  });

  it("apply as soon as another filter is changed to them", () => {
    const { filter, onExpressionChange } = createFilter({ is_overdue: false });
    filter.updateConditionProperty(filter.allConditions[0].id, "is_unassigned", EQUALITY_OPERATOR.EXACT, false);
    expect(onExpressionChange).toHaveBeenLastCalledWith({ is_unassigned: true });
  });
});

describe("filters with an operator", () => {
  it("still wait for a value", () => {
    const { filter, onExpressionChange } = createFilter();
    filter.addCondition(LOGICAL_OPERATOR.AND, { property: "priority", operator: "in", value: undefined }, false);
    expect(onExpressionChange).not.toHaveBeenCalled();
  });

  it("stay the same when they are read and written", () => {
    expect(roundTrip({ target_date__range: "2026-12-25,2026-12-27" })).toEqual({
      target_date__range: "2026-12-25,2026-12-27",
    });
  });
});
