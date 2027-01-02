/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TMindMapNodeKind = "project" | "module" | "work_item" | "draft";

export type TMindMapProjectInput = {
  id: string;
  name: string;
  identifier?: string;
};

export type TMindMapModuleInput = {
  id: string;
  name: string;
  status?: string;
  sort_order?: number | null;
};

export type TMindMapIssueInput = {
  id: string;
  name: string;
  parent_id: string | null;
  module_ids?: string[] | null;
  blocked_by_ids?: string[] | null;
  sort_order?: number | null;
};

export type TMindMapDraft = {
  id: string;
  kind: "module" | "work_item";
  parentNodeId: string;
  moduleId: string | null;
  parentIssueId: string | null;
  insertAfterNodeId?: string | null;
};

export type TMindMapEdgeRelation = "hierarchy" | "dependency";

export type TMindMapTreeNode = {
  id: string;
  kind: TMindMapNodeKind;
  entityId: string;
  label: string;
  parentNodeId: string | null;
  structuralParentNodeId: string | null;
  parentRelation: TMindMapEdgeRelation;
  moduleId: string | null;
  parentIssueId: string | null;
  multiModuleCount: number;
  depth: number;
  directChildCount: number;
  totalDescendantCount: number;
  children: TMindMapTreeNode[];
  draftKind?: "module" | "work_item";
};

export type TMindMapLayoutDimensions = {
  nodeWidth: Record<TMindMapNodeKind, number>;
  nodeHeight: Record<TMindMapNodeKind, number>;
  horizontalGap: number;
  verticalGap: number;
  topLevelGroupGap: number;
};

export const DEFAULT_MIND_MAP_LAYOUT_DIMENSIONS: TMindMapLayoutDimensions = {
  nodeWidth: {
    project: 224,
    module: 236,
    work_item: 260,
    draft: 268,
  },
  nodeHeight: {
    project: 56,
    module: 62,
    work_item: 64,
    draft: 72,
  },
  horizontalGap: 96,
  verticalGap: 28,
  topLevelGroupGap: 32,
};

export type TMindMapLayoutNode = {
  id: string;
  treeNode: TMindMapTreeNode;
  x: number;
  y: number;
  width: number;
  height: number;
  isCollapsed: boolean;
};

export type TMindMapLayoutEdge = {
  id: string;
  source: string;
  target: string;
  sourceKind: TMindMapNodeKind;
  targetKind: TMindMapNodeKind;
  relation: TMindMapEdgeRelation;
};

export type TMindMapLayoutResult = {
  root: TMindMapTreeNode;
  nodes: TMindMapLayoutNode[];
  edges: TMindMapLayoutEdge[];
  nodeMap: Map<string, TMindMapLayoutNode>;
  treeNodeMap: Map<string, TMindMapTreeNode>;
};

export const getMindMapProjectNodeId = (projectId: string) => `project:${projectId}`;
export const getMindMapModuleNodeId = (moduleId: string) => `module:${moduleId}`;
export const getMindMapIssueNodeId = (scope: string, issueId: string) => `issue:${scope}:${issueId}`;

const compareBySortOrderThenName = (
  a: { sort_order?: number | null; name: string },
  b: { sort_order?: number | null; name: string }
) => {
  const orderA = a.sort_order ?? Number.MAX_SAFE_INTEGER;
  const orderB = b.sort_order ?? Number.MAX_SAFE_INTEGER;
  if (orderA !== orderB) return orderA - orderB;
  return a.name.localeCompare(b.name);
};

/**
 * Checks whether `candidateIssueId` is a descendant of `ancestorIssueId`
 * by walking `parent_id` links upward with cycle protection.
 */
