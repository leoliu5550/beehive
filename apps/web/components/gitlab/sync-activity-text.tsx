/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";

// Stand-in for the link, so that each language puts it where it needs it.
const ITEM_SLOT = "[[item]]";

type Props = {
  isOn: boolean;
  /** The work item, where the activity is not shown on its own page. */
  item?: ReactNode;
};

/** What the activity says about a work item whose GitLab sync was switched, after the name of the person. */
export function GitlabSyncActivityText(props: Props) {
  const { isOn, item } = props;
  // plane hooks
  const { t } = useTranslation();

  if (!item) return <>{isOn ? t("issue.activity.gitlab_sync_on") : t("issue.activity.gitlab_sync_off")}</>;

  const [before, after] = t(isOn ? "issue.activity.gitlab_sync_on_for" : "issue.activity.gitlab_sync_off_for", {
    item: ITEM_SLOT,
  }).split(ITEM_SLOT);
  return (
    <>
      {before}
      {item}
      {after}
    </>
  );
}
