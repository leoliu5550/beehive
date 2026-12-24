/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TGitlabProjectSync } from "@plane/types";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useGitlabConnection, useGitlabProjectSync } from "@/hooks/use-gitlab";
// local imports
import { GitlabLoadError } from "./load-error";
import { GitlabNewItemsDefault } from "./new-items-default";
import { GitlabStateLabels } from "./state-labels";
import { GitlabSyncFields } from "./sync-fields";
import { GitlabSyncStatus } from "./sync-status";
import { useGitlabSyncForm } from "./use-sync-form";

type Props = {
  workspaceSlug: string;
  projectId: string;
};

type SettingsFormProps = Props & {
  sync: TGitlabProjectSync | null;
  onSaved: (sync: TGitlabProjectSync) => void;
};

function GitlabSyncSettingsForm(props: SettingsFormProps) {
  const { sync } = props;
  // states
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // form
  const form = useGitlabSyncForm(props);

  return (
    <form
      className="flex max-w-200 flex-col gap-6"
      onSubmit={(e) => {
        e.preventDefault();
        if (!form.canSubmit) return;
        if (form.isSourceChanged) setIsConfirmOpen(true);
        else void form.submit();
      }}
    >
      <ConfirmDialog
        variant="warning"
        isOpen={isConfirmOpen}
        handleClose={() => setIsConfirmOpen(false)}
        handleSubmit={async () => {
          await form.submit();
          setIsConfirmOpen(false);
        }}
        isSubmitting={form.isSubmitting}
        title={t("project_settings.gitlab.change_source.title")}
        content={t("project_settings.gitlab.change_source.description")}
        primaryButtonText={{
          default: t("project_settings.gitlab.change_source.button"),
          loading: t("project_settings.gitlab.change_source.loading"),
        }}
      />
      <GitlabSyncFields form={form} />
      <div>
        <Button
          type="submit"
          variant="primary"
          size="md"
          stretch="auto"
          label={sync?.is_active ? t("save_changes") : t("project_settings.gitlab.start")}
          loading={form.isSubmitting}
          disabled={!form.canSubmit}
        />
      </div>
    </form>
  );
}

export const GitlabProjectSyncRoot = observer(function GitlabProjectSyncRoot(props: Props) {
  const { workspaceSlug, projectId } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  // data
  const { data: connection, error: connectionError, mutate: mutateConnection } = useGitlabConnection(workspaceSlug);
  const { data: sync, error: syncError, mutate: mutateSync } = useGitlabProjectSync(workspaceSlug, projectId);
  // derived values
  const isWorkspaceAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);

  if (connection === null)
    return (
      <EmptyStateCompact
        assetKey="link"
        title={t("project_settings.gitlab.no_connection.title")}
        description={
          isWorkspaceAdmin
            ? t("project_settings.gitlab.no_connection.admin_description")
            : t("project_settings.gitlab.no_connection.member_description")
        }
        customButton={
          isWorkspaceAdmin ? (
            <div className="flex justify-center">
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                nativeButton={false}
                render={<Link href={`/${workspaceSlug}/settings/gitlab`} />}
                label={t("project_settings.gitlab.no_connection.action")}
              />
            </div>
          ) : undefined
        }
        rootClassName="rounded-lg border border-subtle bg-surface-1 py-10"
      />
    );

  if (connection === undefined || sync === undefined) {
    const error = connectionError ?? syncError;
    if (error)
      return (
        <GitlabLoadError
          title={t("project_settings.gitlab.load_error")}
          error={error}
          onRetry={() => {
            void mutateConnection();
            void mutateSync();
          }}
        />
      );
    return (
      <Loader className="flex flex-col gap-4">
        <Loader.Item height="72px" />
        <Loader.Item height="240px" />
      </Loader>
    );
  }

  if (!sync && !isWorkspaceAdmin)
    return (
      <EmptyStateCompact
        assetKey="link"
        title={t("project_settings.gitlab.not_linked.title")}
        description={t("project_settings.gitlab.not_linked.description")}
        rootClassName="rounded-lg border border-subtle bg-surface-1 py-10"
      />
    );

  return (
    <div className="flex flex-col gap-8">
      {sync && (
        <GitlabSyncStatus
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          sync={sync}
          onStopped={() => void mutateSync({ ...sync, is_active: false })}
        />
      )}
      {sync && (
        <GitlabNewItemsDefault
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          sync={sync}
          onSaved={(saved) => mutateSync(saved, { revalidate: false })}
        />
      )}
      <GitlabSyncSettingsForm
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        sync={sync}
        onSaved={(saved) => void mutateSync(saved, { revalidate: false })}
      />
      {sync && (
        <GitlabStateLabels
          // what was chosen from the labels of one source does not apply to another
          key={`${sync.source_type}_${sync.source_id}`}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          sync={sync}
        />
      )}
    </div>
  );
});