export function isDescendantWorkItem(
  ancestorIssueId: string,
  candidateIssueId: string,
  issueById: Map<string, TMindMapIssueInput>
): boolean {
  if (ancestorIssueId === candidateIssueId) return false;
  const visited = new Set<string>([candidateIssueId]);
  let current = issueById.get(candidateIssueId);

  while (current?.parent_id) {
    if (current.parent_id === ancestorIssueId) return true;
    if (visited.has(current.parent_id)) return false;
    visited.add(current.parent_id);
    current = issueById.get(current.parent_id);
  }

  return false;
}

export const MAX_MIND_MAP_DEPTH = 64;

/**
 * Checks whether adding `dependentIssueId blocked_by blockerIssueId` would create a dependency cycle
 * (i.e. `blockerIssueId` already depends on `dependentIssueId` directly or transitively).
 */
export function wouldCreateDependencyCycle(
  dependentIssueId: string,
  blockerIssueId: string,
  issueById: Map<string, TMindMapIssueInput>
): boolean {
  if (dependentIssueId === blockerIssueId) return true;
  const visited = new Set<string>([blockerIssueId]);
  const queue: string[] = [blockerIssueId];

  for (let head = 0; head < queue.length; head += 1) {
    const currentId = queue[head]!;
    const current = issueById.get(currentId);
    for (const nextBlockerId of current?.blocked_by_ids ?? []) {
      if (nextBlockerId === dependentIssueId) return true;
      if (!visited.has(nextBlockerId)) {
        visited.add(nextBlockerId);
        queue.push(nextBlockerId);
      }
    }
  }

  return false;
}

/**
 * Checks whether `draggedNode` can depend on `targetNode` (`draggedNode blocked_by targetNode`)
 * without duplicating an existing dependency or creating a dependency cycle.
 */
export function canSetWorkItemDependency(
  draggedNode: TMindMapTreeNode,
  targetNode: TMindMapTreeNode,
  issueById: Map<string, TMindMapIssueInput>
): boolean {
  if (draggedNode.kind !== "work_item" || targetNode.kind !== "work_item") return false;
  if (draggedNode.entityId === targetNode.entityId) return false;
  const draggedIssue = issueById.get(draggedNode.entityId);
  if (draggedIssue?.blocked_by_ids?.includes(targetNode.entityId)) return false;
  if (wouldCreateDependencyCycle(draggedNode.entityId, targetNode.entityId, issueById)) return false;
  return true;
}

/**
 * Checks whether `draggedNode` can become a sub-work item of `targetNode`
 * without creating a parent-child cycle or performing a no-op drop onto its current parent.
 */
export function canReparentWorkItemNode(
  draggedNode: TMindMapTreeNode,
  targetNode: TMindMapTreeNode,
  issueById: Map<string, TMindMapIssueInput>
): boolean {
  if (draggedNode.kind !== "work_item" || targetNode.kind !== "work_item") return false;
  if (draggedNode.entityId === targetNode.entityId) return false;
  if (draggedNode.parentIssueId === targetNode.entityId) return false;
  if (isDescendantWorkItem(draggedNode.entityId, targetNode.entityId, issueById)) return false;
  return true;
}

/**
 * Determines whether `draggedNode` can be dropped onto `targetNode`:
 * - onto Project / Module: moves work item to top-level / target module
 * - onto another Work Item: reparents as a sub-work item (without cycles)
 */
export function canDropMindMapNode(
  draggedNode: TMindMapTreeNode,
  targetNode: TMindMapTreeNode,
  issueById: Map<string, TMindMapIssueInput>
): boolean {
  if (draggedNode.kind !== "work_item") return false;
  if (targetNode.kind === "draft") return false;
  if (draggedNode.id === targetNode.id) return false;

  if (targetNode.kind === "work_item") {
    return canReparentWorkItemNode(draggedNode, targetNode, issueById);
  }

  if (targetNode.kind === "project") {
    if (draggedNode.parentIssueId === null && draggedNode.moduleId === null) return false;
    return true;
  }

  if (targetNode.kind === "module") {
    if (draggedNode.parentIssueId === null && draggedNode.moduleId === targetNode.entityId) return false;
    return true;
  }

  if (draggedNode.parentNodeId === targetNode.id) return false;

  return true;
}

