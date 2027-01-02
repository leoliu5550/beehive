/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import type { IModule, TIssue, TIssueRelationTypes } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
import type { TMindMapDraft, TMindMapIssueInput, TMindMapModuleInput, TMindMapTreeNode } from "@plane/utils";
import {
  buildMindMapTree,
  getMindMapPageToLoad,
  getMindMapIssueNodeId,
  getMindMapModuleNodeId,
  getMindMapProjectNodeId,
  layoutMindMapTree,
  selectMindMapIssues,
} from "@plane/utils";
import { LayoutErrorBoundary } from "@/components/common/layout-error-boundary";
import { DeleteIssueModal } from "@/components/issues/delete-issue-modal";
import { DeleteModuleModal } from "@/components/modules/delete-module-modal";
import { MindMapLayoutLoader } from "@/components/ui/loader/layouts/mind-map-layout-loader";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useIssues } from "@/hooks/store/use-issues";
import { useModule } from "@/hooks/store/use-module";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import { useIssueStoreType } from "@/hooks/use-issue-layout-store";
import { useIssuesActions } from "@/hooks/use-issues-actions";
import { rootStore } from "@/lib/store-context";
import { IssueService } from "@/services/issue";
import { persistCollapsedMindMapNodes, readCollapsedMindMapNodes } from "./collapsed-nodes-storage";
import type { TEdgeRelationAction } from "./edges/relation-edge";
import { MindMapCanvas } from "./mind-map-canvas";
import type { TMindMapCallbacks } from "./types";

const DRAFT_NODE_PREFIX = "__mind_map_draft__";
const MIND_MAP_PER_PAGE = 200;
const mindMapIssueService = new IssueService();

