/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TCreateFilterConfigParams, IFilterIconConfig } from "@plane/utils";
import { createFilterConfig, createOperatorConfigEntry, getSingleSelectConfig } from "@plane/utils";
import type { TWorkItemFilterFlag } from "@plane/types";
import { EQUALITY_OPERATOR } from "@plane/types";

type TFlagFilterParams = TCreateFilterConfigParams &
  Pick<IFilterIconConfig, "filterIcon"> & {
    label: string;
    /** What stands for true and false. */
    optionLabels: { yes: string; no: string };
  };

/** The config of a filter that is only true or false. It applies as soon as it is chosen, with "yes". */
export const getFlagFilterConfig = (key: TWorkItemFilterFlag, params: TFlagFilterParams) => {
  const { optionLabels, ...configParams } = params;
  return createFilterConfig<TWorkItemFilterFlag>({
    id: key,
    ...configParams,
    icon: params.filterIcon,
    supportedOperatorConfigsMap: new Map([
      createOperatorConfigEntry(EQUALITY_OPERATOR.EXACT, configParams, (updatedParams) =>
        getSingleSelectConfig<{ value: string; label: string }>(
          {
            items: [
              { value: "true", label: optionLabels.yes },
              { value: "false", label: optionLabels.no },
            ],
            getId: (option) => option.value,
            getLabel: (option) => option.label,
            getValue: (option) => option.value,
          },
          { ...updatedParams, defaultValue: "true", isOperatorHidden: true }
        )
      ),
    ]),
  });
};