/**
 * Finds all issue IDs whose parent chain participates in or leads into a cycle in O(N) time.
 */
function findParentCycleIssueIds(issueById: Map<string, TMindMapIssueInput>): Set<string> {
  // 0 = unvisited, 1 = visiting, 2 = safe, 3 = cycle
  const state = new Map<string, number>();
  const cyclic = new Set<string>();

  for (const issueId of issueById.keys()) {
    if (state.has(issueId)) continue;
    const path: string[] = [];
    let currentId: string | null | undefined = issueId;
    let isCyclic = false;

    while (currentId && issueById.has(currentId)) {
      const currentState = state.get(currentId);
      if (currentState === 2) {
        isCyclic = false;
        break;
      }
      if (currentState === 1 || currentState === 3) {
        isCyclic = true;
        break;
      }
      state.set(currentId, 1);
      path.push(currentId);
      const nextParent: string | null | undefined = issueById.get(currentId)?.parent_id;
      if (nextParent === currentId) {
        isCyclic = true;
        break;
      }
      currentId = nextParent;
    }

    const finalState = isCyclic ? 3 : 2;
    for (const id of path) {
      state.set(id, finalState);
      if (isCyclic) cyclic.add(id);
    }
  }

  return cyclic;
}

function computeDescendantCounts(node: TMindMapTreeNode): number {
  let total = 0;
  let direct = 0;
  for (const child of node.children) {
    if (child.kind === "draft") continue;
    direct += 1;
    total += 1 + computeDescendantCounts(child);
  }
  node.directChildCount = direct;
  node.totalDescendantCount = total;
  return total;
}

export type TBuildMindMapTreeParams = {
  project: TMindMapProjectInput;
  modules: TMindMapModuleInput[];
  issues: TMindMapIssueInput[];
  showModules?: boolean;
  draft?: TMindMapDraft | null;
};

/**
 * Resolves horizontal prerequisite dependency chains among a list of sibling work items
 * sharing the same structural container (Project, Module, or parent work item).
 * Each dependent item is attached horizontally after a single primary prerequisite
 * (avoiding cycles and preferring the most immediate predecessor in a chain).
 */
function resolveSiblingDependencyChains(siblingIssues: TMindMapIssueInput[]): {
  roots: TMindMapIssueInput[];
  dependentsByBlockerId: Map<string, TMindMapIssueInput[]>;
} {
  const siblingIds = new Set(siblingIssues.map((issue) => issue.id));
  const primaryBlockerByIssueId = new Map<string, string>();
  const siblingBlockersByIssueId = new Map<string, string[]>();

  for (const issue of siblingIssues) {
    const blockers = (issue.blocked_by_ids ?? []).filter((id) => id !== issue.id && siblingIds.has(id));
    if (blockers.length > 0) {
      siblingBlockersByIssueId.set(issue.id, blockers);
    }
  }

  const createsPrimaryCycle = (issueId: string, candidateBlockerId: string): boolean => {
    let cursor: string | undefined = candidateBlockerId;
    const seen = new Set<string>([issueId]);
    while (cursor) {
      if (seen.has(cursor)) return true;
      seen.add(cursor);
      cursor = primaryBlockerByIssueId.get(cursor);
    }
    return false;
  };

  for (const issue of siblingIssues) {
    const candidates = siblingBlockersByIssueId.get(issue.id);
    if (!candidates || candidates.length === 0) continue;

    let chosen: string | null = null;
    for (const candidate of candidates) {
      if (createsPrimaryCycle(issue.id, candidate)) continue;
      const isSuperseded = candidates.some(
        (other) => other !== candidate && siblingBlockersByIssueId.get(other)?.includes(candidate)
      );
      if (!isSuperseded) {
        chosen = candidate;
        break;
      }
      if (!chosen) chosen = candidate;
    }

    if (chosen) {
      primaryBlockerByIssueId.set(issue.id, chosen);
    }
  }

  const dependentsByBlockerId = new Map<string, TMindMapIssueInput[]>();
  const roots: TMindMapIssueInput[] = [];

  for (const issue of siblingIssues) {
    const primaryBlocker = primaryBlockerByIssueId.get(issue.id);
    if (primaryBlocker) {
      const list = dependentsByBlockerId.get(primaryBlocker) ?? [];
      list.push(issue);
      dependentsByBlockerId.set(primaryBlocker, list);
    } else {
      roots.push(issue);
    }
  }

  return { roots, dependentsByBlockerId };
}

