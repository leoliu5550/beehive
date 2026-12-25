/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
// plane imports
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
// hooks
import { usePermissionErrorMessage } from "@/hooks/use-workspace-roles";

type Props = {
  title: string;
  description?: string;
  isLoading?: boolean;
  /** Only when there is nothing to show because of it. */
  error?: unknown;
  errorTitle?: string;
  onRetry?: () => void;
  onClose: () => void;
  children: ReactNode;
};

/** Something to read, with the state of loading it. */
export function DirectoryInfoDialog(props: Props) {
  const { title, description, isLoading, error, errorTitle, onRetry, onClose, children } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const getErrorMessage = usePermissionErrorMessage();

  const renderContent = () => {
    if (error)
      return (
        <div role="alert">
          <Banner
            placement="inline"
            variant="danger"
            title={errorTitle}
            description={getErrorMessage(error)}
            actions={
              <Button variant="secondary" size="md" stretch="auto" label={t("common.retry")} onClick={onRetry} />
            }
          />
        </div>
      );
    if (isLoading)
      return (
        <Loader className="flex flex-col gap-2">
          {["a", "b", "c"].map((key) => (
            <Loader.Item key={key} height="40px" />
          ))}
        </Loader>
      );
    return children;
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="sm">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{title}</DialogTitle>
              {description && <DialogDescription>{description}</DialogDescription>}
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>{renderContent()}</DialogBody>
        </DialogMain>
        <DialogActions>
          <Button variant="secondary" size="md" stretch="auto" label={t("close")} onClick={onClose} />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
