/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Tab, Tabs, TabsList } from "@makeplane/propel/components/tabs";
import { ChevronLeftOutline, ChevronRightOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TOverviewScale, TTimelineScale } from "@plane/services";

type TScaleOption = TTimelineScale | TOverviewScale;

type Props<TScale extends TScaleOption> = {
  scales: TScale[];
  scale: TScale;
  onScaleChange: (scale: TScale) => void;
  /** The visible dates as text. */
  label: string;
  onMove: (direction: 1 | -1) => void;
  onToday: () => void;
  /** Shown at the end. */
  children?: ReactNode;
};

/** Moves through time and chooses how much of it is visible. */
export function PlanningToolbar<TScale extends TScaleOption>(props: Props<TScale>) {
  const { scales, scale, onScaleChange, label, onMove, onToday, children } = props;
  // plane hooks
  const { t } = useTranslation();

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-subtle bg-surface-1 px-page-x py-2.5 print:hidden">
      <div className="flex items-center gap-1">
        <IconButton
          variant="ghost"
          size="md"
          aria-label={t("planning.previous")}
          icon={<Icon icon={ChevronLeftOutline} />}
          onClick={() => onMove(-1)}
        />
        <Button variant="secondary" size="md" stretch="auto" label={t("common.today")} onClick={onToday} />
        <IconButton
          variant="ghost"
          size="md"
          aria-label={t("planning.next")}
          icon={<Icon icon={ChevronRightOutline} />}
          onClick={() => onMove(1)}
        />
      </div>
      <h2 className="text-body-md-semibold text-primary" aria-live="polite">
        {label}
      </h2>
      <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
        {/* tabs are as wide as what they are in, which without this box is the whole group */}
        <div className="w-fit shrink-0">
          <Tabs variant="contained" value={scale} onValueChange={(value) => onScaleChange(value as TScale)}>
            <TabsList aria-label={t("planning.scale.label")}>
              {scales.map((option) => (
                <Tab key={option} value={option} label={t(`planning.scale.${option}`)} />
              ))}
            </TabsList>
          </Tabs>
        </div>
        {children}
      </div>
    </div>
  );
}