/**
 * Builds the hierarchical Project -> Module / Work Item -> Sub-work item tree,
 * chaining same-scope prerequisite dependencies horizontally left-to-right.
 */
export function buildMindMapTree(params: TBuildMindMapTreeParams): TMindMapTreeNode {
  const { project, modules, issues, showModules = true, draft = null } = params;

  const rootId = getMindMapProjectNodeId(project.id);
  const rootNode: TMindMapTreeNode = {
    id: rootId,
    kind: "project",
    entityId: project.id,
    label: project.name,
    parentNodeId: null,
    structuralParentNodeId: null,
    parentRelation: "hierarchy",
    moduleId: null,
    parentIssueId: null,
    multiModuleCount: 0,
    depth: 0,
    directChildCount: 0,
    totalDescendantCount: 0,
    children: [],
  };

  const issueById = new Map<string, TMindMapIssueInput>();
  for (const issue of issues) {
    issueById.set(issue.id, issue);
  }

  const cyclicParentIds = findParentCycleIssueIds(issueById);
  const childrenByParentId = new Map<string, TMindMapIssueInput[]>();
  const topLevelIssues: TMindMapIssueInput[] = [];

  for (const issue of issues) {
    const hasValidParent =
      Boolean(issue.parent_id) &&
      issue.parent_id !== issue.id &&
      issueById.has(issue.parent_id!) &&
      !cyclicParentIds.has(issue.id);

    if (hasValidParent && issue.parent_id) {
      const list = childrenByParentId.get(issue.parent_id) ?? [];
      list.push(issue);
      childrenByParentId.set(issue.parent_id, list);
    } else {
      topLevelIssues.push(issue);
    }
  }

  for (const list of childrenByParentId.values()) {
    list.sort(compareBySortOrderThenName);
  }
  topLevelIssues.sort(compareBySortOrderThenName);

  const sortedModules = showModules ? modules.toSorted(compareBySortOrderThenName) : [];
  const visibleModuleIds = new Set(sortedModules.map((m) => m.id));

  const buildIssueSubtree = (
    issue: TMindMapIssueInput,
    scope: string,
    parentNodeId: string,
    structuralParentNodeId: string,
    parentRelation: TMindMapEdgeRelation,
    moduleId: string | null,
    depth: number,
    multiModuleCountMap: Map<string, number>,
    siblingDependentsByBlockerId: Map<string, TMindMapIssueInput[]>,
    ancestors: Set<string>
  ): TMindMapTreeNode => {
    const nodeId = getMindMapIssueNodeId(scope, issue.id);
    const childNodes: TMindMapTreeNode[] = [];

    if (depth < MAX_MIND_MAP_DEPTH) {
      ancestors.add(issue.id);

      // 1. Direct sub-work items (hierarchy edges, with their own sibling dependency chains)
      const directSubIssues = (childrenByParentId.get(issue.id) ?? []).filter((child) => !ancestors.has(child.id));
      if (directSubIssues.length > 0) {
        const { roots: subRoots, dependentsByBlockerId: subDependents } =
          resolveSiblingDependencyChains(directSubIssues);
        for (const subRoot of subRoots) {
          childNodes.push(
            buildIssueSubtree(
              subRoot,
              scope,
              nodeId,
              nodeId,
              "hierarchy",
              moduleId,
              depth + 1,
              multiModuleCountMap,
              subDependents,
              ancestors
            )
          );
        }
      }

      // 2. Same-scope sibling work items that have this issue as their primary prerequisite (dependency edges)
      const chainedDependents = (siblingDependentsByBlockerId.get(issue.id) ?? []).filter(
        (dep) => !ancestors.has(dep.id)
      );
      for (const dependentIssue of chainedDependents) {
        childNodes.push(
          buildIssueSubtree(
            dependentIssue,
            scope,
            nodeId,
            structuralParentNodeId,
            "dependency",
            moduleId,
            depth + 1,
            multiModuleCountMap,
            siblingDependentsByBlockerId,
            ancestors
          )
        );
      }

      ancestors.delete(issue.id);
    }

    return {
      id: nodeId,
      kind: "work_item",
      entityId: issue.id,
      label: issue.name,
      parentNodeId,
      structuralParentNodeId,
      parentRelation,
      moduleId,
      parentIssueId: issue.parent_id,
      multiModuleCount: multiModuleCountMap.get(issue.id) ?? 0,
      depth,
      directChildCount: 0,
      totalDescendantCount: 0,
      children: childNodes,
    };
  };

  // Level 1a: Module branches
  for (const mod of sortedModules) {
    const moduleNodeId = getMindMapModuleNodeId(mod.id);
    const moduleIssues = topLevelIssues.filter((issue) => issue.module_ids?.includes(mod.id));
    const multiModuleCountMap = new Map<string, number>();
    for (const issue of moduleIssues) {
      const visibleCount = (issue.module_ids ?? []).filter((mid) => visibleModuleIds.has(mid)).length;
      if (visibleCount > 1) multiModuleCountMap.set(issue.id, visibleCount);
    }

    const { roots: moduleRootIssues, dependentsByBlockerId } = resolveSiblingDependencyChains(moduleIssues);
    const moduleChildren = moduleRootIssues.map((issue) =>
      buildIssueSubtree(
        issue,
        mod.id,
        moduleNodeId,
        moduleNodeId,
        "hierarchy",
        mod.id,
        2,
        multiModuleCountMap,
        dependentsByBlockerId,
        new Set<string>()
      )
    );

    rootNode.children.push({
      id: moduleNodeId,
      kind: "module",
      entityId: mod.id,
      label: mod.name,
      parentNodeId: rootId,
      structuralParentNodeId: rootId,
      parentRelation: "hierarchy",
      moduleId: mod.id,
      parentIssueId: null,
      multiModuleCount: 0,
      depth: 1,
      directChildCount: 0,
      totalDescendantCount: 0,
      children: moduleChildren,
    });
  }

  // Level 1b: Direct top-level work items (not belonging to any visible module)
  const unassignedTopLevelIssues = topLevelIssues.filter((issue) => {
    const belongsToVisibleModule = showModules && (issue.module_ids ?? []).some((mid) => visibleModuleIds.has(mid));
    return !belongsToVisibleModule;
  });

  const { roots: unassignedRoots, dependentsByBlockerId: unassignedDependents } =
    resolveSiblingDependencyChains(unassignedTopLevelIssues);
  const emptyMultiModuleMap = new Map<string, number>();

  for (const issue of unassignedRoots) {
    rootNode.children.push(
      buildIssueSubtree(
        issue,
        "root",
        rootId,
        rootId,
        "hierarchy",
        null,
        1,
        emptyMultiModuleMap,
        unassignedDependents,
        new Set<string>()
      )
    );
  }

  // Insert active draft node if present
  if (draft) {
    const findNode = (current: TMindMapTreeNode): TMindMapTreeNode | null => {
      if (current.id === draft.parentNodeId) return current;
      for (const child of current.children) {
        const found = findNode(child);
        if (found) return found;
      }
      return null;
    };

    const parentNode = findNode(rootNode);
    if (parentNode) {
      const draftNode: TMindMapTreeNode = {
        id: draft.id,
        kind: "draft",
        entityId: draft.id,
        label: "",
        parentNodeId: parentNode.id,
        structuralParentNodeId: parentNode.id,
        parentRelation: "hierarchy",
        moduleId: draft.moduleId,
        parentIssueId: draft.parentIssueId,
        multiModuleCount: 0,
        depth: parentNode.depth + 1,
        directChildCount: 0,
        totalDescendantCount: 0,
        children: [],
        draftKind: draft.kind,
      };

      if (draft.insertAfterNodeId) {
        const siblingIndex = parentNode.children.findIndex((c) => c.id === draft.insertAfterNodeId);
        if (siblingIndex >= 0) {
          parentNode.children.splice(siblingIndex + 1, 0, draftNode);
        } else {
          parentNode.children.push(draftNode);
        }
      } else if (parentNode.kind === "project" && draft.kind === "module") {
        let lastModuleIndex = -1;
        for (let i = 0; i < parentNode.children.length; i += 1) {
          if (parentNode.children[i]?.kind === "module") {
            lastModuleIndex = i;
          }
        }
        parentNode.children.splice(lastModuleIndex + 1, 0, draftNode);
      } else {
        parentNode.children.push(draftNode);
      }
    }
  }

  computeDescendantCounts(rootNode);
  return rootNode;
}

