/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// hooks
import { useUser, useUserPermissions } from "@/hooks/store/user";
// local imports
import { AddAbsenceButton } from "./add-absence-button";
import { UpcomingAbsences } from "./upcoming-absences";

type Props = {
  workspaceSlug: string;
};

/** The part of "Your work" where one enters when one is not there. Guests are not planned, so they have none. */
export const OwnAbsences = observer(function OwnAbsences(props: Props) {
  const { workspaceSlug } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  // derived values
  const canEnter = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    workspaceSlug
  );

  if (!currentUser || !canEnter) return null;
  return (
    <section aria-labelledby="own-absences" className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="own-absences" className="text-h6-medium">
          {t("absence.title")}
        </h3>
        <AddAbsenceButton workspaceSlug={workspaceSlug} memberId={currentUser.id} />
      </div>
      <UpcomingAbsences
        workspaceSlug={workspaceSlug}
        memberId={currentUser.id}
        empty={
          <p className="rounded-lg border border-subtle p-4 text-body-sm-regular text-secondary">
            {t("absence.empty")}
          </p>
        }
      />
    </section>
  );
});
