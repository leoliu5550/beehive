/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { Fragment } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { getRelationActivityParts } from "@plane/services";

type Props = {
  activity: { field?: string | null; old_value?: string | null; new_value?: string | null };
  /** The work item that the activity belongs to, where it is not shown on its own page. */
  issue?: ReactNode;
};

/** What the activity says about a relation that was added or removed, after the name of the person. */
export function RelationActivityText(props: Props) {
  const { activity, issue } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <>
      {getRelationActivityParts(activity, t).map((part) => {
        if (part.type === "issue")
          return <Fragment key="issue">{issue ?? t("issue.activity.relation.this_item")}</Fragment>;
        if (part.type === "other")
          return (
            <span key="other" className="font-medium whitespace-nowrap text-primary">
              {activity.old_value || activity.new_value}
            </span>
          );
        return <Fragment key={part.text}>{part.text}</Fragment>;
      })}
    </>
  );
}
