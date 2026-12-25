/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { ArchiveOutline, CalendarOutline, CloseOutline, DeleteOutline } from "@makeplane/propel/icons";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { DateSelect } from "@plane/blocks/property-select";
import { setToast } from "@plane/blocks/toast";
import { ARCHIVABLE_STATE_GROUPS, EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TBulkIssueProperties } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
import {
  BULK_UPDATE_LIMIT,
  getBulkProblemItems,
  getBulkProblemKey,
  getBulkUpdatePayload,
  getBulkUpdateProblem,
  getDate,
  renderFormattedPayloadDate,
} from "@plane/utils";
// components
import { LabelSelect } from "@/components/dropdowns/label/label-select";
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { PrioritySelect } from "@/components/dropdowns/priority/priority-select";
import { StateSelect } from "@/components/dropdowns/state/state-select";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useMultipleSelectStore } from "@/hooks/store/use-multiple-select-store";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions, useUserProfile } from "@/hooks/store/user";
import { useIssueStoreType } from "@/hooks/use-issue-layout-store";

type TBulkStoreType =
  | EIssuesStoreType.PROJECT
  | EIssuesStoreType.CYCLE
  | EIssuesStoreType.MODULE
  | EIssuesStoreType.PROJECT_VIEW;

/** What went wrong, in one of the texts of `issue.bulk.problem`, and the work items it is about. */
type TProblem = { reason: string; issueIds: string[] };

type TConfirmation = "archive" | "delete";

/** Changes the ticked work items of a project together. Shown under the list while there are any. */
export const BulkOperationsBar = observer(function BulkOperationsBar() {
  const { isSelectionActive } = useMultipleSelectStore();
  // a new selection starts without the choices made for the last one
  return isSelectionActive ? <BulkOperations /> : null;
});

