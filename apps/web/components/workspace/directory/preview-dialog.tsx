/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { useRef } from "react";
// plane imports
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
import { useTranslation } from "@plane/i18n";
import { getDirectoryRoleKey, getDirectoryRoleName, getRoleSnapshotName } from "@plane/services";
import type { TDirectoryPerson, TDirectoryPreview, TWorkspaceRole } from "@plane/types";
// local imports
import { DirectorySkippedList } from "./skipped-list";

const KEY = "workspace_settings.settings.directory.preview";

type TSectionProps<TPerson> = {
  title: string;
  people: TPerson[];
  /** What to say about a person besides the name and the mail address. */
  renderNote?: (person: TPerson) => ReactNode;
};

function PeopleSection<TPerson extends TDirectoryPerson>(props: TSectionProps<TPerson>) {
  const { title, people, renderNote } = props;

  if (people.length === 0) return null;
  return (
    <section className="flex flex-col gap-2">
      <h4 className="text-body-sm-semibold text-primary">{`${title} (${people.length})`}</h4>
      <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
        {people.map((person) => (
          <li key={`${person.email} ${person.name}`} className="flex flex-col gap-0.5 px-3 py-2">
            <p className="flex flex-wrap gap-x-2 text-body-sm-regular text-primary">
              <span className="break-words">{person.name}</span>
              <span className="break-all text-tertiary">{person.email}</span>
            </p>
            {renderNote?.(person)}
          </li>
        ))}
      </ul>
    </section>
  );
}

type Props = {
  preview: TDirectoryPreview;
  /** Whether the groups are already used, so that this only changes them. */
  isEnabled: boolean;
  customRoles: TWorkspaceRole[];
  /** To say it when the user would lose the access. */
  currentUserEmail: string | undefined;
  isSaving: boolean;
  onConfirm: () => void;
  onClose: () => void;
};

/** Who gets, changes and loses the access, before the groups are used. */
export function DirectoryPreviewDialog(props: Props) {
  const { preview, isEnabled, customRoles, currentUserEmail, isSaving, onConfirm, onClose } = props;
  // refs
  const cancelRef = useRef<HTMLButtonElement>(null);
  // plane hooks
  const { t } = useTranslation();
  // derived values
  // Otherwise the scroll area gets the focus, with a frame around it. `DialogContent` hands this to the popup, but its
  // type does not know it.
  const focusProps = { initialFocus: cancelRef };
  const { roles, added, changed, removed, projects, staying, skipped, has_admin } = preview;
  const separator = t("workspace_settings.changes.separator");
  const isUserRemoved = removed.some(({ email }) => email.toLowerCase() === currentUserEmail?.toLowerCase());

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !isSaving) onClose();
      }}
    >
      <DialogContent size="lg" {...focusProps}>
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t(`${KEY}.title`)}</DialogTitle>
              <DialogDescription>{t(`${KEY}.description`)}</DialogDescription>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-6">
              {!has_admin && (
                <Banner
                  placement="inline"
                  variant="danger"
                  title={t("workspace_settings.settings.directory.errors.NO_ADMIN")}
                />
              )}
              {isUserRemoved && <Banner placement="inline" variant="warning" title={t(`${KEY}.you_removed`)} />}
              {removed.length === 0 ? (
                <p className="text-body-sm-regular text-secondary">{t(`${KEY}.nobody_removed`)}</p>
              ) : (
                <PeopleSection
                  title={t(`${KEY}.removed`)}
                  people={removed}
                  renderNote={({ projects_led }) =>
                    projects_led.length > 0 && (
                      <p className="text-body-xs-regular break-words text-danger-primary">
                        {t(`${KEY}.leads`, { projects: projects_led.join(separator) })}
                      </p>
                    )
                  }
                />
              )}
              {projects.map(({ project, removed: people }) => (
                <PeopleSection
                  key={project.id}
                  title={t(`${KEY}.project_removed`, { project: project.name })}
                  people={people}
                />
              ))}
              <PeopleSection
                title={t(`${KEY}.changed`)}
                people={changed}
                renderNote={({ from, to }) => (
                  <p className="text-body-xs-regular break-words text-secondary">
                    {t(`${KEY}.from_to`, { from: getRoleSnapshotName(from, t), to: getRoleSnapshotName(to, t) })}
                  </p>
                )}
              />
              <PeopleSection title={t(`${KEY}.added`)} people={added} />
              <DirectorySkippedList skipped={skipped} />
              <section className="flex flex-col gap-2">
                <h4 className="text-body-sm-semibold text-primary">{t(`${KEY}.roles`)}</h4>
                <dl className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle">
                  {roles.map(({ role, people }) => (
                    <div key={getDirectoryRoleKey(role)} className="flex flex-col gap-0.5 px-3 py-2">
                      <dt className="text-body-sm-medium break-words text-primary">
                        {`${getDirectoryRoleName(role, t, customRoles)} (${people.length})`}
                      </dt>
                      <dd className="text-body-xs-regular break-words text-secondary">
                        {people.map(({ name }) => name).join(separator)}
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>
              <PeopleSection
                title={t(`${KEY}.staying`)}
                people={staying}
                renderNote={({ role, projects: reasons }) => (
                  <>
                    <p className="text-body-xs-regular break-words text-secondary">{getRoleSnapshotName(role, t)}</p>
                    {reasons.length > 0 && (
                      <p className="text-body-xs-regular break-words text-secondary">
                        {t(`${KEY}.staying_projects`, { projects: reasons.map(({ name }) => name).join(separator) })}
                      </p>
                    )}
                  </>
                )}
              />
            </div>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button
            ref={cancelRef}
            variant="secondary"
            size="md"
            stretch="auto"
            label={t("common.cancel")}
            onClick={onClose}
            disabled={isSaving}
          />
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={isEnabled ? t(`${KEY}.confirm_change`) : t(`${KEY}.confirm_enable`)}
            onClick={onConfirm}
            loading={isSaving}
            disabled={!has_admin}
          />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
