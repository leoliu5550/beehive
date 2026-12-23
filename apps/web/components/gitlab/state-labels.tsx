/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { UndoOutline } from "@makeplane/propel/icons";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { StateGroupIcon } from "@plane/blocks/icons";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { getLabelOfGitlabError } from "@plane/services";
import type { TGitlabProjectSync, TGitlabStateLabel } from "@plane/types";
// components
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useProjectState } from "@/hooks/store/use-project-state";
import { getGitlabErrorMessage, gitlabService, useGitlabStateLabels } from "@/hooks/use-gitlab";
// local imports
import { GitlabLabelSelect } from "./label-select";
import { GitlabLoadError } from "./load-error";

type Props = {
  workspaceSlug: string;
  projectId: string;
  sync: TGitlabProjectSync;
};

/** Chooses which GitLab label stands for each state of the project. */
export const GitlabStateLabels = observer(function GitlabStateLabels(props: Props) {
  const { workspaceSlug, projectId, sync } = props;
  // states
  /** By state id: the label chosen here and not saved yet, `null` for the default. */
  const [choices, setChoices] = useState<Record<string, string | null>>({});
  const [saveError, setSaveError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { getProjectStates, getStateById, getStatePercentageInGroup } = useProjectState();
  // data
  const { data: stateLabels, error, mutate } = useGitlabStateLabels(workspaceSlug, projectId);
  // derived values
  const hasStates = getProjectStates(projectId) !== undefined;
  const isChanged = ({ state_id, label, is_default }: TGitlabStateLabel) => {
    const choice = choices[state_id];
    if (choice === undefined) return false;
    return choice === null ? !is_default : choice !== label;
  };
  const changed = stateLabels?.filter(isChanged) ?? [];
  // an error that names a label belongs to the states it was chosen for
  const refusedLabel = saveError ? getLabelOfGitlabError(saveError) : undefined;
  const refused = refusedLabel ? changed.filter(({ state_id }) => choices[state_id] === refusedLabel) : [];

  const choose = (stateId: string, label: string | null) => {
    setChoices((current) => ({ ...current, [stateId]: label }));
    setSaveError(null);
  };

  const save = async () => {
    setIsSaving(true);
    setSaveError(null);
    try {
      const saved = await gitlabService.updateStateLabels(
        workspaceSlug,
        projectId,
        changed.map(({ state_id }) => ({ state_id, label: choices[state_id] }))
      );
      await mutate(saved, { revalidate: false });
      setChoices({});
      setToast({
        type: "success",
        title: t("project_settings.gitlab.state_labels.saved"),
        message: sync.is_active ? t("project_settings.gitlab.toast.started_message") : undefined,
      });
    } catch (e) {
      setSaveError(getGitlabErrorMessage(e) ?? t("something_went_wrong_please_try_again"));
    } finally {
      setIsSaving(false);
    }
  };

  const renderRow = (stateLabel: TGitlabStateLabel) => {
    const { state_id: stateId, label, is_default: isDefault } = stateLabel;
    const state = getStateById(stateId);
    // just created or deleted elsewhere
    if (!state) return null;

    const isRowChanged = isChanged(stateLabel);
    const value = isRowChanged ? choices[stateId] : label;
    const isClosed = state.group === "completed" || state.group === "cancelled";
    const withoutLabel = isClosed
      ? t("project_settings.gitlab.state_labels.just_closed")
      : t("project_settings.gitlab.state_labels.just_open");
    const percentage = getStatePercentageInGroup(stateId);
    const resetLabel = t("project_settings.gitlab.state_labels.reset", { state: state.name });

    return (
      <li key={stateId} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-center gap-2">
          <StateGroupIcon
            stateGroup={state.group}
            color={state.color}
            size="lg"
            percentage={percentage ? percentage / 100 : undefined}
            className="shrink-0"
          />
          <span className="text-body-sm-medium break-words text-primary">{state.name}</span>
        </div>
        <div className="flex w-full items-start gap-1 sm:w-80 sm:shrink-0">
          {/* the trigger's own minimum of 18rem does not leave room for the button on a phone */}
          <div className="min-w-0 flex-1 [&_[role=combobox]]:min-w-0">
            <GitlabLabelSelect
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              sourceKey={`${sync.source_type}_${sync.source_id}`}
              ariaLabel={t("project_settings.gitlab.state_labels.picker", { state: state.name })}
              value={value}
              onChange={(name) => choose(stateId, name)}
              // which label the default is, is known once it is saved
              placeholder={isRowChanged ? t("common.default") : withoutLabel}
              error={refused.includes(stateLabel) ? (saveError ?? undefined) : undefined}
              disabled={isSaving}
            />
          </div>
          <div className="h-7 w-8 shrink-0">
            {(isRowChanged ? value !== null : !isDefault) && (
              <Tooltip label={resetLabel} layout="stacked">
                <IconButton
                  variant="ghost"
                  size="md"
                  aria-label={resetLabel}
                  icon={<Icon icon={UndoOutline} />}
                  onClick={(e) => {
                    choose(stateId, null);
                    // this button goes away, and the focus would go with it
                    e.currentTarget.closest("li")?.querySelector<HTMLElement>('[role="combobox"]')?.focus();
                  }}
                  disabled={isSaving}
                />
              </Tooltip>
            )}
          </div>
        </div>
      </li>
    );
  };

  const renderContent = () => {
    if (!stateLabels && error)
      return (
        <GitlabLoadError
          title={t("project_settings.gitlab.state_labels.load_error")}
          error={error}
          onRetry={() => void mutate()}
        />
      );
    if (!stateLabels || !hasStates)
      return (
        <Loader>
          <Loader.Item height="240px" />
        </Loader>
      );
    if (stateLabels.length === 0)
      return (
        <EmptyStateCompact
          assetKey="state"
          title={t("project_settings.gitlab.state_labels.no_states")}
          rootClassName="rounded-lg border border-subtle bg-surface-1 py-10"
        />
      );
    return (
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (changed.length > 0 && !isSaving) void save();
        }}
      >
        <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle bg-layer-2">
          {stateLabels.map(renderRow)}
        </ul>
        {saveError && refused.length === 0 && (
          <Banner
            placement="inline"
            variant="danger"
            title={t("project_settings.gitlab.state_labels.save_error")}
            description={saveError}
          />
        )}
        <div>
          <Button
            type="submit"
            variant="primary"
            size="md"
            stretch="auto"
            label={t("project_settings.gitlab.state_labels.save")}
            loading={isSaving}
            disabled={changed.length === 0}
          />
        </div>
      </form>
    );
  };

  return (
    <section className="flex max-w-200 flex-col gap-4 border-t border-subtle pt-8">
      <SettingsHeading
        variant="h5"
        title={t("project_settings.gitlab.state_labels.heading")}
        description={t("project_settings.gitlab.state_labels.description")}
      />
      {renderContent()}
    </section>
  );
});