/**
 * Lays out a Mind Map tree left-to-right with clean vertical centering.
 */
export function layoutMindMapTree(
  root: TMindMapTreeNode,
  collapsedNodeIds: ReadonlySet<string>,
  dimensions: TMindMapLayoutDimensions = DEFAULT_MIND_MAP_LAYOUT_DIMENSIONS
): TMindMapLayoutResult {
  const treeNodeMap = new Map<string, TMindMapTreeNode>();
  const indexTree = (node: TMindMapTreeNode) => {
    treeNodeMap.set(node.id, node);
    for (const child of node.children) {
      indexTree(child);
    }
  };
  indexTree(root);

  const containsDraft = new Set<string>();
  const markDraftAncestors = (node: TMindMapTreeNode): boolean => {
    let hasDraft = node.kind === "draft";
    for (const child of node.children) {
      if (markDraftAncestors(child)) {
        hasDraft = true;
      }
    }
    if (hasDraft) containsDraft.add(node.id);
    return hasDraft;
  };
  markDraftAncestors(root);

  const isNodeCollapsed = (node: TMindMapTreeNode) =>
    node.kind !== "project" && node.children.length > 0 && collapsedNodeIds.has(node.id) && !containsDraft.has(node.id);

  const getChildGap = (parent: TMindMapTreeNode, prev: TMindMapTreeNode, next: TMindMapTreeNode) => {
    if (parent.kind === "project" && prev.kind !== next.kind) {
      return dimensions.topLevelGroupGap;
    }
    if (prev.parentRelation !== next.parentRelation) {
      return dimensions.topLevelGroupGap;
    }
    return dimensions.verticalGap;
  };

  // Pass 1: measure subtree heights
  const subtreeHeightMap = new Map<string, number>();
  const measure = (node: TMindMapTreeNode): number => {
    const selfHeight = dimensions.nodeHeight[node.kind];
    if (node.children.length === 0 || isNodeCollapsed(node)) {
      subtreeHeightMap.set(node.id, selfHeight);
      return selfHeight;
    }

    let childrenHeight = 0;
    for (let i = 0; i < node.children.length; i += 1) {
      const child = node.children[i]!;
      childrenHeight += measure(child);
      if (i > 0) {
        childrenHeight += getChildGap(node, node.children[i - 1]!, child);
      }
    }

    const totalHeight = Math.max(selfHeight, childrenHeight);
    subtreeHeightMap.set(node.id, totalHeight);
    return totalHeight;
  };
  measure(root);

  // Pass 2: assign positions
  const nodes: TMindMapLayoutNode[] = [];
  const edges: TMindMapLayoutEdge[] = [];
  const nodeMap = new Map<string, TMindMapLayoutNode>();

  const place = (node: TMindMapTreeNode, x: number, topY: number) => {
    const width = dimensions.nodeWidth[node.kind];
    const height = dimensions.nodeHeight[node.kind];
    const subtreeHeight = subtreeHeightMap.get(node.id) ?? height;
    const y = topY + (subtreeHeight - height) / 2;
    const collapsed = isNodeCollapsed(node);

    const layoutNode: TMindMapLayoutNode = {
      id: node.id,
      treeNode: node,
      x,
      y,
      width,
      height,
      isCollapsed: collapsed,
    };
    nodes.push(layoutNode);
    nodeMap.set(node.id, layoutNode);

    if (collapsed || node.children.length === 0) return;

    let childrenTotalHeight = 0;
    for (let i = 0; i < node.children.length; i += 1) {
      const child = node.children[i]!;
      childrenTotalHeight += subtreeHeightMap.get(child.id) ?? dimensions.nodeHeight[child.kind];
      if (i > 0) {
        childrenTotalHeight += getChildGap(node, node.children[i - 1]!, child);
      }
    }

    let cursorY = topY + (subtreeHeight - childrenTotalHeight) / 2;
    const childX = x + width + dimensions.horizontalGap;

    for (let i = 0; i < node.children.length; i += 1) {
      const child = node.children[i]!;
      if (i > 0) {
        cursorY += getChildGap(node, node.children[i - 1]!, child);
      }
      edges.push({
        id: `${node.id}->${child.id}`,
        source: node.id,
        target: child.id,
        sourceKind: node.kind,
        targetKind: child.kind,
        relation: child.parentRelation,
      });
      place(child, childX, cursorY);
      cursorY += subtreeHeightMap.get(child.id) ?? dimensions.nodeHeight[child.kind];
    }
  };

  place(root, 0, 0);

  return {
    root,
    nodes,
    edges,
    nodeMap,
    treeNodeMap,
  };
}

