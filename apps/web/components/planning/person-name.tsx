/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { Avatar } from "@makeplane/propel/components/avatar";
import { useTranslation } from "@plane/i18n";
import { getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";

/** Gets the name to show for a person, also for one who left the workspace. */
export const usePersonName = () => {
  const { t } = useTranslation();
  const { getUserDetails } = useMember();
  return (memberId: string) => getUserDetails(memberId)?.display_name || t("planning.unknown_person");
};

type LabelProps = {
  name: string;
  avatarUrl: string | null | undefined;
};

export function PersonLabel(props: LabelProps) {
  const { name, avatarUrl } = props;

  return (
    <span className="flex min-w-0 items-center gap-2" title={name}>
      <span className="shrink-0" aria-hidden>
        <Avatar size="sm" alt={name} fallback={name[0]?.toUpperCase()} src={getFileURL(avatarUrl ?? "")} />
      </span>
      <span className="truncate">{name}</span>
    </span>
  );
}

type Props = {
  memberId: string;
};

export const PersonName = observer(function PersonName(props: Props) {
  const { memberId } = props;
  // store hooks
  const { getUserDetails } = useMember();
  // hooks
  const getPersonName = usePersonName();

  return <PersonLabel name={getPersonName(memberId)} avatarUrl={getUserDetails(memberId)?.avatar_url} />;
});
