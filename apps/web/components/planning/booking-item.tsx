/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Icon } from "@makeplane/propel/components/icon";
import { WarningTriangleOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TResourceBooking } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { usePersonName } from "./person-name";
import { usePlanningFormat } from "./use-planning-format";

type Props = {
  booking: TResourceBooking;
  /** Name and color of the project, where several are shown together. */
  project?: { name: string; dot: string };
  actions?: ReactNode;
};

/** Everything about a booking, for lists in dialogs. */
export const BookingItem = observer(function BookingItem(props: Props) {
  const { booking, project, actions } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  // derived values
  const person = booking.member_id ? getPersonName(booking.member_id) : t("planning.open_position");

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-subtle p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <p className="flex min-w-0 items-center gap-2 text-body-sm-medium text-primary">
            {project && <span className={cn("size-2 shrink-0 rounded-full", project.dot)} aria-hidden />}
            <span className="break-words">{[project?.name, booking.title].filter(Boolean).join(" · ") || person}</span>
          </p>
          {(project || booking.title) && <p className="text-body-xs-regular text-secondary">{person}</p>}
          <p className="text-body-xs-regular text-secondary">{format.schedule(booking)}</p>
        </div>
        {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
      </div>
      {booking.note && (
        <p className="text-body-xs-regular break-words whitespace-pre-wrap text-tertiary">{booking.note}</p>
      )}
      {booking.is_other && <p className="text-body-xs-regular text-tertiary">{t("planning.other_project")}</p>}
      {(booking.is_forced || booking.is_member_active === false) && (
        <div className="flex flex-wrap gap-2">
          {booking.is_forced && (
            <Badge
              variant="danger"
              size="sm"
              startIcon={<Icon icon={WarningTriangleOutline} />}
              label={t("planning.forced")}
            />
          )}
          {booking.is_member_active === false && <Badge variant="warning" size="sm" label={t("planning.inactive")} />}
        </div>
      )}
    </div>
  );
});
