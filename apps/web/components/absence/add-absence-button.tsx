/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
// local imports
import { AbsenceDialog } from "./absence-dialog";

type Props = {
  workspaceSlug: string;
  memberId: string;
  /** Looks like a link with these classes, for headings that have links next to them. */
  linkClassName?: string;
};

/** Opens the dialog for a new absence. */
export function AddAbsenceButton(props: Props) {
  const { workspaceSlug, memberId, linkClassName } = props;
  // states
  const [isOpen, setIsOpen] = useState(false);
  // plane hooks
  const { t } = useTranslation();

  return (
    <>
      {linkClassName ? (
        <button type="button" className={linkClassName} onClick={() => setIsOpen(true)}>
          {t("absence.add")}
        </button>
      ) : (
        <Button variant="secondary" size="md" stretch="auto" label={t("absence.add")} onClick={() => setIsOpen(true)} />
      )}
      {isOpen && <AbsenceDialog workspaceSlug={workspaceSlug} memberId={memberId} onClose={() => setIsOpen(false)} />}
    </>
  );
}
