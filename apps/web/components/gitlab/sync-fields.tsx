/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { ComboboxField } from "@makeplane/propel/components/combobox-field";
import { RadioGroupField, RadioGroupFieldOption } from "@makeplane/propel/components/radio-group-field";
import { useTranslation } from "@plane/i18n";
import type { TGitlabSource, TGitlabSourceType } from "@plane/types";
// hooks
import { getGitlabErrorMessage } from "@/hooks/use-gitlab";
// local imports
import { GitlabSourceSelect } from "./source-select";
import type { TGitlabSyncForm } from "./use-sync-form";

const NO_PROJECTS: TGitlabSource[] = [];
const getProjectId = (project: TGitlabSource) => project.id;
const getProjectPath = (project: TGitlabSource) => project.full_path;

type Props = {
  form: TGitlabSyncForm;
};

export function GitlabSyncFields(props: Props) {
  const { form } = props;
  // plane hooks
  const { t } = useTranslation();
  // derived values
  const projects = form.groupProjects ?? NO_PROJECTS;
  const exampleProject = projects.find((project) => project.id !== form.defaultProject?.id);
  const exampleLabel = `gitlab:${exampleProject?.full_path ?? "team/app"}`;

  return (
    <div className="flex flex-col gap-6">
      {form.canChooseSource ? (
        <>
          <RadioGroupField<TGitlabSourceType>
            name="gitlab-source-type"
            size="lg"
            density="comfortable"
            label={t("project_settings.gitlab.source_type.label")}
            value={form.sourceType}
            onValueChange={form.changeSourceType}
            disabled={form.isSubmitting}
          >
            <RadioGroupFieldOption
              value="project"
              label={t("project_settings.gitlab.source_type.project")}
              description={t("project_settings.gitlab.source_type.project_description")}
            />
            <RadioGroupFieldOption
              value="group"
              label={t("project_settings.gitlab.source_type.group")}
              description={t("project_settings.gitlab.source_type.group_description")}
            />
          </RadioGroupField>
          <GitlabSourceSelect
            key={form.sourceType}
            workspaceSlug={form.workspaceSlug}
            type={form.sourceType}
            value={form.source}
            onChange={form.changeSource}
            disabled={form.isSubmitting}
          />
        </>
      ) : (
        <div className="flex flex-col gap-1">
          <p className="text-body-sm-medium text-primary">
            {form.sourceType === "group"
              ? t("project_settings.gitlab.source.group_label")
              : t("project_settings.gitlab.source.project_label")}
          </p>
          <p className="text-body-sm-regular break-all text-secondary">{form.source?.full_path}</p>
          <p className="text-body-xs-regular text-tertiary">{t("project_settings.gitlab.source.admin_only")}</p>
        </div>
      )}
      {form.sourceType === "group" && form.source && (
        <ComboboxField<number, TGitlabSource>
          label={t("project_settings.gitlab.default_project.label")}
          description={t("project_settings.gitlab.default_project.description", { label: exampleLabel })}
          size="lg"
          items={projects}
          getItemValue={getProjectId}
          getItemLabel={getProjectPath}
          value={form.defaultProject?.id ?? null}
          onValueChange={form.setDefaultProjectId}
          placeholder={
            form.isLoadingGroupProjects ? t("common.loading") : t("project_settings.gitlab.source.project_placeholder")
          }
          searchLabel={t("project_settings.gitlab.source.search")}
          empty={
            form.groupProjects?.length === 0
              ? t("project_settings.gitlab.default_project.empty")
              : t("common.search.no_matching_results")
          }
          error={
            form.groupProjectsError
              ? (getGitlabErrorMessage(form.groupProjectsError) ?? t("project_settings.gitlab.default_project.error"))
              : undefined
          }
          disabled={form.isSubmitting || !form.groupProjects}
        />
      )}
      <CheckboxField
        size="lg"
        name="gitlab-include-confidential"
        label={t("project_settings.gitlab.confidential.label")}
        description={t("project_settings.gitlab.confidential.description")}
        checked={form.includeConfidential}
        onCheckedChange={form.setIncludeConfidential}
        hint={form.canIncludeConfidential ? undefined : t("project_settings.gitlab.confidential.admin_only")}
        disabled={form.isSubmitting || !form.canIncludeConfidential}
      />
      <p className="text-body-xs-regular text-tertiary">{t("project_settings.gitlab.import_note")}</p>
    </div>
  );
}
