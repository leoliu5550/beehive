/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useState } from "react";
import useSWR from "swr";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { ComboboxField } from "@makeplane/propel/components/combobox-field";
import { useTranslation } from "@plane/i18n";
import type { TGitlabLabel } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import useDebounce from "@/hooks/use-debounce";
import { getGitlabErrorMessage, gitlabService } from "@/hooks/use-gitlab";

const getLabelName = (label: TGitlabLabel) => label.name;

/** Hollow while the colour is not known, as for a label that GitLab does not have yet. */
function LabelDot({ color }: { color: string | undefined }) {
  return (
    <span
      aria-hidden
      className={cn("size-2.5 shrink-0 rounded-full", !color && "border border-strong")}
      style={{ backgroundColor: color }}
    />
  );
}

type Props = {
  workspaceSlug: string;
  projectId: string;
  /** Tells apart the labels of one source from those of another the project synced with before. */
  sourceKey: string;
  /** Names the picker for assistive technology. */
  ariaLabel: string;
  value: string | null;
  onChange: (label: string) => void;
  placeholder: string;
  error?: string;
  disabled?: boolean;
};

/** Picks a GitLab label. GitLab does the searching, and gives the first 100 only. */
export function GitlabLabelSelect(props: Props) {
  const { workspaceSlug, projectId, sourceKey, ariaLabel, value, onChange, placeholder, error, disabled } = props;
  // states
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<TGitlabLabel | null>(null);
  const search = useDebounce(query.trim(), 300);
  // plane hooks
  const { t } = useTranslation();
  // data
  const getKey = (text: string) => ["GITLAB_LABELS", workspaceSlug, projectId, sourceKey, text];
  const options = { revalidateOnFocus: false, shouldRetryOnError: false };
  // one request for all pickers of the page, which also gives most of the colours
  const { data: firstLabels } = useSWR(
    getKey(""),
    () => gitlabService.searchLabels(workspaceSlug, projectId, ""),
    options
  );
  const {
    data: results,
    error: searchError,
    isLoading,
    mutate,
  } = useSWR(getKey(search), () => gitlabService.searchLabels(workspaceSlug, projectId, search), options);
  // derived values
  const isSearching = isLoading || search !== query.trim();
  const offered = isSearching ? [] : (results ?? []);
  const selected = value
    ? ([...offered, ...(firstLabels ?? []), ...(picked ? [picked] : [])].find((label) => label.name === value) ?? {
        name: value,
        color: "",
        is_inherited: false,
      })
    : undefined;
  // the selected label has to stay known for the trigger to show its name
  const known = selected && !offered.some((label) => label.name === value) ? [selected, ...offered] : offered;

  const getItemProps = useCallback(
    (label: TGitlabLabel) => ({
      icon: <LabelDot color={label.color} />,
      trailing: label.is_inherited ? (
        <Badge size="sm" variant="neutral" label={t("project_settings.gitlab.state_labels.inherited")} />
      ) : undefined,
    }),
    [t]
  );

  const getEmptyText = () => {
    if (isSearching) return t("project_settings.gitlab.source.searching");
    if (searchError) return getGitlabErrorMessage(searchError) ?? t("project_settings.gitlab.source.error");
    return search ? t("common.search.no_matching_results") : t("project_settings.gitlab.state_labels.empty");
  };

  return (
    <ComboboxField<string, TGitlabLabel>
      aria-label={ariaLabel}
      size="md"
      icon={selected && <LabelDot color={selected.color} />}
      items={known}
      filteredItems={offered}
      getItemValue={getLabelName}
      getItemLabel={getLabelName}
      getItemProps={getItemProps}
      value={value}
      onValueChange={(name) => {
        const label = known.find((item) => item.name === name);
        if (!label) return;
        setPicked(label);
        onChange(label.name);
      }}
      onInputValueChange={setQuery}
      onOpenChange={(isOpen) => {
        if (isOpen && searchError) void mutate();
      }}
      placeholder={placeholder}
      searchLabel={t("project_settings.gitlab.source.search")}
      empty={getEmptyText()}
      error={error}
      disabled={disabled}
    />
  );
}
