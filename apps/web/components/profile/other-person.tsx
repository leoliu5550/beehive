/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { useIsInNoProject } from "@/components/project/no-joined-projects";
// hooks
import { useUser } from "@/hooks/store/user";

/** Whether the page is about somebody else, and what to say when nothing of this person can be seen. */
export const useOtherPerson = () => {
  // router
  const { userId } = useParams();
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { data: currentUser } = useUser();
  // hooks
  const isInNoProject = useIsInNoProject();

  return {
    isOtherPerson: !!currentUser && currentUser.id !== userId?.toString(),
    isInNoProject,
    // The server does not tell in which projects the other person is, so more is only known without projects.
    nothingToShow: isInNoProject ? t("profile.others.no_projects") : t("profile.others.nothing"),
  };
};

/** Says which part of the work of somebody else the page shows. */
export const OtherPersonNote = observer(function OtherPersonNote() {
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const { isOtherPerson } = useOtherPerson();

  if (!isOtherPerson) return null;
  return <p className="shrink-0 px-page-x pt-3 text-body-xs-regular text-secondary">{t("profile.others.scope")}</p>;
});
