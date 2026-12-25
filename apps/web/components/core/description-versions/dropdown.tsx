/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { Menu, MenuContent, MenuGroup, MenuLabel, MenuTrigger } from "@makeplane/propel/components/menu";
import { ChevronDownOutline, HistoryOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TDescriptionVersion } from "@plane/types";
import { calculateTimeAgo, cn } from "@plane/utils";
// hooks
import { useUserDetails } from "@/hooks/use-user-details";
// local imports
import { DescriptionVersionsDropdownItem } from "./dropdown-item";

type Props = {
  disabled: boolean;
  onVersionClick: (versionId: string) => void;
  versions: TDescriptionVersion[] | undefined;
};

export const DescriptionVersionsDropdown = observer(function DescriptionVersionsDropdown(props: Props) {
  const { disabled, onVersionClick, versions } = props;
  // derived values
  const latestVersion = versions?.[0];
  const latestVersionOwner = useUserDetails(latestVersion?.owned_by, latestVersion?.owned_by_detail);
  // translation
  const { t } = useTranslation();
  // nothing to say while nobody has edited the description
  if (!latestVersion) return null;

  const time = calculateTimeAgo(latestVersion.created_at);
  // nobody is named when it is not known who edited
  const editedText = latestVersion.owned_by
    ? t("description_versions.edited_by_at", {
        name: latestVersionOwner?.display_name || t("common.deactivated_user"),
        time,
      })
    : t("description_versions.edited_at", { time });

  return (
    <Menu>
      <MenuTrigger
        disabled={disabled}
        render={
          <button
            type="button"
            className={cn(
              "flex h-7 items-center justify-between gap-1.5 rounded-md bg-layer-transparent px-2 text-body-sm-regular whitespace-nowrap text-primary transition-colors outline-none",
              disabled ? "cursor-not-allowed text-disabled" : "cursor-pointer hover:bg-layer-transparent-hover"
            )}
          />
        }
      >
        <div className="flex items-center gap-1 text-tertiary">
          <span className="grid size-4 flex-shrink-0 place-items-center">
            <HistoryOutline className="size-3.5" />
          </span>
          <p className="text-caption-sm-regular">{editedText}</p>
        </div>
        {!disabled && <ChevronDownOutline className="size-4 flex-shrink-0" />}
      </MenuTrigger>
      <MenuContent side="bottom" align="end">
        <MenuGroup>
          <MenuLabel>{t("description_versions.previously_edited_by")}</MenuLabel>
          {versions?.map((version) => (
            <DescriptionVersionsDropdownItem key={version.id} onClick={onVersionClick} version={version} />
          ))}
        </MenuGroup>
      </MenuContent>
    </Menu>
  );
});
