/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
// plane imports
import { ComboboxField } from "@makeplane/propel/components/combobox-field";
import { useTranslation } from "@plane/i18n";
import type { TGitlabSourceType } from "@plane/types";
// hooks
import useDebounce from "@/hooks/use-debounce";
import { getGitlabErrorMessage, gitlabService } from "@/hooks/use-gitlab";
// local imports
import type { TGitlabSelectedSource } from "./use-sync-form";

const getSourceId = (source: TGitlabSelectedSource) => source.id;
const getSourcePath = (source: TGitlabSelectedSource) => source.full_path;

type Props = {
  workspaceSlug: string;
  projectId: string;
  type: TGitlabSourceType;
  value: TGitlabSelectedSource | null;
  onChange: (source: TGitlabSelectedSource | null) => void;
  disabled?: boolean;
};

/** Picks a GitLab project or group. GitLab does the searching, since the server can hold thousands. */
export function GitlabSourceSelect(props: Props) {
  const { workspaceSlug, projectId, type, value, onChange, disabled } = props;
  // states
  const [query, setQuery] = useState("");
  const search = useDebounce(query.trim(), 300);
  // plane hooks
  const { t } = useTranslation();
  // data
  const {
    data: results,
    error,
    isLoading,
  } = useSWR(
    ["GITLAB_SOURCES", workspaceSlug, projectId, type, search],
    () => gitlabService.searchSources(workspaceSlug, projectId, type, search),
    { revalidateOnFocus: false }
  );
  // derived values
  const isSearching = isLoading || search !== query.trim();
  const offered: TGitlabSelectedSource[] = isSearching ? [] : (results ?? []);
  // the selected source has to stay known for the trigger to show its name
  const known = value && !offered.some((source) => source.id === value.id) ? [value, ...offered] : offered;

  return (
    <ComboboxField<number, TGitlabSelectedSource>
      label={
        type === "group"
          ? t("project_settings.gitlab.source.group_label")
          : t("project_settings.gitlab.source.project_label")
      }
      size="lg"
      items={known}
      filteredItems={offered}
      getItemValue={getSourceId}
      getItemLabel={getSourcePath}
      value={value?.id ?? null}
      onValueChange={(id) => onChange(known.find((source) => source.id === id) ?? null)}
      onInputValueChange={setQuery}
      placeholder={
        type === "group"
          ? t("project_settings.gitlab.source.group_placeholder")
          : t("project_settings.gitlab.source.project_placeholder")
      }
      searchLabel={t("project_settings.gitlab.source.search")}
      empty={isSearching ? t("project_settings.gitlab.source.searching") : t("common.search.no_matching_results")}
      error={error ? (getGitlabErrorMessage(error) ?? t("project_settings.gitlab.source.error")) : undefined}
      disabled={disabled}
    />
  );
}