/**
 * Resolves the node that is selected on screen: the node itself, or its nearest visible ancestor when a collapsed
 * branch hides it. Falls back to the project root when the node is gone.
 */
export function getVisibleMindMapNode(nodeId: string | null, layout: TMindMapLayoutResult): TMindMapTreeNode {
  let current = nodeId ? layout.treeNodeMap.get(nodeId) : undefined;
  while (current && !layout.nodeMap.has(current.id)) {
    current = current.parentNodeId ? layout.treeNodeMap.get(current.parentNodeId) : undefined;
  }
  return current ?? layout.root;
}

/**
 * The parent that a sibling of `node` gets: the work item that `node` hangs under on the map. It is null when the node
 * is drawn at top level, also if its own parent exists but is archived or not loaded.
 */
export function getMindMapSiblingParentIssueId(node: TMindMapTreeNode, layout: TMindMapLayoutResult): string | null {
  const parent = node.structuralParentNodeId ? layout.treeNodeMap.get(node.structuralParentNodeId) : undefined;
  return parent?.kind === "work_item" ? parent.entityId : null;
}

/**
 * Finds the node that a card is dropped on: the one whose box contains the centre of the dragged card.
 * `position` is the top left corner of the dragged card.
 */
export function findMindMapDropTarget(
  draggedNodeId: string,
  position: { x: number; y: number },
  layout: TMindMapLayoutResult
): TMindMapLayoutNode | null {
  const dragged = layout.nodeMap.get(draggedNodeId);
  if (!dragged) return null;
  const centerX = position.x + dragged.width / 2;
  const centerY = position.y + dragged.height / 2;
  return (
    layout.nodes.find(
      (node) =>
        node.id !== draggedNodeId &&
        node.treeNode.kind !== "draft" &&
        centerX >= node.x &&
        centerX <= node.x + node.width &&
        centerY >= node.y &&
        centerY <= node.y + node.height
    ) ?? null
  );
}

