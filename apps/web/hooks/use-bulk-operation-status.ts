/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useParams } from "next/navigation";
import { EIssueLayoutTypes, EIssuesStoreType } from "@plane/types";
import { useIssueStoreType } from "./use-issue-layout-store";

const LAYOUTS = new Set([EIssueLayoutTypes.LIST, EIssueLayoutTypes.SPREADSHEET]);
const STORES = new Set([
  EIssuesStoreType.PROJECT,
  EIssuesStoreType.CYCLE,
  EIssuesStoreType.MODULE,
  EIssuesStoreType.PROJECT_VIEW,
]);

/** Whether work items can be ticked to change several at once: in the lists and tables of a single project. */
export const useBulkOperationStatus = (layout: EIssueLayoutTypes) => {
  const { projectId } = useParams();
  const storeType = useIssueStoreType();
  return !!projectId && LAYOUTS.has(layout) && STORES.has(storeType);
};
