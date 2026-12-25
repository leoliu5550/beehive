/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TGitlabConnection, TGitlabProjectSync } from "@plane/types";
// components
import { WorkspaceChangesLog } from "@/components/workspace/changes-log";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useGitlabConnection, useGitlabProjectSync } from "@/hooks/use-gitlab";
import { useWorkspaceChanges } from "@/hooks/use-workspace-roles";
// local imports
import { GitlabConnectionForm } from "./connection-form";
import { GitlabConnectionSettings } from "./connection-settings";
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

function GitlabEmptyState(props: { title: string; description: string }) {
  return (
    <EmptyStateCompact {...props} assetKey="link" rootClassName="rounded-lg border border-subtle bg-surface-1 py-10" />
  );
}

export const GitlabProjectSyncRoot = observer(function GitlabProjectSyncRoot(props: Props) {
  const { workspaceSlug, projectId } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { getProjectAbilities } = useUserPermissions();
  // data
  const {
    data: connection,
    error: connectionError,
    mutate: mutateConnection,
  } = useGitlabConnection(workspaceSlug, projectId);
  const { data: sync, error: syncError, mutate: mutateSync } = useGitlabProjectSync(workspaceSlug, projectId);
  const { mutate: refreshLog } = useWorkspaceChanges(workspaceSlug, "gitlab", projectId);
  // derived values
  const { canManageGitlab } = getProjectAbilities(workspaceSlug, projectId);

  const handleConnectionChange = (changed: TGitlabConnection | null) => {
    void mutateConnection(changed, { revalidate: false });
    // disconnecting stops the sync, and another server is not linked yet
    void mutateSync();
    void refreshLog();
  };

  const handleSyncChange = async (changed: TGitlabProjectSync) => {
    void refreshLog();
    await mutateSync(changed, { revalidate: false });
  };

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

  const renderReadOnly = () => {
    if (!connection)
      return (
        <GitlabEmptyState
          title={t("project_settings.gitlab.no_connection.title")}
          description={t("project_settings.gitlab.no_connection.description")}
        />
      );
    if (!sync)
      return (
        <GitlabEmptyState
          title={t("project_settings.gitlab.not_linked.title")}
          description={t("project_settings.gitlab.not_linked.description")}
        />
      );
    const settings = [
      { label: t("project_settings.gitlab.confidential.label"), isOn: sync.include_confidential },
      { label: t("project_settings.gitlab.new_items.label"), isOn: sync.sync_new_items_by_default },
    ];
    return (
      <>
        <div className="flex max-w-200 flex-col gap-4">
          <p className="text-body-sm-regular text-secondary">{t("project_settings.gitlab.who_can_change")}</p>
          <GitlabSyncStatus workspaceSlug={workspaceSlug} projectId={projectId} sync={sync} />
          <dl className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
            {settings.map(({ label, isOn }) => (
              <div key={label} className="flex items-center justify-between gap-4 px-4 py-3 text-body-sm-regular">
                <dt className="text-primary">{label}</dt>
                <dd className="shrink-0 text-secondary">
                  {isOn ? t("project_settings.gitlab.on") : t("project_settings.gitlab.off")}
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <GitlabStateLabels workspaceSlug={workspaceSlug} projectId={projectId} sync={sync} isReadOnly />
      </>
    );
  };

  const renderSettings = () => {
    if (!connection)
      return (
        <div className="max-w-200">
          <GitlabConnectionForm
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            connection={null}
            onSaved={handleConnectionChange}
          />
        </div>
      );
    return (
      <>
        {sync && (
          <GitlabSyncStatus
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            sync={sync}
            onStopped={() => void handleSyncChange({ ...sync, is_active: false })}
          />
        )}
        {sync && (
          <GitlabNewItemsDefault
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            sync={sync}
            onSaved={handleSyncChange}
          />
        )}
        <GitlabSyncSettingsForm
          // the projects and groups of one server are not those of another
          key={`${connection.url}_${sync?.id}`}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          sync={sync}
          onSaved={(saved) => void handleSyncChange(saved)}
        />
        {sync && (
          <GitlabStateLabels
            // what was chosen from the labels of one source does not apply to another
            key={`${connection.url}_${sync.source_type}_${sync.source_id}`}
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            sync={sync}
            onSaved={() => void refreshLog()}
          />
        )}
      </>
    );
  };

  return (
    <div className="flex flex-col gap-8">
      {connection && (
        <GitlabConnectionSettings
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          connection={connection}
          isReadOnly={!canManageGitlab}
          onChanged={handleConnectionChange}
        />
      )}
      {canManageGitlab ? renderSettings() : renderReadOnly()}
      <WorkspaceChangesLog
        workspaceSlug={workspaceSlug}
        topic="gitlab"
        projectId={projectId}
        description={t("project_settings.gitlab.log_description")}
      />
    </div>
  );
});