export type TMindMapEdgeMode = "sub_only" | "dep_only" | "both";

/** How two connected work items relate. Choosing the option of the same name changes nothing. */
export function getMindMapEdgeMode(isParentChild: boolean, isDependency: boolean): TMindMapEdgeMode {
  if (isParentChild && isDependency) return "both";
  return isDependency ? "dep_only" : "sub_only";
}

export type TMindMapStoreIssue = {
  id: string;
  project_id: string | null;
  module_ids: string[] | null;
  archived_at: string | null;
  is_draft?: boolean;
};

/**
 * Picks the work items to draw: the loaded ones, and those of the project that the store gained since the map was
 * opened, such as from the peek panel or the create dialog. What the store already held before (`knownIssueIds`) waits
 * for its page, as it may be outdated. Records without `module_ids` are incomplete and have no place on the map yet.
 */
export function selectMindMapIssues<T extends TMindMapStoreIssue>(params: {
  projectId: string;
  issuesMap: Record<string, T>;
  loadedIssueIds: string[];
  knownIssueIds: ReadonlySet<string>;
}): T[] {
  const { projectId, issuesMap, loadedIssueIds, knownIssueIds } = params;
  const loadedIds = new Set(loadedIssueIds);
  return Object.values(issuesMap).filter((issue) => {
    if (issue.archived_at) return false;
    if (loadedIds.has(issue.id)) return true;
    return (
      !knownIssueIds.has(issue.id) &&
      issue.project_id === projectId &&
      !issue.is_draft &&
      issue.module_ids !== undefined
    );
  });
}

