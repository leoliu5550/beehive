/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import type { TAbsence, TPlanningColumn } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useAbsences } from "@/hooks/use-absences";
// local imports
import { usePersonName } from "../person-name";
import { usePlanningFormat } from "../use-planning-format";

/**
 * Whether the user may enter when a person is away: for oneself, for everybody with the right to plan, and otherwise
 * for the people of the projects one leads, whose members are loaded to find out.
 */
const useCanEnterAbsence = (workspaceSlug: string, memberId: string, ledProjectIds: string[]): boolean => {
  // store hooks
  const { data: currentUser } = useUser();
  const { hasRight } = useUserPermissions();
  const {
    project: { fetchProjectMembers, getProjectMemberIds },
  } = useMember();
  // derived values
  const isAllowed = currentUser?.id === memberId || hasRight(workspaceSlug, "bookings.manage");

  useSWR(
    !isAllowed && ledProjectIds.length > 0 ? ["LED_PROJECT_MEMBERS", workspaceSlug, ledProjectIds.join()] : null,
    () => Promise.all(ledProjectIds.map((projectId) => fetchProjectMembers(workspaceSlug, projectId))),
    { shouldRetryOnError: false, revalidateOnFocus: false }
  );
  return isAllowed || ledProjectIds.some((projectId) => getProjectMemberIds(projectId, false)?.includes(memberId));
};

type Props = {
  workspaceSlug: string;
  memberId: string;
  range: TPlanningColumn;
  /** The projects in which the user may plan. */
  editableProjectIds: string[];
  /** Opens the dialog, for a new absence unless one is given. */
  onOpen: (absence?: TAbsence) => void;
};

/** When a person is away in a period, for those who may change it. */
export const PersonAbsences = observer(function PersonAbsences(props: Props) {
  const { workspaceSlug, memberId, range, editableProjectIds, onOpen } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();
  const canEnter = useCanEnterAbsence(workspaceSlug, memberId, editableProjectIds);
  // data
  const { data: absences } = useAbsences(canEnter ? workspaceSlug : undefined, range, memberId);

  if (!canEnter) return null;
  return (
    <div className="flex flex-col items-start gap-2">
      {absences && absences.length > 0 && (
        <ul className="flex w-full flex-col gap-1">
          {absences.map((absence) => {
            const text = format.labelled(t("absence.title"), format.absence(absence));
            return (
              <li
                key={absence.id}
                className="flex items-center justify-between gap-3 rounded-lg border border-dashed border-strong px-3 py-1.5 text-body-sm-regular text-primary"
              >
                <span className="min-w-0 break-words">{`${text} · ${format.hours(absence.hours)}`}</span>
                {absence.may_change && (
                  <Button
                    variant="ghost"
                    size="sm"
                    stretch="auto"
                    label={t("edit")}
                    aria-label={format.labelled(t("edit"), text)}
                    onClick={() => onOpen(absence)}
                  />
                )}
              </li>
            );
          })}
        </ul>
      )}
      <Button
        variant="secondary"
        size="md"
        stretch="auto"
        label={t("absence.add")}
        aria-label={format.labelled(t("absence.add"), getPersonName(memberId))}
        onClick={() => onOpen()}
      />
    </div>
  );
});
