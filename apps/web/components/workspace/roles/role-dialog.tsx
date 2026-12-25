/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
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
import { InputField } from "@makeplane/propel/components/input-field";
import { TextAreaField } from "@makeplane/propel/components/text-area-field";
// plane imports
import {
  WORKSPACE_RIGHT_KEYS,
  WORKSPACE_RIGHTS,
  WORKSPACE_ROLE_DESCRIPTION_MAX_LENGTH,
  WORKSPACE_ROLE_NAME_MAX_LENGTH,
} from "@plane/constants";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { getRightsThatNeed, getRoleName, toggleRight } from "@plane/services";
import type { TWorkspaceRight, TWorkspaceRole } from "@plane/types";
// hooks
import { usePermissionErrorMessage, workspaceRoleService } from "@/hooks/use-workspace-roles";

type Props = {
  workspaceSlug: string;
  /** Whether groups of the Active Directory say who is where, so that the right to join has limits. */
  isDirectoryEnabled: boolean;
  /** The role to change, `null` for a new one. */
  role: TWorkspaceRole | null;
  onSaved: () => void;
  onClose: () => void;
};

/** Names a role and chooses what it allows. */
export function WorkspaceRoleDialog(props: Props) {
  const { workspaceSlug, isDirectoryEnabled, role, onSaved, onClose } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const getErrorMessage = usePermissionErrorMessage();
  // derived values
  const shownName = role ? getRoleName(role, t) : "";
  // states
  const [name, setName] = useState(shownName);
  const [description, setDescription] = useState(role?.description ?? "");
  const [rights, setRights] = useState<TWorkspaceRight[]>(role?.rights ?? []);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // derived values
  const canSubmit = name.trim() !== "" && !isSubmitting;

  const submit = async () => {
    setIsSubmitting(true);
    setError(null);
    // a prepared role keeps its translated name until somebody gives it another one
    const newName = role?.key && name.trim() === shownName ? role.name : name.trim();
    const payload = { name: newName, description: description.trim(), rights };
    try {
      if (role) await workspaceRoleService.update(workspaceSlug, role.id, payload);
      else await workspaceRoleService.create(workspaceSlug, payload);
      setToast({ type: "success", title: t("workspace_settings.settings.roles.saved") });
      onSaved();
      onClose();
    } catch (err) {
      setError(getErrorMessage(err));
      setIsSubmitting(false);
    }
  };

  const getHint = (right: TWorkspaceRight): string | undefined => {
    const { needs } = WORKSPACE_RIGHTS[right];
    const neededBy = getRightsThatNeed(rights, right);
    if (neededBy.length > 0)
      return t("workspace_settings.settings.roles.needed_by", { right: t(WORKSPACE_RIGHTS[neededBy[0]].i18n_title) });
    if (needs && !rights.includes(right))
      return t("workspace_settings.settings.roles.needs", { right: t(WORKSPACE_RIGHTS[needs].i18n_title) });
    return undefined;
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !isSubmitting) onClose();
      }}
    >
      <DialogContent size="sm">
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(e) => {
            e.preventDefault();
            if (canSubmit) void submit();
          }}
        >
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>
                  {role
                    ? t("workspace_settings.settings.roles.edit_title")
                    : t("workspace_settings.settings.roles.create")}
                </DialogTitle>
                <DialogDescription>{t("workspace_settings.settings.roles.dialog_description")}</DialogDescription>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-5">
                {error && <Banner placement="inline" variant="danger" title={error} />}
                <InputField
                  size="lg"
                  orientation="vertical"
                  name="role-name"
                  label={t("workspace_settings.settings.roles.name")}
                  required
                  value={name}
                  maxLength={WORKSPACE_ROLE_NAME_MAX_LENGTH}
                  onValueChange={setName}
                  disabled={isSubmitting}
                />
                <TextAreaField
                  size="lg"
                  name="role-description"
                  label={t("common.description")}
                  value={description}
                  maxLength={WORKSPACE_ROLE_DESCRIPTION_MAX_LENGTH}
                  onChange={(e) => setDescription(e.target.value)}
                  autoResize
                  maxRows={6}
                  disabled={isSubmitting}
                />
                <fieldset className="flex flex-col gap-4">
                  <legend className="mb-3 text-body-sm-medium text-primary">
                    {t("workspace_settings.settings.roles.rights_label")}
                  </legend>
                  {WORKSPACE_RIGHT_KEYS.map((right) => {
                    const hint = getHint(right);
                    return (
                      <CheckboxField
                        key={right}
                        size="lg"
                        name={right}
                        label={t(WORKSPACE_RIGHTS[right].i18n_title)}
                        // propel sets its own `hint` below the checkbox instead of below the text
                        description={
                          <>
                            {t(WORKSPACE_RIGHTS[right].i18n_description)}
                            {right === "projects.join" && isDirectoryEnabled && (
                              <span className="mt-1 block text-secondary">
                                {t("workspace_settings.settings.directory.groups_decide_projects")}
                              </span>
                            )}
                            {hint && <span className="mt-1 block text-secondary">{hint}</span>}
                          </>
                        }
                        checked={rights.includes(right)}
                        onCheckedChange={(isChecked) => setRights(toggleRight(rights, right, isChecked))}
                        disabled={isSubmitting}
                      />
                    );
                  })}
                </fieldset>
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              label={t("cancel")}
              onClick={onClose}
              disabled={isSubmitting}
            />
            <Button
              type="submit"
              variant="primary"
              size="md"
              stretch="auto"
              label={t("save")}
              loading={isSubmitting}
              disabled={!canSubmit}
            />
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
}
