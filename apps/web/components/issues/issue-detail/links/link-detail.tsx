/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { DeleteOutline, EditOutline, NewTabOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { getIconForLink, copyTextToClipboard, calculateTimeAgo } from "@plane/utils";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { usePlatformOS } from "@/hooks/use-platform-os";
// types
import type { TLinkOperationsModal } from "./create-update-link-modal";

export type TIssueLinkDetail = {
  linkId: string;
  linkOperations: TLinkOperationsModal;
  isNotAllowed: boolean;
};

export function IssueLinkDetail(props: TIssueLinkDetail) {
  // props
  const { linkId, linkOperations, isNotAllowed } = props;
  // translation
  const { t } = useTranslation();
  // hooks
  const {
    toggleIssueLinkModal: toggleIssueLinkModalStore,
    link: { getLinkById },
    setIssueLinkData,
  } = useIssueDetail();
  const { getUserDetails } = useMember();
  const { isMobile } = usePlatformOS();
  const linkDetail = getLinkById(linkId);
  if (!linkDetail) return <></>;

  const Icon = getIconForLink(linkDetail.url);

  const toggleIssueLinkModal = (modalToggle: boolean) => {
    toggleIssueLinkModalStore(modalToggle);
    setIssueLinkData(linkDetail);
  };

  const createdByDetails = getUserDetails(linkDetail.created_by_id);

  return (
    <div key={linkId}>
      <div className="relative flex flex-col rounded-md bg-surface-2 p-2.5">
        <div className="flex w-full items-start justify-between gap-2">
          <button
            type="button"
            className="flex min-w-0 grow cursor-pointer items-start gap-2 truncate text-left"
            onClick={() => {
              copyTextToClipboard(linkDetail.url);
              setToast({
                type: "success",
                title: t("common.link_copied"),
                message: t("common.link_copied_to_clipboard"),
              });
            }}
          >
            <span className="py-1">
              <Icon className="size-3 flex-shrink-0 stroke-2 text-tertiary group-hover:text-primary" />
            </span>
            <Tooltip
              label={linkDetail.title && linkDetail.title !== "" ? linkDetail.title : linkDetail.url}
              layout="stacked"
              disabled={isMobile}
            >
              <span className="truncate text-caption-sm-regular">
                {linkDetail.title && linkDetail.title !== "" ? linkDetail.title : linkDetail.url}
              </span>
            </Tooltip>
          </button>

          {!isNotAllowed && (
            <div className="z-[1] flex flex-shrink-0 items-center gap-2">
              <button
                type="button"
                aria-label={t("common.edit")}
                className="flex items-center justify-center p-1 hover:bg-layer-1"
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  toggleIssueLinkModal(true);
                }}
              >
                <EditOutline className="h-3 w-3 text-secondary" />
              </button>
              <a
                href={linkDetail.url}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={t("open_in_new_tab")}
                className="flex items-center justify-center p-1 hover:bg-layer-1"
              >
                <NewTabOutline className="h-3 w-3 text-secondary" />
              </a>
              <button
                type="button"
                aria-label={t("common.remove")}
                className="flex items-center justify-center p-1 hover:bg-layer-1"
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  linkOperations.remove(linkDetail.id);
                }}
              >
                <DeleteOutline className="h-3 w-3" />
              </button>
            </div>
          )}
        </div>

        <div className="px-5">
          <p className="mt-0.5 stroke-[1.5] text-caption-sm-regular text-tertiary">
            {createdByDetails
              ? t("issue.link_added_by", {
                  time: calculateTimeAgo(linkDetail.created_at),
                  name: createdByDetails.is_bot
                    ? t("common.bot_name", { name: createdByDetails.first_name })
                    : createdByDetails.display_name,
                })
              : calculateTimeAgo(linkDetail.created_at)}
          </p>
        </div>
      </div>
    </div>
  );
}
