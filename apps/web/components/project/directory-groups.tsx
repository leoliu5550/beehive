/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
import {
  DialogActions,
  DialogBody,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Banner } from "@makeplane/propel/components/banner";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
// components
import { DirectoryGroupRows } from "@/components/directory/group-rows";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useProjectDirectoryForm } from "@/hooks/use-directory";

const KEY = "workspace_settings.settings.directory.project";

type TFormProps = {
  workspaceSlug: string;
  projectId: string;
  /** What to say when the groups could not be saved. */
  saveErrorTitle: string;
  form: ReturnType<typeof useProjectDirectoryForm>;
  canEdit: boolean;
};

function ProjectDirectoryFields(props: TFormProps) {
  const { workspaceSlug, projectId, saveErrorTitle, form, canEdit } = props;
  // plane hooks
  const { t } = useTranslation();

  if (form.error)
    return (
      <Banner
        placement="inline"
        variant="danger"
        title={t("workspace_settings.settings.directory.load_error")}
        actions={<Button variant="secondary" size="md" stretch="auto" label={t("common.retry")} onClick={form.retry} />}
      />
    );
  if (form.isLoading)
    return (
      <Loader>
        <Loader.Item height="200px" />
      </Loader>
    );
  return (
    <div className="flex flex-col gap-2">
      {form.saveError && (
        <div role="alert">
          <Banner placement="inline" variant="danger" title={saveErrorTitle} description={form.saveError} />
        </div>
      )}
      <DirectoryGroupRows
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        rows={form.rows}
        onChange={canEdit ? form.change : undefined}
        disabled={form.isSaving}
      />
      {form.isLeadMissing && (
        <p className="text-body-xs-regular text-danger-primary">
          {t("workspace_settings.settings.directory.errors.NO_LEAD_GROUP")}
        </p>
      )}
    </div>
  );
}

type Props = {
  workspaceSlug: string;
  projectId: string;
};

/** The groups of the Active Directory that say who is in the project. */
export const ProjectDirectorySection = observer(function ProjectDirectorySection(props: Props) {
  const { workspaceSlug, projectId } = props;
  // states
  const [isConfirming, setIsConfirming] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { canManageDirectoryGroups } = useUserPermissions();
  // form
  const form = useProjectDirectoryForm(workspaceSlug, projectId);
  // derived values
  const canEdit = canManageDirectoryGroups(workspaceSlug);

  // nothing to read, and nothing to choose
  if (!canEdit && !form.hasGroups) return null;

  return (
    <section className="flex flex-col gap-4 py-6">
      <ConfirmDialog
        variant="warning"
        isOpen={isConfirming}
        handleClose={() => setIsConfirming(false)}
        handleSubmit={async () => {
          await form.save();
          setIsConfirming(false);
        }}
        isSubmitting={form.isSaving}
        title={t(`${KEY}.confirm_title`)}
        content={form.hasGroups ? t(`${KEY}.confirm_description`) : t(`${KEY}.remove_description`)}
        primaryButtonText={{ default: t("save"), loading: t("saving") }}
      />
      <SettingsHeading
        variant="h5"
        title={t("workspace_settings.settings.directory.title")}
        description={t(`${KEY}.description`)}
      />
      <ProjectDirectoryFields
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        saveErrorTitle={t("workspace_settings.settings.directory.save_error")}
        form={form}
        canEdit={canEdit}
      />
      {form.isDirty && (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={t("save")}
            loading={form.isSaving}
            disabled={form.isLeadMissing}
            onClick={() => setIsConfirming(true)}
          />
          <Button
            variant="ghost"
            size="md"
            stretch="auto"
            label={t("discard")}
            disabled={form.isSaving}
            onClick={form.discard}
          />
        </div>
      )}
    </section>
  );
});

type TStepProps = Props & {
  /** Called once the groups are saved, or the question is skipped. */
  onNext: () => void;
};

/** Asks, as the last step of creating a project, for the groups. Before that, its creator still has to be in it. */
export function ProjectDirectoryStep(props: TStepProps) {
  const { workspaceSlug, projectId, onNext } = props;
  // plane hooks
  const { t } = useTranslation();
  // form
  const form = useProjectDirectoryForm(workspaceSlug, projectId);

  return (
    <>
      <DialogMain>
        <DialogHeader>
          <DialogHeading>
            <DialogTitle>{t("workspace_settings.settings.directory.title")}</DialogTitle>
            <DialogDescription>{t(`${KEY}.step_description`)}</DialogDescription>
          </DialogHeading>
        </DialogHeader>
        <DialogBody tabIndex={0}>
          <ProjectDirectoryFields
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            saveErrorTitle={t(`${KEY}.created_without_groups`)}
            form={form}
            canEdit
          />
        </DialogBody>
      </DialogMain>
      <DialogActions>
        <Button
          variant="secondary"
          size="md"
          stretch="auto"
          label={t("project_settings.gitlab.create_step.skip")}
          onClick={onNext}
          disabled={form.isSaving}
        />
        <Button
          variant="primary"
          size="md"
          stretch="auto"
          label={t("save")}
          onClick={async () => {
            if (await form.save()) onNext();
          }}
          loading={form.isSaving}
          disabled={!form.isDirty || form.isLeadMissing}
        />
      </DialogActions>
    </>
  );
}
