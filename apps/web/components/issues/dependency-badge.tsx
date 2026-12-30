/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { BlockingOutline } from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { useTranslation } from "@plane/i18n";
import type { TIssue } from "@plane/types";
import { cn } from "@plane/utils";
// helpers
import { formatDependencyItemLabel, getIncompleteBlockers } from "@/helpers/issue-dependency.helper";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { usePlatformOS } from "@/hooks/use-platform-os";

type Props = {
  issue: TIssue | undefined;
  compact?: boolean;
  className?: string;
};

export const IssueBlockedBadge = observer(function IssueBlockedBadge(props: Props) {
  const { issue, compact = false, className } = props;
  const { t } = useTranslation();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getStateById } = useProjectState();
  const { getProjectIdentifierById } = useProject();
  const { isMobile } = usePlatformOS();

  const incompleteBlockers = getIncompleteBlockers(issue, getIssueById, getStateById, getProjectIdentifierById);

  if (incompleteBlockers.length === 0) return null;

  const blockerItems = incompleteBlockers
    .slice(0, 5)
    .map((blocker) => {
      const label = formatDependencyItemLabel(blocker);
      return blocker.state_name ? `${label} (${blocker.state_name})` : label;
    })
    .join(", ");
  const remainingCount = incompleteBlockers.length - Math.min(incompleteBlockers.length, 5);
  const itemsText = remainingCount > 0 ? `${blockerItems} (+${remainingCount})` : blockerItems;
  const tooltipText = t("issue.dependency.blocked_tooltip", {
    count: incompleteBlockers.length,
    items: itemsText,
  });

  return (
    <Tooltip label={tooltipText} layout="stacked" disabled={isMobile}>
      <span
        data-testid="issue-blocked-badge"
        className={cn(
          "inline-flex shrink-0 items-center gap-1 rounded-sm border border-danger-subtle bg-danger-subtle/80 px-1.5 py-0.5 text-caption-sm-medium whitespace-nowrap text-danger-primary",
          compact && "px-1 py-0 text-caption-sm-medium",
          className
        )}
      >
        <BlockingOutline className="size-3 shrink-0" />
        {compact ? (
          <span className="tabular-nums">{incompleteBlockers.length}</span>
        ) : (
          <span>{t("issue.dependency.blocked_badge", { count: incompleteBlockers.length })}</span>
        )}
      </span>
    </Tooltip>
  );
});
