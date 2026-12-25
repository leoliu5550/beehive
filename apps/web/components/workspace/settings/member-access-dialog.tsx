/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Logo } from "@plane/blocks/emoji-icon-picker";
import { useTranslation } from "@plane/i18n";
import { getProjectAccessName, getRoleSnapshotName, getRoleSourceText } from "@plane/services";
// components
import { DirectoryInfoDialog } from "@/components/directory/info-dialog";
// hooks
import { useMemberAccess } from "@/hooks/use-directory";

const KEY = "workspace_settings.settings.directory.access";

type Props = {
  workspaceSlug: string;
  userId: string;
  name: string;
  onClose: () => void;
};

/** What somebody is in the workspace and in each project, and which groups gave it. */
export function MemberAccessDialog(props: Props) {
  const { workspaceSlug, userId, name, onClose } = props;
  // plane hooks
  const { t } = useTranslation();
  // data
  const { data, error, isValidating, mutate } = useMemberAccess(workspaceSlug, userId);

  return (
    <DirectoryInfoDialog
      title={t(`${KEY}.title`, { name })}
      description={t(`${KEY}.description`)}
      isLoading={!data}
      error={data || isValidating ? undefined : error}
      errorTitle={t(`${KEY}.load_error`)}
      onRetry={() => void mutate()}
      onClose={onClose}
    >
      {data && (
        <div className="flex flex-col gap-6">
          <section className="flex flex-col gap-2">
            <h4 className="text-body-sm-semibold text-primary">{t("common.workspace")}</h4>
            <div className="flex flex-col gap-0.5 rounded-lg border border-subtle px-3 py-2">
              <p className="text-body-sm-medium break-words text-primary">{getRoleSnapshotName(data.workspace, t)}</p>
              <p className="text-body-xs-regular break-words text-secondary">{getRoleSourceText(data.workspace, t)}</p>
            </div>
          </section>
          <section className="flex flex-col gap-2">
            <h4 className="text-body-sm-semibold text-primary">{`${t("projects")} (${data.projects.length})`}</h4>
            {data.projects.length === 0 ? (
              <p className="text-body-sm-regular text-tertiary">{t(`${KEY}.no_projects`)}</p>
            ) : (
              <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
                {data.projects.map((project) => (
                  <li key={project.id} className="flex gap-2 px-3 py-2">
                    <span className="grid size-5 shrink-0 place-items-center" aria-hidden>
                      <Logo logo={project.logo_props} size={16} />
                    </span>
                    <div className="flex min-w-0 flex-col gap-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="min-w-0 text-body-sm-medium break-words text-primary">{project.name}</p>
                        {project.is_archived && (
                          <Badge size="sm" variant="neutral" label={t("workspace_projects.card.archived")} />
                        )}
                      </div>
                      <p className="text-body-xs-regular break-words text-primary">
                        {getProjectAccessName(project, t)}
                      </p>
                      <p className="text-body-xs-regular break-words text-secondary">{getRoleSourceText(project, t)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </DirectoryInfoDialog>
  );
}