const BulkOperations = observer(function BulkOperations() {
  // states
  const [chosen, setChosen] = useState<Partial<TBulkIssueProperties>>({});
  const [problem, setProblem] = useState<TProblem | undefined>(undefined);
  const [confirmation, setConfirmation] = useState<TConfirmation | undefined>(undefined);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // router
  const params = useParams();
  const workspaceSlug = params.workspaceSlug?.toString();
  const projectId = params.projectId?.toString();
  // store hooks
  const { selectedEntityIds, clearSelection } = useMultipleSelectStore();
  const { issues, issueMap } = useIssues(useIssueStoreType() as TBulkStoreType);
  const { getProjectIdentifierById } = useProject();
  const { getStateById } = useProjectState();
  const { allowPermissions } = useUserPermissions();
  const { data: userProfile } = useUserProfile();
  // translation
  const { t } = useTranslation();

  if (!workspaceSlug || !projectId) return null;

  // derived values
  const count = selectedEntityIds.length;
  const isTooMany = count > BULK_UPDATE_LIMIT;
  const isDisabled = isTooMany || isSubmitting;
  const payload = getBulkUpdatePayload(selectedEntityIds, chosen);
  const canDelete = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const problemItems = getBulkProblemItems(problem?.issueIds ?? [], (issueId) => {
    const issue = issueMap[issueId];
    return issue && `${getProjectIdentifierById(issue.project_id)}-${issue.sequence_id} ${issue.name}`;
  });

  const choose = (properties: Partial<TBulkIssueProperties>) => {
    setProblem(undefined);
    setChosen((current) => ({ ...current, ...properties }));
  };

  const toPayloadDate = (date: Date | null) => (date ? renderFormattedPayloadDate(date) : undefined);

  const handleClear = () => {
    setChosen({});
    setProblem(undefined);
    clearSelection();
  };

  const handleApply = async () => {
    if (!payload) return;
    setIsSubmitting(true);
    setProblem(undefined);
    try {
      await issues.bulkUpdateProperties(workspaceSlug, projectId, payload);
      setChosen({});
      setToast({ type: "success", title: t("common.success"), message: t("issue.bulk.updated", { count }) });
    } catch (error) {
      setProblem(getBulkUpdateProblem(error));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleArchiveClick = () => {
    const openIssueIds = selectedEntityIds.filter((issueId) => {
      const stateGroup = getStateById(issueMap[issueId]?.state_id)?.group;
      return !stateGroup || !ARCHIVABLE_STATE_GROUPS.includes(stateGroup);
    });
    if (openIssueIds.length > 0) {
      setProblem({ reason: "not_archivable", issueIds: openIssueIds });
      return;
    }
    setProblem(undefined);
    setConfirmation("archive");
  };

  const handleConfirm = async () => {
    const isDeletion = confirmation === "delete";
    setIsSubmitting(true);
    setProblem(undefined);
    try {
      if (isDeletion) await issues.removeBulkIssues(workspaceSlug, projectId, selectedEntityIds);
      else await issues.archiveBulkIssues(workspaceSlug, projectId, selectedEntityIds);
      setToast({
        type: "success",
        title: t("common.success"),
        message: isDeletion ? t("issue.bulk.deleted", { count }) : t("issue.bulk.archived", { count }),
      });
      handleClear();
    } catch (error) {
      setProblem(getBulkUpdateProblem(error));
    } finally {
      setIsSubmitting(false);
      setConfirmation(undefined);
    }
  };

  return (
    <section
      aria-label={t("issue.bulk.title")}
      className="flex flex-shrink-0 flex-col gap-2 border-t border-subtle bg-surface-1 px-page-x py-2 whitespace-normal"
    >
      <div role="alert" className="empty:hidden">
        {problem && (
          <Banner
            placement="inline"
            size="sm"
            variant="danger"
            title={t("issue.bulk.problem.title")}
            description={
              <>
                {t(getBulkProblemKey(problem.reason), { max: BULK_UPDATE_LIMIT })}
                {problemItems.names.length > 0 && (
                  <ul className="list-disc pl-5">
                    {problemItems.names.map((name) => (
                      <li key={name}>{name}</li>
                    ))}
                    {problemItems.moreCount > 0 && (
                      <li>{t("issue.bulk.problem.more", { count: problemItems.moreCount })}</li>
                    )}
                  </ul>
                )}
              </>
            }
            onDismiss={() => setProblem(undefined)}
            dismissLabel={t("close")}
          />
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span role="status" className="text-body-xs-medium text-primary">
          {t("issue.bulk.selected", { count })}
        </span>
        <IconButton
          variant="ghost"
          size="sm"
          aria-label={t("issue.select.deselect_all")}
          icon={<Icon icon={CloseOutline} />}
          disabled={isSubmitting}
          onClick={handleClear}
        />
        {isTooMany && (
          <span role="status" className="text-body-xs-regular text-danger-primary">
            {t("issue.bulk.limit", { max: BULK_UPDATE_LIMIT })}
          </span>
        )}
        <StateSelect
          projectId={projectId}
          value={chosen.state_id}
          onChange={(stateId) => choose({ state_id: stateId })}
          variant="pill-md"
          disabled={isDisabled}
        />
        <PrioritySelect
          value={chosen.priority}
          onChange={(priority) => choose({ priority })}
          variant="pill-md"
          disabled={isDisabled}
        />
        <MemberSelect
          multiple
          projectId={projectId}
          value={chosen.assignee_ids ?? []}
          // taking the last one out again is no choice; the menu below empties the property
          onChange={(assigneeIds) => choose({ assignee_ids: assigneeIds.length > 0 ? assigneeIds : undefined })}
          placeholder={chosen.assignee_ids ? t("no_assignee") : t("assignees")}
          variant={chosen.assignee_ids?.length ? "avatar-group-md" : "pill-md"}
          disabled={isDisabled}
        />
        <LabelSelect
          projectId={projectId}
          value={chosen.add_label_ids ?? []}
          onChange={(labelIds) => choose({ add_label_ids: labelIds })}
          placeholder={t("common.add_label")}
          variant="pill-md"
          disabled={isDisabled}
        />
        <DateSelect
          value={getDate(chosen.start_date) ?? null}
          onChange={(date) => choose({ start_date: toPayloadDate(date) })}
          maxDate={getDate(chosen.target_date)}
          placeholder={chosen.start_date === null ? t("issue.bulk.no_start_date") : t("start_date")}
          icon={<CalendarOutline />}
          weekStartsOn={userProfile?.start_of_the_week}
          clearable
          clearLabel={t("common.clear")}
          variant="pill-md"
          disabled={isDisabled}
          side="top"
        />
        <DateSelect
          value={getDate(chosen.target_date) ?? null}
          onChange={(date) => choose({ target_date: toPayloadDate(date) })}
          minDate={getDate(chosen.start_date)}
          placeholder={chosen.target_date === null ? t("issue.bulk.no_due_date") : t("due_date")}
          icon={<CalendarOutline />}
          weekStartsOn={userProfile?.start_of_the_week}
          clearable
          clearLabel={t("common.clear")}
          variant="pill-md"
          disabled={isDisabled}
          side="top"
        />
        <Menu>
          <MenuTrigger
            render={
              <Button
                variant="ghost"
                size="sm"
                stretch="auto"
                label={t("issue.bulk.clear_property")}
                disabled={isDisabled}
              />
            }
          />
          <MenuContent side="top" align="start">
            <MenuItem label={t("no_assignee")} onClick={() => choose({ assignee_ids: [] })} />
            <MenuItem label={t("issue.bulk.no_start_date")} onClick={() => choose({ start_date: null })} />
            <MenuItem label={t("issue.bulk.no_due_date")} onClick={() => choose({ target_date: null })} />
          </MenuContent>
        </Menu>
        <Button
          variant="primary"
          size="sm"
          stretch="auto"
          label={t("common.apply")}
          loading={isSubmitting && !confirmation}
          disabled={!payload || isTooMany}
          onClick={handleApply}
        />
        <div className="ml-auto flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            icon={<Icon icon={ArchiveOutline} />}
            label={t("common.archive")}
            disabled={isDisabled}
            onClick={handleArchiveClick}
          />
          {canDelete && (
            <Button
              variant="danger-outline"
              size="sm"
              stretch="auto"
              icon={<Icon icon={DeleteOutline} />}
              label={t("common.delete")}
              disabled={isDisabled}
              onClick={() => setConfirmation("delete")}
            />
          )}
        </div>
      </div>
      <ConfirmDialog
        isOpen={confirmation === "archive"}
        handleClose={() => setConfirmation(undefined)}
        handleSubmit={handleConfirm}
        isSubmitting={isSubmitting}
        variant="primary"
        title={t("issue.bulk.archive_title", { count })}
        content={t("issue.bulk.archive_text")}
        primaryButtonText={{ loading: t("common.archiving"), default: t("common.archive") }}
        secondaryButtonText={t("common.cancel")}
      />
      <ConfirmDialog
        isOpen={confirmation === "delete"}
        handleClose={() => setConfirmation(undefined)}
        handleSubmit={handleConfirm}
        isSubmitting={isSubmitting}
        title={t("issue.bulk.delete_title", { count })}
        content={t("issue.bulk.delete_text")}
        primaryButtonText={{ loading: t("deleting"), default: t("common.delete") }}
        secondaryButtonText={t("common.cancel")}
      />
    </section>
  );
});
