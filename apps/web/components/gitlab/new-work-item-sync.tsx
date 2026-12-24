/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Switch } from "@makeplane/propel/components/switch";
import { useTranslation } from "@plane/i18n";

type Props = {
  checked: boolean;
  onChange: (checked: boolean) => void;
  tabIndex?: number;
};

/** Chooses, while a work item is created, whether it syncs with GitLab. */
export function GitlabNewWorkItemSync(props: Props) {
  const { checked, onChange, tabIndex } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <label className="inline-flex h-6 cursor-pointer items-center gap-1.5 text-secondary">
      <Switch
        size="sm"
        checked={checked}
        onCheckedChange={(value) => onChange(value)}
        tabIndex={tabIndex}
        aria-label={t("issue.gitlab.sync")}
      />
      <span className="text-caption-sm-regular">{t("issue.gitlab.sync")}</span>
    </label>
  );
}
