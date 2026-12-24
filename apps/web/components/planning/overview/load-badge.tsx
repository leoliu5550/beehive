/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Icon } from "@makeplane/propel/components/icon";
import { ClockOutline, TickCircleOutline, UserOutline, WarningTriangleOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TLoad } from "@plane/services";
// local imports
import { usePlanningFormat } from "../use-planning-format";

type Props = {
  load: TLoad;
};

/** Whether a person is free, partly free, full or overbooked, as icon, text and color. */
export function LoadBadge(props: Props) {
  const { load } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();

  switch (load.status) {
    case "over":
      return (
        <Badge
          variant="danger"
          size="sm"
          startIcon={<Icon icon={WarningTriangleOutline} />}
          label={t("planning.overview.over")}
        />
      );
    case "full":
      return (
        <Badge
          variant="neutral"
          size="sm"
          startIcon={<Icon icon={TickCircleOutline} />}
          label={t("planning.overview.full")}
        />
      );
    case "partial":
      return (
        <Badge
          variant="info"
          size="sm"
          startIcon={<Icon icon={ClockOutline} />}
          label={t("planning.overview.hours_free", { hours: format.number(load.freeHours) })}
        />
      );
    case "free":
      return (
        <Badge
          variant="success"
          size="sm"
          startIcon={<Icon icon={UserOutline} />}
          label={t("planning.overview.free")}
        />
      );
  }
}