export const BaseMindMapRoot = observer(function BaseMindMapRoot() {
  const { workspaceSlug: rawWorkspaceSlug, projectId: rawProjectId } = useParams();
  const workspaceSlug = rawWorkspaceSlug?.toString();
  const projectId = rawProjectId?.toString();

  const { t } = useTranslation();
  const router = useAppRouter();
  const storeType = useIssueStoreType() as EIssuesStoreType.PROJECT;

  const { issues, issuesFilter, issueMap } = useIssues(storeType);
  const { createIssue, updateIssue, removeIssue } = useIssuesActions(storeType);
  const { currentProjectDetails, getProjectById } = useProject();
  const {
    moduleMap,
    fetchModules,
    createModule,
    updateModuleDetails,
    getProjectModuleIds,
    getModulesFetchStatusByProjectId,
  } = useModule();
  const { getStateById } = useProjectState();
  const { peekIssue, setPeekIssue, changeModulesInIssue, createRelation, fetchRelations, removeRelation } =
    useIssueDetail();
  const { allowPermissions } = useUserPermissions();

  const project = (projectId ? getProjectById(projectId) : undefined) ?? currentProjectDetails;
  const showModules = Boolean(project?.module_view);
  const displayProperties = issuesFilter?.issueFilters?.displayProperties;
  const isPeekOpen = Boolean(peekIssue);

  const canEdit =
    Boolean(workspaceSlug && projectId) &&
    allowPermissions(
      [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
      EUserPermissionsLevel.PROJECT,
      workspaceSlug,
      projectId
    ) &&
    Boolean(issues?.viewFlags?.enableIssueCreation ?? true) &&
    Boolean(issues?.viewFlags?.enableInlineEditing ?? true);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const draftCounterRef = useRef(0);
  const loadRequestIdRef = useRef(0);
  const isLoadingMoreRef = useRef(false);
  const inFlightMutationRef = useRef(false);

  const [mindMapIssueIds, setMindMapIssueIds] = useState<string[]>([]);
  const mindMapIssueIdsRef = useRef(mindMapIssueIds);
  mindMapIssueIdsRef.current = mindMapIssueIds;
  const loadedPageCountRef = useRef(0);
  // What the store held when the map of this project was opened
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  const knownIssueIds = useMemo(() => new Set(Object.keys(rootStore.issue.issues.issuesMap)), [projectId]);
  const [hasNextPage, setHasNextPage] = useState(false);
  const [isInitialLoading, setIsInitialLoading] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(() =>
    projectId ? getMindMapProjectNodeId(projectId) : null
  );
  const [editingNodeId, setEditingNodeId] = useState<string | null>(null);
  const [draft, setDraft] = useState<TMindMapDraft | null>(null);
  const [isDraftSubmitting, setIsDraftSubmitting] = useState(false);
  const [collapsedNodeIds, setCollapsedNodeIds] = useState<Set<string>>(() =>
    projectId ? readCollapsedMindMapNodes(projectId) : new Set()
  );
  const [issueToDelete, setIssueToDelete] = useState<TIssue | null>(null);
  const [moduleToDelete, setModuleToDelete] = useState<IModule | null>(null);

  const loadMindMapIssues = useCallback(
    async (append = false) => {
      if (!workspaceSlug || !projectId) return;
      if (append && isLoadingMoreRef.current) return;

      const requestId = ++loadRequestIdRef.current;
      if (append) {
        isLoadingMoreRef.current = true;
        setIsLoadingMore(true);
      } else {
        setIsInitialLoading(true);
      }

      const fetchedIds = new Set<string>();
      const countRemovedIssues = () => {
        const { issuesMap } = rootStore.issue.issues;
        const loadedIds = append ? new Set([...mindMapIssueIdsRef.current, ...fetchedIds]) : fetchedIds;
        return [...loadedIds].filter((id) => !issuesMap[id] || issuesMap[id].archived_at).length;
      };

      try {
        const loadedPageCount = append ? loadedPageCountRef.current : 0;
        let page = getMindMapPageToLoad(loadedPageCount, countRemovedIssues(), MIND_MAP_PER_PAGE);
        let hasMore = true;
        while (hasMore && page <= loadedPageCount) {
          const removedCount = countRemovedIssues();
          // One page after the other, as each tells whether there is a next one
          // oxlint-disable-next-line no-await-in-loop
          const response = await mindMapIssueService.getIssues(workspaceSlug, projectId, {
            sub_issue: true,
            per_page: String(MIND_MAP_PER_PAGE),
            cursor: `${MIND_MAP_PER_PAGE}:${page}:0`,
          });
          // Ignore stale response if project switched or a newer request superseded this one
          if (requestId !== loadRequestIdRef.current) return;

          const removedCountNow = countRemovedIssues();
          if (removedCountNow > removedCount) {
            // Removed while this page was on its way: it can skip rows, or bring back what was just deleted
            page = getMindMapPageToLoad(loadedPageCount, removedCountNow, MIND_MAP_PER_PAGE);
            continue;
          }

          const fetched = Array.isArray(response?.results) ? (response.results as TIssue[]) : [];
          rootStore.issue.issues.addIssue(fetched);
          for (const item of fetched) fetchedIds.add(item.id);
          hasMore = Boolean(response?.next_page_results);
          page += 1;
        }
        // Removed work items stay in the list: they are not drawn, and tell how far the pages have moved
        setMindMapIssueIds((prev) => (append ? Array.from(new Set([...prev, ...fetchedIds])) : [...fetchedIds]));
        loadedPageCountRef.current = page;
        setHasNextPage(hasMore);
      } catch {
        if (requestId !== loadRequestIdRef.current) return;
        setToast({ type: "error", title: t("toast.error") });
      } finally {
        if (requestId === loadRequestIdRef.current) {
          if (append) {
            isLoadingMoreRef.current = false;
            setIsLoadingMore(false);
          } else {
            setIsInitialLoading(false);
          }
        }
      }
    },
    [workspaceSlug, projectId, t]
  );

  useEffect(() => {
    if (!projectId) return;
    setSelectedNodeId(getMindMapProjectNodeId(projectId));
    setEditingNodeId(null);
    setDraft(null);
    setCollapsedNodeIds(readCollapsedMindMapNodes(projectId));
  }, [projectId]);

  // Fetch flat ungrouped list of all project work items + sub-work items directly
  useEffect(() => {
    void loadMindMapIssues();
    return () => {
      // Invalidate any in-flight request on unmount or project switch
      loadRequestIdRef.current += 1;
      isLoadingMoreRef.current = false;
    };
  }, [loadMindMapIssues]);

  // Fetch project modules when module view is enabled
  useEffect(() => {
    if (!workspaceSlug || !projectId || !showModules) return;
    if (!getModulesFetchStatusByProjectId(projectId)) {
      void fetchModules(workspaceSlug, projectId);
    }
  }, [workspaceSlug, projectId, showModules, fetchModules, getModulesFetchStatusByProjectId]);

  // Collect visible issues + modules and touch reactive fields so MobX re-renders live on Peek Overview edits
  const visibleIssues: TIssue[] = [];
  for (const issue of projectId
    ? selectMindMapIssues({ projectId, issuesMap: issueMap, loadedIssueIds: mindMapIssueIds, knownIssueIds })
    : []) {
    visibleIssues.push(issue);
    // Touch state/meta observables so changes made inside IssuePeekOverview update cards and arrows immediately
    void getStateById(issue.state_id);
    void issue.priority;
    void issue.assignee_ids?.length;
    void issue.sequence_id;
  }

  const projectModuleIds = projectId ? (getProjectModuleIds(projectId) ?? []) : [];
  const visibleModules: IModule[] = [];
  if (showModules) {
    for (const moduleId of projectModuleIds) {
      const mod = moduleMap[moduleId];
      if (mod && !mod.archived_at) visibleModules.push(mod);
    }
  }

  const moduleInputs: TMindMapModuleInput[] = visibleModules.map((mod) => ({
    id: mod.id,
    name: mod.name,
    status: mod.status,
    sort_order: mod.sort_order,
  }));

  const issueInputs: TMindMapIssueInput[] = visibleIssues.map((issue) => ({
    id: issue.id,
    name: issue.name,
    parent_id: issue.parent_id ?? null,
    module_ids: issue.module_ids ?? [],
    blocked_by_ids: (issue.blocked_by_issues ?? []).map((dep) => dep.id),
    sort_order: issue.sort_order,
  }));

  // Structural fingerprint so clicking/selecting nodes does NOT rebuild the tree or layout
  const structureKey = project
    ? JSON.stringify({
        p: [project.id, project.name, showModules],
        m: moduleInputs.map((m) => [m.id, m.name, m.sort_order ?? null]),
        i: issueInputs.map((i) => [
          i.id,
          i.name,
          i.parent_id,
          i.module_ids ?? [],
          i.blocked_by_ids ?? [],
          i.sort_order ?? null,
        ]),
      })
    : "";

  const latestStructureInputsRef = useRef({
    project,
    moduleInputs,
    issueInputs,
    showModules,
  });
  latestStructureInputsRef.current = { project, moduleInputs, issueInputs, showModules };

  const issueInputMap = useMemo(
    () => new Map(latestStructureInputsRef.current.issueInputs.map((item) => [item.id, item])),
    // oxlint-disable-next-line react-hooks/exhaustive-deps
    [structureKey]
  );

  const layout = useMemo(() => {
    const snap = latestStructureInputsRef.current;
    if (!snap.project) return null;
    const treeRoot = buildMindMapTree({
      project: { id: snap.project.id, name: snap.project.name, identifier: snap.project.identifier },
      modules: snap.moduleInputs,
      issues: snap.issueInputs,
      showModules: snap.showModules,
      draft,
    });
    return layoutMindMapTree(treeRoot, collapsedNodeIds);
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [structureKey, draft, collapsedNodeIds]);

  const focusCanvas = useCallback(() => {
    requestAnimationFrame(() => {
      containerRef.current?.focus();
    });
  }, []);

  const updateCollapsedSet = useCallback(
    (updater: (prev: Set<string>) => Set<string>) => {
      setCollapsedNodeIds((prev) => {
        const next = updater(prev);
        if (projectId) persistCollapsedMindMapNodes(projectId, next);
        return next;
      });
    },
    [projectId]
  );

  const handleToggleCollapse = useCallback(
    (nodeId: string) => {
      updateCollapsedSet((prev) => {
        const next = new Set(prev);
        if (next.has(nodeId)) {
          next.delete(nodeId);
        } else {
          next.add(nodeId);
        }
        return next;
      });
    },
    [updateCollapsedSet]
  );

  const handleExpandAll = useCallback(() => {
    updateCollapsedSet(() => new Set());
  }, [updateCollapsedSet]);

  const handleCollapseAll = useCallback(() => {
    if (!layout) return;
    const collapsibleIds = new Set<string>();
    for (const treeNode of layout.treeNodeMap.values()) {
      if (treeNode.kind !== "project" && treeNode.totalDescendantCount > 0) {
        collapsibleIds.add(treeNode.id);
      }
    }
    updateCollapsedSet(() => collapsibleIds);
  }, [layout, updateCollapsedSet]);

  const handleStartAddModule = useCallback(
    (insertAfterNodeId?: string | null) => {
      const rootProjectId = project?.id ?? projectId;
      if (!canEdit || !rootProjectId || !showModules) return;
      draftCounterRef.current += 1;
      setEditingNodeId(null);
      setDraft({
        id: `${DRAFT_NODE_PREFIX}:${draftCounterRef.current}`,
        kind: "module",
        parentNodeId: getMindMapProjectNodeId(rootProjectId),
        moduleId: null,
        parentIssueId: null,
        insertAfterNodeId: insertAfterNodeId ?? null,
      });
    },
    [canEdit, project?.id, projectId, showModules]
  );

  const handleStartAddWorkItem = useCallback(
    (params: {
      parentNodeId: string;
      moduleId: string | null;
      parentIssueId: string | null;
      insertAfterNodeId?: string | null;
    }) => {
      if (!canEdit) return;
      draftCounterRef.current += 1;
      setEditingNodeId(null);
      updateCollapsedSet((prev) => {
        if (!prev.has(params.parentNodeId)) return prev;
        const next = new Set(prev);
        next.delete(params.parentNodeId);
        return next;
      });
      setDraft({
        id: `${DRAFT_NODE_PREFIX}:${draftCounterRef.current}`,
        kind: "work_item",
        parentNodeId: params.parentNodeId,
        moduleId: params.moduleId,
        parentIssueId: params.parentIssueId,
        insertAfterNodeId: params.insertAfterNodeId ?? null,
      });
    },
    [canEdit, updateCollapsedSet]
  );

  const handleCommitDraft = useCallback(
    async (name: string) => {
      if (!canEdit || !draft || !workspaceSlug || !projectId) return;
      if (draft.kind === "module" && !showModules) return;

      setIsDraftSubmitting(true);
      try {
        if (draft.kind === "module") {
          const createdModule = await createModule(workspaceSlug, projectId, { name });
          setDraft(null);
          if (createdModule?.id) {
            setSelectedNodeId(getMindMapModuleNodeId(createdModule.id));
          }
          setToast({ type: "success", title: t("issue.mind_map.module_created") });
          focusCanvas();
          return;
        }

        if (!createIssue) return;
        const payload: Partial<TIssue> = {
          name,
          parent_id: draft.parentIssueId ?? null,
        };
        const createdIssue = await createIssue(projectId, payload);
        if (createdIssue?.id) {
          setMindMapIssueIds((prev) => (prev.includes(createdIssue.id) ? prev : [...prev, createdIssue.id]));
          if (draft.moduleId && showModules) {
            try {
              await changeModulesInIssue(workspaceSlug, projectId, createdIssue.id, [draft.moduleId], []);
            } catch {
              setToast({ type: "error", title: t("issue.mind_map.reparent_error") });
            }
          }
        }
        setDraft(null);
        if (createdIssue?.id) {
          const scope = draft.moduleId ?? "root";
          setSelectedNodeId(getMindMapIssueNodeId(scope, createdIssue.id));
        }
        focusCanvas();
      } catch {
        setToast({
          type: "error",
          title: draft.kind === "module" ? t("issue.mind_map.module_create_error") : t("toast.error"),
        });
        setDraft(null);
        focusCanvas();
      } finally {
        setIsDraftSubmitting(false);
      }
    },
    [
      canEdit,
      draft,
      workspaceSlug,
      projectId,
      showModules,
      createModule,
      createIssue,
      changeModulesInIssue,
      t,
      focusCanvas,
    ]
  );

  const handleCancelDraft = useCallback(() => {
    setDraft(null);
    focusCanvas();
  }, [focusCanvas]);

  const handleToggleDraftKind = useCallback(() => {
    const rootProjectId = project?.id ?? projectId;
    if (!canEdit || !rootProjectId || !showModules) return;
    const projectRootId = getMindMapProjectNodeId(rootProjectId);
    setDraft((prev) => {
      if (!prev || prev.parentNodeId !== projectRootId) return prev;
      return {
        ...prev,
        kind: prev.kind === "module" ? "work_item" : "module",
        moduleId: null,
        parentIssueId: null,
        insertAfterNodeId: null,
      };
    });
  }, [canEdit, project?.id, projectId, showModules]);

  const handleCommitRename = useCallback(
    async (node: TMindMapTreeNode, nextName: string) => {
      if (!canEdit || !workspaceSlug || !projectId) return;
      if (node.kind === "module" && !showModules) return;
      setEditingNodeId(null);
      try {
        if (node.kind === "module") {
          await updateModuleDetails(workspaceSlug, projectId, node.entityId, { name: nextName });
          setToast({ type: "success", title: t("issue.mind_map.module_updated") });
        } else if (node.kind === "work_item" && updateIssue) {
          await updateIssue(projectId, node.entityId, { name: nextName });
        }
      } catch {
        setToast({
          type: "error",
          title: node.kind === "module" ? t("issue.mind_map.module_update_error") : t("toast.error"),
        });
      } finally {
        focusCanvas();
      }
    },
    [canEdit, workspaceSlug, projectId, showModules, updateModuleDetails, updateIssue, t, focusCanvas]
  );

  const handleDropWorkItem = useCallback(
    async (draggedNode: TMindMapTreeNode, targetNode: TMindMapTreeNode) => {
      if (!canEdit || !workspaceSlug || !projectId || !updateIssue || inFlightMutationRef.current) return;
      if (targetNode.kind === "module" && !showModules) return;
      const issue = issueMap[draggedNode.entityId];
      if (!issue) return;

      // `issue` is live, so the parent has to be kept before it changes
      const originalParentId = issue.parent_id ?? null;
      let isParentChanged = false;
      const moveToParent = async (parentId: string | null) => {
        if (originalParentId === parentId) return;
        await updateIssue(projectId, issue.id, { parent_id: parentId });
        isParentChanged = true;
      };

      inFlightMutationRef.current = true;
      try {
        if (targetNode.kind === "project") {
          await moveToParent(null);
          if (draggedNode.moduleId) {
            await changeModulesInIssue(workspaceSlug, projectId, issue.id, [], [draggedNode.moduleId]);
          }
          // Only select root scope if no other visible modules still hold this issue
          const remainingVisibleModuleId = (issue.module_ids ?? []).find(
            (mid) => mid !== draggedNode.moduleId && Boolean(moduleMap[mid] && !moduleMap[mid]?.archived_at)
          );
          setSelectedNodeId(getMindMapIssueNodeId(remainingVisibleModuleId ?? "root", issue.id));
        } else if (targetNode.kind === "module") {
          const targetModuleId = targetNode.entityId;
          await moveToParent(null);
          const currentModuleIds = issue.module_ids ?? [];
          const addModuleIds = currentModuleIds.includes(targetModuleId) ? [] : [targetModuleId];
          const removeModuleIds =
            draggedNode.moduleId && draggedNode.moduleId !== targetModuleId ? [draggedNode.moduleId] : [];
          if (addModuleIds.length > 0 || removeModuleIds.length > 0) {
            await changeModulesInIssue(workspaceSlug, projectId, issue.id, addModuleIds, removeModuleIds);
          }
          setSelectedNodeId(getMindMapIssueNodeId(targetModuleId, issue.id));
        } else if (targetNode.kind === "work_item") {
          await moveToParent(targetNode.entityId);
          const targetModuleId = targetNode.moduleId;
          const currentModuleIds = issue.module_ids ?? [];
          const addModuleIds = targetModuleId && !currentModuleIds.includes(targetModuleId) ? [targetModuleId] : [];
          const removeModuleIds =
            draggedNode.moduleId && draggedNode.moduleId !== targetModuleId ? [draggedNode.moduleId] : [];
          if (addModuleIds.length > 0 || removeModuleIds.length > 0) {
            await changeModulesInIssue(workspaceSlug, projectId, issue.id, addModuleIds, removeModuleIds);
          }
          const scope = targetModuleId ?? "root";
          setSelectedNodeId(getMindMapIssueNodeId(scope, issue.id));
        }
        setToast({ type: "success", title: t("issue.mind_map.reparent_success") });
      } catch {
        // The modules could not be changed: the work item goes back to where it was
        if (isParentChanged) {
          try {
            await updateIssue(projectId, issue.id, { parent_id: originalParentId });
          } catch {
            // Best-effort rollback
          }
        }
        setToast({ type: "error", title: t("issue.mind_map.reparent_error") });
      } finally {
        inFlightMutationRef.current = false;
      }
    },
    [canEdit, workspaceSlug, projectId, updateIssue, showModules, issueMap, moduleMap, changeModulesInIssue, t]
  );

  const handleEdgeRelationAction = useCallback(
    async (params: { sourceIssueId: string; targetIssueId: string; action: TEdgeRelationAction }) => {
      if (!canEdit || !workspaceSlug || !projectId || !updateIssue || inFlightMutationRef.current) return;
      const { sourceIssueId, targetIssueId, action } = params;
      const sourceIssue = issueMap[sourceIssueId];
      const targetIssue = issueMap[targetIssueId];
      if (!sourceIssue || !targetIssue) return;

      const isCurrentlyParentChild = targetIssue.parent_id === sourceIssueId;
      const isCurrentlyDependent = Boolean(targetIssue.blocked_by_issues?.some((b) => b.id === sourceIssueId));

      // Two work items have at most one relation, and the server silently keeps an existing one instead of adding another
      const fetchRelationWithSource = async () => {
        const relations = await fetchRelations(workspaceSlug, projectId, targetIssueId);
        return (Object.keys(relations) as TIssueRelationTypes[]).find((relationType) =>
          relations[relationType]?.some((relatedIssue) => relatedIssue.id === sourceIssueId)
        );
      };

      inFlightMutationRef.current = true;
      // "unconfirmed" is only in the store so far, "created" was added on the server by this call
      let dependencyStatus: "unchanged" | "unconfirmed" | "created" = "unchanged";
      let addedModuleIds: string[] = [];
      try {
        if (action === "sub_only") {
          if (!isCurrentlyParentChild) {
            await updateIssue(projectId, targetIssueId, { parent_id: sourceIssueId });
          }
          if (isCurrentlyDependent) {
            await removeRelation(workspaceSlug, projectId, targetIssueId, "blocked_by", sourceIssueId);
          }
          setToast({ type: "success", title: t("issue.mind_map.edge_updated_sub_only") });
        } else if (action === "dep_only") {
          // Create dependency first so the card stays horizontally chained right next to source with zero jump
          if (!isCurrentlyDependent) {
            const existingRelation = await fetchRelationWithSource();
            if (existingRelation && existingRelation !== "blocked_by") throw new Error("Another relation exists");
            if (!existingRelation) {
              await createRelation(workspaceSlug, projectId, targetIssueId, "blocked_by", [sourceIssueId]);
              dependencyStatus = "unconfirmed";
              if ((await fetchRelationWithSource()) !== "blocked_by") throw new Error("The dependency was not saved");
              dependencyStatus = "created";
            }
          }
          if (isCurrentlyParentChild) {
            // Keep target in the same module(s) as source when promoting out of sub-item so they stay in the same scope
            if (!sourceIssue.parent_id && sourceIssue.module_ids?.length) {
              const targetModuleIds = targetIssue.module_ids ?? [];
              const missingModuleIds = sourceIssue.module_ids.filter((mid) => !targetModuleIds.includes(mid));
              if (missingModuleIds.length > 0) {
                await changeModulesInIssue(workspaceSlug, projectId, targetIssueId, missingModuleIds, []);
                addedModuleIds = missingModuleIds;
              }
            }
            await updateIssue(projectId, targetIssueId, { parent_id: sourceIssue.parent_id ?? null });
          }
          setToast({
            type: "success",
            title: t("issue.mind_map.dependency_created", {
              prerequisite: sourceIssue.name,
              dependent: targetIssue.name,
            }),
          });
        } else if (action === "remove_dep") {
          if (isCurrentlyDependent) {
            await removeRelation(workspaceSlug, projectId, targetIssueId, "blocked_by", sourceIssueId);
          }
          setToast({ type: "success", title: t("issue.mind_map.edge_removed_dep") });
        }
      } catch {
        // Undo what was done before the failure. Removing a relation on the server takes whichever one the two work
        // items have, so one that this call did not create is only taken out of the store.
        try {
          if (dependencyStatus !== "unchanged") {
            const onlyInStore = dependencyStatus === "unconfirmed";
            await removeRelation(workspaceSlug, projectId, targetIssueId, "blocked_by", sourceIssueId, onlyInStore);
          }
          if (addedModuleIds.length > 0) {
            await changeModulesInIssue(workspaceSlug, projectId, targetIssueId, [], addedModuleIds);
          }
        } catch {
          // Best-effort rollback
        }
        setToast({ type: "error", title: t("issue.mind_map.dependency_error") });
      } finally {
        inFlightMutationRef.current = false;
      }
    },
    [
      canEdit,
      workspaceSlug,
      projectId,
      updateIssue,
      issueMap,
      createRelation,
      fetchRelations,
      removeRelation,
      changeModulesInIssue,
      t,
    ]
  );

  const handleOpenWorkItemPeek = useCallback(
    (issue: TIssue) => {
      if (!workspaceSlug || !issue.project_id) return;
      setPeekIssue({
        workspaceSlug,
        projectId: issue.project_id,
        issueId: issue.id,
        isArchived: Boolean(issue.archived_at),
      });
    },
    [workspaceSlug, setPeekIssue]
  );

  const handleOpenModule = useCallback(
    (moduleId: string) => {
      if (!workspaceSlug || !projectId || !showModules) return;
      router.push(`/${workspaceSlug}/projects/${projectId}/modules/${moduleId}`);
    },
    [workspaceSlug, projectId, showModules, router]
  );

  const callbacks: TMindMapCallbacks = useMemo(
    () => ({
      onSelectNode: (nodeId) => setSelectedNodeId(nodeId),
      onStartAddModule: handleStartAddModule,
      onStartAddWorkItem: handleStartAddWorkItem,
      onStartRename: (nodeId) => {
        if (!canEdit) return;
        setDraft(null);
        setEditingNodeId(nodeId);
      },
      onCancelRename: () => {
        setEditingNodeId(null);
        focusCanvas();
      },
      onCommitRename: handleCommitRename,
      onCommitDraft: handleCommitDraft,
      onCancelDraft: handleCancelDraft,
      onToggleDraftKind: handleToggleDraftKind,
      onToggleCollapse: handleToggleCollapse,
      onOpenWorkItemPeek: handleOpenWorkItemPeek,
      onOpenModule: handleOpenModule,
      onRequestDeleteIssue: (issue) => {
        if (!canEdit) return;
        setIssueToDelete(issue);
      },
      onRequestDeleteModule: (mod) => {
        if (!canEdit || !showModules) return;
        setModuleToDelete(mod);
      },
    }),
    [
      canEdit,
      showModules,
      handleStartAddModule,
      handleStartAddWorkItem,
      focusCanvas,
      handleCommitRename,
      handleCommitDraft,
      handleCancelDraft,
      handleToggleDraftKind,
      handleToggleCollapse,
      handleOpenWorkItemPeek,
      handleOpenModule,
    ]
  );

  const handleLoadMoreIssues = useCallback(() => {
    void loadMindMapIssues(true);
  }, [loadMindMapIssues]);

  if (isInitialLoading || !project || !layout) {
    return <MindMapLayoutLoader />;
  }

  return (
    <LayoutErrorBoundary key={projectId ?? "mind-map"}>
      <MindMapCanvas
        project={project}
        layout={layout}
        moduleMap={moduleMap}
        issuesMap={issueMap}
        issueInputMap={issueInputMap}
        getStateById={getStateById}
        displayProperties={displayProperties}
        showModules={showModules}
        canEdit={canEdit}
        isPeekOpen={isPeekOpen}
        selectedNodeId={selectedNodeId}
        editingNodeId={editingNodeId}
        isDraftSubmitting={isDraftSubmitting}
        hasMoreIssues={hasNextPage}
        isLoadingMore={isLoadingMore}
        totalWorkItemCount={visibleIssues.length}
        moduleCount={visibleModules.length}
        callbacks={callbacks}
        onDropWorkItem={handleDropWorkItem}
        onEdgeRelationAction={handleEdgeRelationAction}
        onExpandAll={handleExpandAll}
        onCollapseAll={handleCollapseAll}
        onLoadMoreIssues={handleLoadMoreIssues}
        containerRef={containerRef}
      />

      {issueToDelete && (
        <DeleteIssueModal
          data={issueToDelete}
          isOpen={Boolean(issueToDelete)}
          handleClose={() => {
            setIssueToDelete(null);
            focusCanvas();
          }}
          onSubmit={async () => {
            await removeIssue(issueToDelete.project_id, issueToDelete.id);
            setIssueToDelete(null);
            if (projectId) setSelectedNodeId(getMindMapProjectNodeId(projectId));
            focusCanvas();
          }}
        />
      )}

      {moduleToDelete && (
        <DeleteModuleModal
          data={moduleToDelete}
          isOpen={Boolean(moduleToDelete)}
          onClose={() => {
            const closedModuleId = moduleToDelete.id;
            setModuleToDelete(null);
            if (projectId && !moduleMap[closedModuleId]) {
              setSelectedNodeId(getMindMapProjectNodeId(projectId));
            }
            focusCanvas();
          }}
        />
      )}
    </LayoutErrorBoundary>
  );
});
