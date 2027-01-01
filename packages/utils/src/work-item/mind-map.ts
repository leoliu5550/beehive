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

export type TMindMapTreeNode = {
  id: string;
  kind: TMindMapNodeKind;
  entityId: string;
  label: string;
  parentNodeId: string | null;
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

  while (queue.length > 0) {
    const currentId = queue.shift()!;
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

export type TMindMapWorkItemDropMode = "ask" | "dependency" | "sub_item";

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
  if (draggedNode.parentNodeId === targetNode.id) return false;
  if (isDescendantWorkItem(draggedNode.entityId, targetNode.entityId, issueById)) return false;
  return true;
}

/**
 * Determines whether `draggedNode` can be dropped onto `targetNode`:
 * - onto Project / Module: moves work item to top-level / target module
 * - onto another Work Item: depends on `dropMode` ("ask", "dependency", or "sub_item")
 */
export function canDropMindMapNode(
  draggedNode: TMindMapTreeNode,
  targetNode: TMindMapTreeNode,
  issueById: Map<string, TMindMapIssueInput>,
  dropMode: TMindMapWorkItemDropMode = "ask"
): boolean {
  if (draggedNode.kind !== "work_item") return false;
  if (targetNode.kind === "draft") return false;
  if (draggedNode.id === targetNode.id) return false;

  if (targetNode.kind === "work_item") {
    if (dropMode === "dependency") return canSetWorkItemDependency(draggedNode, targetNode, issueById);
    if (dropMode === "sub_item") return canReparentWorkItemNode(draggedNode, targetNode, issueById);
    return (
      canSetWorkItemDependency(draggedNode, targetNode, issueById) ||
      canReparentWorkItemNode(draggedNode, targetNode, issueById)
    );
  }

  if (draggedNode.parentNodeId === targetNode.id) return false;

  return true;
}

function hasParentCycle(issueId: string, issueById: Map<string, TMindMapIssueInput>): boolean {
  const visited = new Set<string>([issueId]);
  let current = issueById.get(issueId);
  while (current?.parent_id && issueById.has(current.parent_id)) {
    if (visited.has(current.parent_id)) return true;
    visited.add(current.parent_id);
    current = issueById.get(current.parent_id);
  }
  return false;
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
 * Builds the hierarchical Project -> Module / Work Item -> Sub-work item tree.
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

  const childrenByParentId = new Map<string, TMindMapIssueInput[]>();
  const topLevelIssues: TMindMapIssueInput[] = [];

  for (const issue of issues) {
    const hasValidParent =
      Boolean(issue.parent_id) &&
      issue.parent_id !== issue.id &&
      issueById.has(issue.parent_id!) &&
      !hasParentCycle(issue.id, issueById);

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
    moduleId: string | null,
    depth: number,
    multiModuleCount: number,
    ancestors: Set<string>
  ): TMindMapTreeNode => {
    const nodeId = getMindMapIssueNodeId(scope, issue.id);
    const nextAncestors = new Set(ancestors);
    nextAncestors.add(issue.id);

    const childIssues = childrenByParentId.get(issue.id) ?? [];
    const childNodes: TMindMapTreeNode[] = [];

    for (const childIssue of childIssues) {
      if (nextAncestors.has(childIssue.id)) continue;
      childNodes.push(buildIssueSubtree(childIssue, scope, nodeId, moduleId, depth + 1, 0, nextAncestors));
    }

    return {
      id: nodeId,
      kind: "work_item",
      entityId: issue.id,
      label: issue.name,
      parentNodeId,
      moduleId,
      parentIssueId: issue.parent_id,
      multiModuleCount,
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

    const moduleChildren = moduleIssues.map((issue) => {
      const visibleCount = (issue.module_ids ?? []).filter((mid) => visibleModuleIds.has(mid)).length;
      return buildIssueSubtree(
        issue,
        mod.id,
        moduleNodeId,
        mod.id,
        2,
        visibleCount > 1 ? visibleCount : 0,
        new Set<string>()
      );
    });

    rootNode.children.push({
      id: moduleNodeId,
      kind: "module",
      entityId: mod.id,
      label: mod.name,
      parentNodeId: rootId,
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
  for (const issue of topLevelIssues) {
    const belongsToVisibleModule = showModules && (issue.module_ids ?? []).some((mid) => visibleModuleIds.has(mid));
    if (belongsToVisibleModule) continue;

    rootNode.children.push(buildIssueSubtree(issue, "root", rootId, null, 1, 0, new Set<string>()));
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
