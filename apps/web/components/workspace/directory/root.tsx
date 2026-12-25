/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import { Badge } from "@makeplane/propel/components/badge";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { GroupSyncOutline } from "@makeplane/propel/icons";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import {
  areMappingsEqual,
  getDirectoryErrorText,
  getDirectoryPayload,
  getDirectoryRoleKey,
  getDirectoryRoleName,
  getRunSummary,
} from "@plane/services";
import type {
  TDirectoryGroup,
  TDirectoryMapping,
  TDirectoryPreview,
  TDirectoryRole,
  TDirectoryStatus,
} from "@plane/types";
// components
import { DirectoryGroupRows } from "@/components/directory/group-rows";
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useDateTimeFormat } from "@/hooks/use-date-time-format";
import { directoryService, useDirectory } from "@/hooks/use-directory";
import { usePermissionErrorMessage, useWorkspaceChanges, useWorkspaceRoles } from "@/hooks/use-workspace-roles";
// local imports
import { DirectoryPreviewDialog } from "./preview-dialog";
import { DirectoryRunsSection } from "./runs-section";
import { DirectorySkippedList } from "./skipped-list";

const KEY = "workspace_settings.settings.directory";

type Props = { workspaceSlug: string };

/** Which groups of the Active Directory give which role in the workspace, and the state of the sync. */
export const WorkspaceDirectoryRoot = observer(function WorkspaceDirectoryRoot(props: Props) {
  const { workspaceSlug } = props;
  // states
  /** The chosen groups until they are saved. */
  const [draft, setDraft] = useState<TDirectoryMapping<TDirectoryRole>[] | null>(null);
  const [preview, setPreview] = useState<TDirectoryPreview | null>(null);
  const [isTurningOff, setIsTurningOff] = useState(false);
  const [pending, setPending] = useState<"preview" | "save" | "sync" | null>(null);
  // refs
  const lastRunRef = useRef<string | null | undefined>(undefined);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { data: currentUser } = useUser();
  const { fetchUserWorkspaceInfo } = useUserPermissions();
  const {
    workspace: { fetchWorkspaceMembers },
  } = useMember();
  // hooks
  const formatDateTime = useDateTimeFormat();
  const getErrorMessage = usePermissionErrorMessage();
  // data
  const { data: directory, error, mutate } = useDirectory(workspaceSlug);
  const { data: customRoles, error: rolesError, mutate: mutateRoles } = useWorkspaceRoles(workspaceSlug);
  const { mutate: refreshLog } = useWorkspaceChanges(workspaceSlug, "roles");
  // derived values
  const lastRun = directory && directory.status !== "running" ? directory.last_run_at : undefined;

  // a finished sync changes who is in the workspace, what the user may do, and the log
  useEffect(() => {
    if (lastRun === undefined) return;
    const isFirst = lastRunRef.current === undefined;
    const isSame = lastRunRef.current === lastRun;
    lastRunRef.current = lastRun;
    if (isFirst || isSame) return;
    void Promise.allSettled([fetchUserWorkspaceInfo(workspaceSlug), fetchWorkspaceMembers(workspaceSlug)]);
    void refreshLog();
  }, [lastRun, workspaceSlug, fetchUserWorkspaceInfo, fetchWorkspaceMembers, refreshLog]);

  if ((!directory && error) || (!customRoles && rolesError))
    return (
      <Banner
        placement="inline"
        variant="danger"
        title={t(`${KEY}.load_error`)}
        actions={
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label={t("common.retry")}
            onClick={() => {
              void mutate();
              void mutateRoles();
            }}
          />
        }
      />
    );
  if (!directory || !customRoles)
    return (
      <Loader>
        <Loader.Item height="240px" />
      </Loader>
    );

  const { enabled, status, last_run_at, last_success_at, last_run, skipped } = directory;
  const isRunning = status === "running";
  const mappings = draft ?? directory.mappings;
  const roles: TDirectoryRole[] = [
    { kind: "admin" },
    ...customRoles.map(({ id }) => ({ kind: "custom" as const, custom_role: id })),
    { kind: "member" },
    { kind: "guest" },
  ];
  const rows = roles.map((role) => ({
    key: getDirectoryRoleKey(role),
    role,
    title: getDirectoryRoleName(role, t, customRoles),
    groups: mappings.find((mapping) => getDirectoryRoleKey(mapping.role) === getDirectoryRoleKey(role))?.groups ?? [],
  }));
  const hasGroups = rows.some(({ groups }) => groups.length > 0);
  const isDirty = draft !== null && !areMappingsEqual(draft, directory.mappings, getDirectoryRoleKey);
  const errorText = directory.error && (getDirectoryErrorText(directory.error, t) ?? t(`${KEY}.errors.FAILED`));

  const handleChange = (key: string, groups: TDirectoryGroup[]) =>
    setDraft(rows.map((row) => ({ role: row.role, groups: row.key === key ? groups : row.groups })));

  /** Does one thing after the other, and says so when it did not work. */
  const run = async (kind: NonNullable<typeof pending>, errorTitle: string, action: () => Promise<void>) => {
    setPending(kind);
    try {
      await action();
    } catch (err) {
      setToast({ type: "error", title: errorTitle, message: getErrorMessage(err) });
    } finally {
      setPending(null);
    }
  };

  const handlePreview = () =>
    run("preview", t("toast.error"), async () =>
      setPreview(await directoryService.preview(workspaceSlug, getDirectoryPayload(mappings)))
    );

  /** Without groups, the saved ones stay, and so does what was not saved yet. */
  const save = (isEnabled: boolean, saved?: TDirectoryStatus["mappings"]) =>
    run("save", t(`${KEY}.save_error`), async () => {
      const response = await directoryService.update(workspaceSlug, {
        enabled: isEnabled,
        ...(saved && { mappings: getDirectoryPayload(saved) }),
      });
      await mutate(response, { revalidate: false });
      setPreview(null);
      setIsTurningOff(false);
      if (saved) setDraft(null);
      setToast({ type: "success", title: t(`${KEY}.saved`) });
      void fetchUserWorkspaceInfo(workspaceSlug).catch(() => {});
      void refreshLog();
    });

  const handleSync = () =>
    run("sync", t("toast.error"), async () => {
      await directoryService.sync(workspaceSlug);
      await mutate();
    });

  const getStatusText = () => {
    if (isRunning) return t(`${KEY}.running`);
    if (!enabled) return t(`${KEY}.off_description`);
    const time = status === "failed" ? last_success_at : last_run_at;
    return time ? t(`${KEY}.last_sync`, { time: formatDateTime(time) }) : t(`${KEY}.never_synced`);
  };

  return (
    <>
      {preview && (
        <DirectoryPreviewDialog
          preview={preview}
          isEnabled={enabled}
          customRoles={customRoles}
          currentUserEmail={currentUser?.email}
          isSaving={pending === "save"}
          onConfirm={() => void save(true, mappings)}
          onClose={() => setPreview(null)}
        />
      )}
      <ConfirmDialog
        variant="warning"
        isOpen={isTurningOff}
        handleClose={() => setIsTurningOff(false)}
        handleSubmit={() => save(false)}
        isSubmitting={pending === "save"}
        title={t(`${KEY}.turn_off.title`)}
        content={t(`${KEY}.turn_off.description`)}
        primaryButtonText={{ default: t(`${KEY}.turn_off.button`), loading: t("saving") }}
      />
      <section className="flex flex-col gap-4">
        <SettingsBoxedControlItem
          icon={<GroupSyncOutline className="size-5 text-icon-secondary" />}
          title={t(`${KEY}.title`)}
          titleAccessory={
            <Badge
              size="sm"
              variant={enabled ? "success" : "neutral"}
              label={enabled ? t("project_settings.gitlab.on") : t("project_settings.gitlab.off")}
            />
          }
          description={
            <>
              {getStatusText()}
              {/* what went wrong is said below, and in the history */}
              {last_run?.status === "done" && (
                <span className="block">
                  {t(`${KEY}.runs.last`, {
                    time: formatDateTime(last_run.started_at),
                    summary: getRunSummary(last_run.counts, t),
                  })}
                </span>
              )}
            </>
          }
          control={
            enabled ? (
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  label={t("project_settings.gitlab.run")}
                  loading={isRunning || pending === "sync"}
                  disabled={pending !== null}
                  onClick={() => void handleSync()}
                />
                <Button
                  variant="danger-outline"
                  size="md"
                  stretch="auto"
                  label={t(`${KEY}.turn_off.button`)}
                  disabled={pending !== null}
                  onClick={() => setIsTurningOff(true)}
                />
              </div>
            ) : undefined
          }
        />
        {enabled && errorText && (
          <Banner placement="inline" variant="danger" title={t(`${KEY}.last_sync_failed`)} description={errorText} />
        )}
        {enabled && <DirectorySkippedList skipped={skipped} />}
      </section>
      <section className="flex flex-col gap-4">
        <SettingsHeading variant="h5" title={t(`${KEY}.groups_title`)} description={t(`${KEY}.groups_description`)} />
        <DirectoryGroupRows
          workspaceSlug={workspaceSlug}
          rows={rows}
          onChange={handleChange}
          disabled={pending === "save"}
        />
        <div className="flex flex-wrap items-center gap-2">
          {(!enabled || isDirty) && (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={enabled ? t(`${KEY}.preview_changes`) : t(`${KEY}.preview_enable`)}
              loading={pending === "preview"}
              disabled={!hasGroups || pending !== null}
              onClick={() => void handlePreview()}
            />
          )}
          {!enabled && isDirty && (
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              label={t(`${KEY}.save_only`)}
              loading={pending === "save"}
              disabled={pending !== null}
              onClick={() => void save(false, mappings)}
            />
          )}
          {isDirty && (
            <Button
              variant="ghost"
              size="md"
              stretch="auto"
              label={t("discard")}
              disabled={pending !== null}
              onClick={() => setDraft(null)}
            />
          )}
        </div>
      </section>
      <DirectoryRunsSection workspaceSlug={workspaceSlug} lastRunId={last_run?.id} />
    </>
  );
});
