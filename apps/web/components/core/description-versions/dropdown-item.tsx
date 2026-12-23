/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { Avatar } from "@makeplane/propel/components/avatar";
import { MenuItem } from "@makeplane/propel/components/menu";
import { useTranslation } from "@plane/i18n";
import type { TDescriptionVersion } from "@plane/types";
import { calculateTimeAgo, getFileURL } from "@plane/utils";
// hooks
import { useUserDetails } from "@/hooks/use-user-details";

type Props = {
  onClick: (versionId: string) => void;
  version: TDescriptionVersion;
};

export const DescriptionVersionsDropdownItem = observer(function DescriptionVersionsDropdownItem(props: Props) {
  const { onClick, version } = props;
  // derived values
  const versionCreator = useUserDetails(version.owned_by, version.owned_by_detail);
  // translation
  const { t } = useTranslation();
  const versionCreatorName = versionCreator?.display_name || t("common.deactivated_user");

  return (
    <MenuItem
      icon={
        <Avatar
          alt={versionCreatorName}
          fallback={versionCreatorName[0].toUpperCase()}
          size="2xs"
          src={getFileURL(versionCreator?.avatar_url ?? "")}
        />
      }
      label={versionCreatorName}
      secondaryText={calculateTimeAgo(version.last_saved_at)}
      onClick={() => onClick(version.id)}
    />
  );
});