/**
 * The page to continue loading from. Pages are counted by offset, so every removed work item moves the rows behind it
 * forward, into pages that are already loaded. Those pages have to be read again.
 */
export function getMindMapPageToLoad(loadedPageCount: number, removedIssueCount: number, perPage: number): number {
  return Math.max(0, loadedPageCount - Math.ceil(removedIssueCount / perPage));
}

export type TMindMapDirection = "up" | "down" | "left" | "right";

/**
 * Finds the next visible node ID when navigating with arrow keys.
 */
export function findNextMindMapNode(
  currentNodeId: string,
  direction: TMindMapDirection,
  layout: TMindMapLayoutResult
): string | null {
  const currentLayoutNode = layout.nodeMap.get(currentNodeId);
  if (!currentLayoutNode) return null;

  const { treeNode } = currentLayoutNode;

  if (direction === "left") {
    return treeNode.parentNodeId && layout.nodeMap.has(treeNode.parentNodeId) ? treeNode.parentNodeId : null;
  }

  if (direction === "right") {
    if (currentLayoutNode.isCollapsed) return null;
    const firstVisibleChild = treeNode.children.find((child) => layout.nodeMap.has(child.id));
    return firstVisibleChild?.id ?? null;
  }

  // Up / Down: move to adjacent visible node at the same depth (prefers siblings, seamlessly crosses branches)
  const sameDepthNodes = layout.nodes
    .filter((n) => n.treeNode.depth === treeNode.depth && n.treeNode.kind !== "draft")
    .toSorted((a, b) => a.y - b.y);

  const currentIndex = sameDepthNodes.findIndex((n) => n.id === currentNodeId);
  if (currentIndex === -1) return null;

  if (direction === "up") {
    return currentIndex > 0 ? sameDepthNodes[currentIndex - 1]!.id : null;
  }

  return currentIndex < sameDepthNodes.length - 1 ? sameDepthNodes[currentIndex + 1]!.id : null;
}
