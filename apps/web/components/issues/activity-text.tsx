/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { isRelationActivity } from "@plane/services";
import type { TWorkItemActivityInput, TWorkItemActivityText } from "@plane/utils";
import {
  ACTIVITY_VALUE_SLOT,
  convertMinutesToHoursMinutesString,
  getWorkItemActivityText,
  renderFormattedDate,
} from "@plane/utils";
// components
import { GitlabSyncActivityText } from "@/components/gitlab/sync-activity-text";
import { usePlanningFormat } from "@/components/planning/use-planning-format";
import { RelationActivityText } from "@/components/relations/activity-text";

type Props = {
  activity: TWorkItemActivityInput & {
    project?: string | null;
    old_identifier?: string | null;
    new_identifier?: string | null;
  };
  /** Needed to link people, cycles and modules. Without it they are only named. */
  workspaceSlug?: string;
  /** The work item, where the activity is not shown on its own page. */
  item?: ReactNode;
  /** Where a new work item came from, unless it was made in the app itself. */
  createdVia?: string;
  /** Shows a label in its colour. */
  renderLabel?: (name: string) => ReactNode;
};

const LINK_CLASS_NAME = "font-medium break-words text-primary hover:underline";

const PRIORITIES = new Set(["urgent", "high", "medium", "low"]);

/** What an activity of a work item says, after the name of the person. */
export function WorkItemActivityText(props: Props) {
  const { activity, workspaceSlug, item, createdVia, renderLabel } = props;
  // plane hooks
  const { t } = useTranslation();

  // hooks
  const format = usePlanningFormat();

  if (isRelationActivity(activity)) return <RelationActivityText activity={activity} issue={item} />;
  if (activity.field === "gitlab_sync")
    return <GitlabSyncActivityText isOn={activity.new_value === "on"} item={item} />;

  const text = getWorkItemActivityText(activity);
  const { key, value, valueType } =
    createdVia && text.key === "text.created" ? { ...text, key: "text.created_via", value: createdVia } : text;
  const [before, after] = t(`issue.activity.${key}`, { value: ACTIVITY_VALUE_SLOT, state: ACTIVITY_VALUE_SLOT }).split(
    ACTIVITY_VALUE_SLOT
  );

  const getPath = (type: TWorkItemActivityText["valueType"]) => {
    const id = activity.new_identifier || activity.old_identifier;
    if (!workspaceSlug || !id) return undefined;
    if (type === "user") return `/${workspaceSlug}/profile/${id}`;
    if (!activity.project) return undefined;
    if (type === "cycle") return `/${workspaceSlug}/projects/${activity.project}/cycles/${id}`;
    if (type === "module") return `/${workspaceSlug}/projects/${activity.project}/modules/${id}`;
    return undefined;
  };

  const getValueText = () => {
    if (!value) return "";
    if (valueType === "date") return renderFormattedDate(value) ?? value;
    if (valueType === "hours") return format.hours(Number(value));
    if (valueType === "minutes") return convertMinutesToHoursMinutesString(Number(value));
    if (valueType === "priority") {
      const priority = value.toLowerCase();
      return PRIORITIES.has(priority) ? t(`issue.priority.${priority}`) : t("common.none");
    }
    return value;
  };

  const renderValue = () => {
    if (!value) return null;
    if (valueType === "label" && renderLabel) return renderLabel(value);
    const valueText = getValueText();
    const href = valueType === "link" ? value : getPath(valueType);
    if (!href) return <span className="font-medium break-words text-primary">{valueText}</span>;
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" className={LINK_CLASS_NAME}>
        {valueText}
      </a>
    );
  };

  return (
    <>
      {before}
      {after !== undefined && renderValue()}
      {after}
      {item && <> {item}</>}
    </>
  );
}
