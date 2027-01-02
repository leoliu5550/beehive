/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import {
  buildMindMapTree,
  canDropMindMapNode,
  canReparentWorkItemNode,
  canSetWorkItemDependency,
  findMindMapDropTarget,
  findNextMindMapNode,
  getMindMapEdgeMode,
  getMindMapIssueNodeId,
  getMindMapModuleNodeId,
  getMindMapPageToLoad,
  getMindMapProjectNodeId,
  getMindMapSiblingParentIssueId,
  getVisibleMindMapNode,
  isDescendantWorkItem,
  layoutMindMapTree,
  selectMindMapIssues,
  wouldCreateDependencyCycle,
  type TMindMapIssueInput,
  type TMindMapModuleInput,
} from "./mind-map";

const PROJECT = { id: "proj-1", name: "Beehive", identifier: "BHV" };

describe("mind-map tree builder and layout", () => {
  it("always creates a Project root node even when there are no modules or work items", () => {
    const root = buildMindMapTree({
      project: PROJECT,
      modules: [],
      issues: [],
    });

    expect(root.id).toBe(getMindMapProjectNodeId("proj-1"));
    expect(root.kind).toBe("project");
    expect(root.label).toBe("Beehive");
    expect(root.children).toEqual([]);
    expect(root.totalDescendantCount).toBe(0);

    const layout = layoutMindMapTree(root, new Set());
    expect(layout.nodes).toHaveLength(1);
    expect(layout.edges).toHaveLength(0);
    expect(layout.nodes[0]?.x).toBe(0);
  });

  it("places modules and unassigned top-level work items directly under Project, with sub-work items nested under parents", () => {
    const modules: TMindMapModuleInput[] = [
      { id: "mod-2", name: "Checkout", sort_order: 200 },
      { id: "mod-1", name: "Auth", sort_order: 100 },
    ];
    const issues: TMindMapIssueInput[] = [
      { id: "i-1", name: "Login", parent_id: null, module_ids: ["mod-1"], sort_order: 100 },
      { id: "i-2", name: "OAuth", parent_id: "i-1", module_ids: ["mod-1"], sort_order: 100 },
      { id: "i-3", name: "CI Setup", parent_id: null, module_ids: [], sort_order: 50 },
      { id: "i-4", name: "Docker build", parent_id: "i-3", module_ids: [], sort_order: 100 },
    ];

    const root = buildMindMapTree({ project: PROJECT, modules, issues });

    expect(root.children.map((c) => `${c.kind}:${c.label}`)).toEqual([
      "module:Auth",
      "module:Checkout",
      "work_item:CI Setup",
    ]);

    const authNode = root.children[0]!;
    expect(authNode.children).toHaveLength(1);
    expect(authNode.children[0]?.label).toBe("Login");
    expect(authNode.children[0]?.children.map((c) => c.label)).toEqual(["OAuth"]);
    expect(authNode.totalDescendantCount).toBe(2);

    const ciNode = root.children[2]!;
    expect(ciNode.children.map((c) => c.label)).toEqual(["Docker build"]);
    expect(ciNode.moduleId).toBeNull();
  });

  it("shows top-level work items assigned to multiple modules under each module with multiModuleCount", () => {
    const modules: TMindMapModuleInput[] = [
      { id: "mod-1", name: "Auth", sort_order: 100 },
      { id: "mod-2", name: "Billing", sort_order: 200 },
    ];
    const issues: TMindMapIssueInput[] = [
      { id: "i-shared", name: "Shared SDK", parent_id: null, module_ids: ["mod-1", "mod-2"], sort_order: 100 },
    ];

    const root = buildMindMapTree({ project: PROJECT, modules, issues });
    const mod1Child = root.children[0]?.children[0];
    const mod2Child = root.children[1]?.children[0];

    expect(mod1Child?.id).toBe(getMindMapIssueNodeId("mod-1", "i-shared"));
    expect(mod2Child?.id).toBe(getMindMapIssueNodeId("mod-2", "i-shared"));
    expect(mod1Child?.multiModuleCount).toBe(2);
    expect(mod2Child?.multiModuleCount).toBe(2);
  });

  it("attaches orphan sub-work items (whose parent is filtered out) to top level safely and survives cycles", () => {
    const issues: TMindMapIssueInput[] = [
      { id: "orphan", name: "Orphan child", parent_id: "missing-parent", module_ids: [], sort_order: 10 },
      { id: "cyc-a", name: "Cycle A", parent_id: "cyc-b", module_ids: [], sort_order: 20 },
      { id: "cyc-b", name: "Cycle B", parent_id: "cyc-a", module_ids: [], sort_order: 30 },
    ];

    const root = buildMindMapTree({ project: PROJECT, modules: [], issues });
    expect(root.children.map((c) => c.entityId)).toEqual(["orphan", "cyc-a", "cyc-b"]);
  });

  it("inserts draft nodes at the requested sibling or module group position", () => {
    const modules: TMindMapModuleInput[] = [{ id: "mod-1", name: "Auth", sort_order: 100 }];
    const issues: TMindMapIssueInput[] = [
      { id: "i-1", name: "Task 1", parent_id: null, module_ids: ["mod-1"], sort_order: 100 },
      { id: "i-2", name: "Task 2", parent_id: null, module_ids: ["mod-1"], sort_order: 200 },
      { id: "i-3", name: "Direct Task", parent_id: null, module_ids: [], sort_order: 100 },
    ];

    // Insert new module draft under project -> right after existing modules, before direct work items
    const rootWithModuleDraft = buildMindMapTree({
      project: PROJECT,
      modules,
      issues,
      draft: {
        id: "draft-mod",
        kind: "module",
        parentNodeId: getMindMapProjectNodeId("proj-1"),
        moduleId: null,
        parentIssueId: null,
      },
    });
    expect(rootWithModuleDraft.children.map((c) => c.kind)).toEqual(["module", "draft", "work_item"]);

    // Insert sibling work item draft right after Task 1
    const rootWithSiblingDraft = buildMindMapTree({
      project: PROJECT,
      modules,
      issues,
      draft: {
        id: "draft-issue",
        kind: "work_item",
        parentNodeId: getMindMapModuleNodeId("mod-1"),
        moduleId: "mod-1",
        parentIssueId: null,
        insertAfterNodeId: getMindMapIssueNodeId("mod-1", "i-1"),
      },
    });
    expect(rootWithSiblingDraft.children[0]?.children.map((c) => c.id)).toEqual([
      getMindMapIssueNodeId("mod-1", "i-1"),
      "draft-issue",
      getMindMapIssueNodeId("mod-1", "i-2"),
    ]);
  });

  it("lays out nodes strictly left-to-right and respects collapsed branches unless a draft is inside", () => {
    const modules: TMindMapModuleInput[] = [{ id: "mod-1", name: "Auth", sort_order: 100 }];
    const issues: TMindMapIssueInput[] = [
      { id: "i-1", name: "Login", parent_id: null, module_ids: ["mod-1"], sort_order: 100 },
      { id: "i-2", name: "OAuth", parent_id: "i-1", module_ids: ["mod-1"], sort_order: 100 },
    ];

    const root = buildMindMapTree({ project: PROJECT, modules, issues });
    const fullLayout = layoutMindMapTree(root, new Set());
    expect(fullLayout.nodes).toHaveLength(4);
    expect(fullLayout.edges).toHaveLength(3);

    const projectPos = fullLayout.nodeMap.get(getMindMapProjectNodeId("proj-1"))!;
    const modPos = fullLayout.nodeMap.get(getMindMapModuleNodeId("mod-1"))!;
    const issue1Pos = fullLayout.nodeMap.get(getMindMapIssueNodeId("mod-1", "i-1"))!;
    const issue2Pos = fullLayout.nodeMap.get(getMindMapIssueNodeId("mod-1", "i-2"))!;

    expect(projectPos.x).toBeLessThan(modPos.x);
    expect(modPos.x).toBeLessThan(issue1Pos.x);
    expect(issue1Pos.x).toBeLessThan(issue2Pos.x);

    // Collapsing mod-1 hides its children
    const collapsedLayout = layoutMindMapTree(root, new Set([getMindMapModuleNodeId("mod-1")]));
    expect(collapsedLayout.nodes).toHaveLength(2);
    expect(collapsedLayout.nodeMap.get(getMindMapModuleNodeId("mod-1"))?.isCollapsed).toBe(true);

    // If a draft is created inside a collapsed module, it auto-expands so the draft is visible
    const rootWithDraft = buildMindMapTree({
      project: PROJECT,
      modules,
      issues,
      draft: {
        id: "draft-1",
        kind: "work_item",
        parentNodeId: getMindMapModuleNodeId("mod-1"),
        moduleId: "mod-1",
        parentIssueId: null,
      },
    });
    const draftLayout = layoutMindMapTree(rootWithDraft, new Set([getMindMapModuleNodeId("mod-1")]));
    expect(draftLayout.nodeMap.has("draft-1")).toBe(true);
  });

  it("validates module/project moves and work item prerequisite dependencies without cycles", () => {
    const modules: TMindMapModuleInput[] = [{ id: "mod-1", name: "Auth", sort_order: 100 }];
    const issues: TMindMapIssueInput[] = [
      { id: "i-1", name: "Design", parent_id: null, module_ids: ["mod-1"], blocked_by_ids: [] },
      { id: "i-2", name: "Build", parent_id: "i-1", module_ids: ["mod-1"], blocked_by_ids: ["i-1"] },
      { id: "i-3", name: "Test", parent_id: "i-2", module_ids: ["mod-1"], blocked_by_ids: ["i-2"] },
      { id: "i-4", name: "Other", parent_id: null, module_ids: [], blocked_by_ids: [] },
    ];
    const issueById = new Map(issues.map((i) => [i.id, i]));
    const root = buildMindMapTree({ project: PROJECT, modules, issues });
    const layout = layoutMindMapTree(root, new Set());

    const modNode = layout.treeNodeMap.get(getMindMapModuleNodeId("mod-1"))!;
    const designNode = layout.treeNodeMap.get(getMindMapIssueNodeId("mod-1", "i-1"))!;
    const buildNode = layout.treeNodeMap.get(getMindMapIssueNodeId("mod-1", "i-2"))!;
    const testNode = layout.treeNodeMap.get(getMindMapIssueNodeId("mod-1", "i-3"))!;
    const otherNode = layout.treeNodeMap.get(getMindMapIssueNodeId("root", "i-4"))!;

    expect(isDescendantWorkItem("i-1", "i-3", issueById)).toBe(true);
    expect(isDescendantWorkItem("i-3", "i-1", issueById)).toBe(false);
    expect(wouldCreateDependencyCycle("i-1", "i-3", issueById)).toBe(true);
    expect(wouldCreateDependencyCycle("i-4", "i-3", issueById)).toBe(false);

    // Module cannot be dragged
    expect(canDropMindMapNode(modNode, otherNode, issueById)).toBe(false);
    // Duplicate dependency (i-2 already blocked_by i-1) is disallowed,
    // and i-2 is already a child of i-1 so reparenting is also disallowed
    expect(canSetWorkItemDependency(buildNode, designNode, issueById)).toBe(false);
    expect(canReparentWorkItemNode(buildNode, designNode, issueById)).toBe(false);
    expect(canDropMindMapNode(buildNode, designNode, issueById)).toBe(false);
    // Transitive dependency cycle AND parent-child cycle (i-1 -> i-3) both disallowed
    expect(canSetWorkItemDependency(designNode, testNode, issueById)).toBe(false);
    expect(canReparentWorkItemNode(designNode, testNode, issueById)).toBe(false);
    expect(canDropMindMapNode(designNode, testNode, issueById)).toBe(false);
    // No-op drop onto current module parent is disallowed
    expect(canDropMindMapNode(designNode, modNode, issueById)).toBe(false);
    // Valid drops: move sub-item to module/root, move other to module, create dependency or reparent other -> build
    expect(canDropMindMapNode(buildNode, modNode, issueById)).toBe(true);
    expect(canDropMindMapNode(buildNode, root, issueById)).toBe(true);
    expect(canDropMindMapNode(otherNode, modNode, issueById)).toBe(true);
    expect(canSetWorkItemDependency(otherNode, buildNode, issueById)).toBe(true);
    expect(canReparentWorkItemNode(otherNode, buildNode, issueById)).toBe(true);
    expect(canDropMindMapNode(otherNode, buildNode, issueById)).toBe(true);
  });

  it("navigates cleanly with arrow keys across depth and siblings", () => {
    const modules: TMindMapModuleInput[] = [
      { id: "mod-1", name: "Auth", sort_order: 100 },
      { id: "mod-2", name: "Billing", sort_order: 200 },
    ];
    const issues: TMindMapIssueInput[] = [
      { id: "i-1", name: "Login", parent_id: null, module_ids: ["mod-1"], sort_order: 100 },
      { id: "i-2", name: "Pay", parent_id: null, module_ids: ["mod-2"], sort_order: 100 },
    ];
    const root = buildMindMapTree({ project: PROJECT, modules, issues });
    const layout = layoutMindMapTree(root, new Set());

    const rootId = getMindMapProjectNodeId("proj-1");
    const mod1Id = getMindMapModuleNodeId("mod-1");
    const mod2Id = getMindMapModuleNodeId("mod-2");
    const issue1Id = getMindMapIssueNodeId("mod-1", "i-1");
    const issue2Id = getMindMapIssueNodeId("mod-2", "i-2");

    expect(findNextMindMapNode(rootId, "right", layout)).toBe(mod1Id);
    expect(findNextMindMapNode(mod1Id, "down", layout)).toBe(mod2Id);
    expect(findNextMindMapNode(mod2Id, "up", layout)).toBe(mod1Id);
    expect(findNextMindMapNode(mod1Id, "left", layout)).toBe(rootId);
    expect(findNextMindMapNode(mod1Id, "right", layout)).toBe(issue1Id);
    // Down from issue1 seamlessly jumps to issue2 at same depth in next module
    expect(findNextMindMapNode(issue1Id, "down", layout)).toBe(issue2Id);
  });

  it("chains same-scope prerequisite dependencies horizontally while preserving sub-items and cross-module ownership", () => {
    const modules: TMindMapModuleInput[] = [
      { id: "mod-1", name: "Backend", sort_order: 100 },
      { id: "mod-2", name: "Frontend", sort_order: 200 },
    ];
    const issues: TMindMapIssueInput[] = [
      // Unassigned chain: A -> B -> C (with redundant A -> C, plus sub-item A-1 under A)
      { id: "a", name: "Step A", parent_id: null, module_ids: [], blocked_by_ids: [], sort_order: 10 },
      { id: "a-sub", name: "Sub A1", parent_id: "a", module_ids: [], blocked_by_ids: [], sort_order: 20 },
      { id: "b", name: "Step B", parent_id: null, module_ids: [], blocked_by_ids: ["a"], sort_order: 30 },
      { id: "c", name: "Step C", parent_id: null, module_ids: [], blocked_by_ids: ["a", "b"], sort_order: 40 },
      // Cross-module dependency: Frontend UI depends on Backend API -> stays inside Frontend module
      { id: "m1-api", name: "API", parent_id: null, module_ids: ["mod-1"], blocked_by_ids: [], sort_order: 10 },
      { id: "m2-ui", name: "UI", parent_id: null, module_ids: ["mod-2"], blocked_by_ids: ["m1-api"], sort_order: 10 },
      // Mutual dependency cycle in same scope -> survives safely without losing either node
      { id: "cyc-1", name: "Loop 1", parent_id: null, module_ids: [], blocked_by_ids: ["cyc-2"], sort_order: 50 },
      { id: "cyc-2", name: "Loop 2", parent_id: null, module_ids: [], blocked_by_ids: ["cyc-1"], sort_order: 60 },
    ];

    const issueById = new Map(issues.map((i) => [i.id, i]));
    const root = buildMindMapTree({ project: PROJECT, modules, issues });
    const layout = layoutMindMapTree(root, new Set());

    const nodeA = layout.treeNodeMap.get(getMindMapIssueNodeId("root", "a"))!;
    const nodeASub = layout.treeNodeMap.get(getMindMapIssueNodeId("root", "a-sub"))!;
    const nodeB = layout.treeNodeMap.get(getMindMapIssueNodeId("root", "b"))!;
    const nodeC = layout.treeNodeMap.get(getMindMapIssueNodeId("root", "c"))!;

    // Under A: real sub-item comes first ("hierarchy"), then chained dependent B ("dependency")
    expect(nodeA.children.map((child) => `${child.entityId}:${child.parentRelation}`)).toEqual([
      "a-sub:hierarchy",
      "b:dependency",
    ]);
    // C prefers B (immediate predecessor) over A
    expect(nodeB.children.map((child) => `${child.entityId}:${child.parentRelation}`)).toEqual(["c:dependency"]);
    expect(nodeASub.structuralParentNodeId).toBe(nodeA.id);
    expect(nodeB.structuralParentNodeId).toBe(root.id);
    expect(nodeC.structuralParentNodeId).toBe(root.id);

    // Chained B is horizontally to the right of A, and C to the right of B
    expect(layout.nodeMap.get(nodeA.id)!.x).toBeLessThan(layout.nodeMap.get(nodeB.id)!.x);
    expect(layout.nodeMap.get(nodeB.id)!.x).toBeLessThan(layout.nodeMap.get(nodeC.id)!.x);

    // Edge metadata distinguishes hierarchy vs dependency
    const edgeAB = layout.edges.find((e) => e.source === nodeA.id && e.target === nodeB.id);
    const edgeASub = layout.edges.find((e) => e.source === nodeA.id && e.target === nodeASub.id);
    expect(edgeAB?.relation).toBe("dependency");
    expect(edgeASub?.relation).toBe("hierarchy");

    // Chained B can still be converted back to a sub-item of A
    expect(canReparentWorkItemNode(nodeB, nodeA, issueById)).toBe(true);

    // Cross-module UI remains under Frontend module
    const mod2Node = layout.treeNodeMap.get(getMindMapModuleNodeId("mod-2"))!;
    expect(mod2Node.children.map((child) => child.entityId)).toEqual(["m2-ui"]);

    // Mutual dependency cycle renders both nodes cleanly
    expect(layout.nodeMap.has(getMindMapIssueNodeId("root", "cyc-1"))).toBe(true);
    expect(layout.nodeMap.has(getMindMapIssueNodeId("root", "cyc-2"))).toBe(true);
  });

  it("handles showModules: false, sub-item dependency chains, and deep trees safely within depth guard", () => {
    const modules: TMindMapModuleInput[] = [{ id: "mod-1", name: "Core", sort_order: 100 }];
    const issues: TMindMapIssueInput[] = [
      { id: "p1", name: "Parent", parent_id: null, module_ids: ["mod-1"], sort_order: 10 },
      { id: "s1", name: "Sub 1", parent_id: "p1", module_ids: ["mod-1"], sort_order: 20 },
      { id: "s2", name: "Sub 2", parent_id: "p1", module_ids: ["mod-1"], blocked_by_ids: ["s1"], sort_order: 30 },
    ];

    const rootNoModules = buildMindMapTree({ project: PROJECT, modules, issues, showModules: false });
    expect(rootNoModules.children.map((c) => `${c.kind}:${c.entityId}`)).toEqual(["work_item:p1"]);
    const p1Node = rootNoModules.children[0]!;
    expect(p1Node.children.map((c) => c.entityId)).toEqual(["s1"]);
    expect(p1Node.children[0]?.children.map((c) => `${c.entityId}:${c.parentRelation}`)).toEqual(["s2:dependency"]);

    // Stress test: 120-node deep parent chain does not stack overflow and stops at MAX_MIND_MAP_DEPTH
    const deepIssues: TMindMapIssueInput[] = Array.from({ length: 120 }, (_, i) => ({
      id: `d-${i}`,
      name: `Deep ${i}`,
      parent_id: i === 0 ? null : `d-${i - 1}`,
      module_ids: [],
      sort_order: i,
    }));
    const deepRoot = buildMindMapTree({ project: PROJECT, modules: [], issues: deepIssues });
    const deepLayout = layoutMindMapTree(deepRoot, new Set());
    expect(deepLayout.nodes.length).toBeGreaterThan(50);
    expect(deepLayout.nodes.length).toBeLessThanOrEqual(66);
  });
});

describe("getVisibleMindMapNode", () => {
  const root = buildMindMapTree({
    project: PROJECT,
    modules: [],
    issues: [
      { id: "a", name: "A", parent_id: null },
      { id: "b", name: "B", parent_id: "a" },
      { id: "c", name: "C", parent_id: "b" },
    ],
  });
  const nodeId = (issueId: string) => getMindMapIssueNodeId("root", issueId);

  it("keeps a visible node", () => {
    const layout = layoutMindMapTree(root, new Set());
    expect(getVisibleMindMapNode(nodeId("c"), layout).id).toBe(nodeId("c"));
  });

  it("goes up to the nearest visible ancestor of a node in a collapsed branch", () => {
    expect(getVisibleMindMapNode(nodeId("c"), layoutMindMapTree(root, new Set([nodeId("b")]))).id).toBe(nodeId("b"));
    const bothCollapsed = layoutMindMapTree(root, new Set([nodeId("a"), nodeId("b")]));
    expect(getVisibleMindMapNode(nodeId("c"), bothCollapsed).id).toBe(nodeId("a"));
  });

  it("falls back to the project root without a selection or for a removed node", () => {
    const layout = layoutMindMapTree(root, new Set());
    expect(getVisibleMindMapNode(null, layout).id).toBe(layout.root.id);
    expect(getVisibleMindMapNode(nodeId("gone"), layout).id).toBe(layout.root.id);
  });
});

describe("getMindMapSiblingParentIssueId", () => {
  const layout = layoutMindMapTree(
    buildMindMapTree({
      project: PROJECT,
      modules: [{ id: "mod-1", name: "Auth" }],
      issues: [
        { id: "parent", name: "Parent", parent_id: null },
        { id: "child", name: "Child", parent_id: "parent" },
        { id: "dependent", name: "Dependent", parent_id: "parent", blocked_by_ids: ["child"] },
        { id: "orphan", name: "Orphan", parent_id: "archived" },
        { id: "module-orphan", name: "Module orphan", parent_id: "archived", module_ids: ["mod-1"] },
      ],
    }),
    new Set()
  );
  const siblingParent = (scope: string, issueId: string) =>
    getMindMapSiblingParentIssueId(layout.treeNodeMap.get(getMindMapIssueNodeId(scope, issueId))!, layout);

  it("returns the work item the node hangs under, also through a dependency chain", () => {
    expect(siblingParent("root", "child")).toBe("parent");
    expect(siblingParent("root", "dependent")).toBe("parent");
  });

  it("returns null at top level, also when the parent of the work item is not on the map", () => {
    expect(siblingParent("root", "parent")).toBeNull();
    expect(siblingParent("root", "orphan")).toBeNull();
    expect(siblingParent("mod-1", "module-orphan")).toBeNull();
  });
});

describe("findMindMapDropTarget", () => {
  const layout = layoutMindMapTree(
    buildMindMapTree({
      project: PROJECT,
      modules: [],
      issues: [
        { id: "a", name: "A", parent_id: null, sort_order: 1 },
        { id: "b", name: "B", parent_id: null, sort_order: 2 },
      ],
      draft: {
        id: "draft",
        kind: "work_item",
        parentNodeId: getMindMapProjectNodeId(PROJECT.id),
        moduleId: null,
        parentIssueId: null,
      },
    }),
    new Set()
  );
  const a = layout.nodeMap.get(getMindMapIssueNodeId("root", "a"))!;
  const b = layout.nodeMap.get(getMindMapIssueNodeId("root", "b"))!;
  const draft = layout.nodeMap.get("draft")!;

  it("ignores a small nudge towards a sibling, even when the cards overlap", () => {
    expect(findMindMapDropTarget(a.id, { x: a.x, y: a.y + 20 }, layout)).toBeNull();
    expect(findMindMapDropTarget(a.id, { x: a.x, y: b.y - a.height + 10 }, layout)).toBeNull();
  });

  it("finds the card under the centre of the dragged card, up to its edge", () => {
    expect(findMindMapDropTarget(a.id, { x: b.x + 30, y: b.y - 10 }, layout)?.id).toBe(b.id);
    expect(findMindMapDropTarget(a.id, { x: b.x, y: b.y - a.height / 2 }, layout)?.id).toBe(b.id);
    expect(findMindMapDropTarget(a.id, { x: b.x, y: b.y - a.height / 2 - 1 }, layout)).toBeNull();
  });

  it("never returns the dragged card, a draft, or anything for an unknown card", () => {
    expect(findMindMapDropTarget(a.id, { x: a.x, y: a.y }, layout)).toBeNull();
    expect(findMindMapDropTarget(a.id, { x: draft.x, y: draft.y }, layout)).toBeNull();
    expect(findMindMapDropTarget("gone", { x: b.x, y: b.y }, layout)).toBeNull();
  });
});

describe("getMindMapEdgeMode", () => {
  it("tells a sub-work item that is also a dependency from either alone", () => {
    expect(getMindMapEdgeMode(true, false)).toBe("sub_only");
    expect(getMindMapEdgeMode(false, true)).toBe("dep_only");
    expect(getMindMapEdgeMode(true, true)).toBe("both");
  });
});

describe("selectMindMapIssues", () => {
  const issue = (id: string, fields: object = {}) => ({
    id,
    project_id: PROJECT.id as string | null,
    module_ids: [] as string[] | null,
    archived_at: null as string | null,
    is_draft: false,
    ...fields,
  });
  const select = (issues: ReturnType<typeof issue>[], loadedIssueIds: string[] = [], known: string[] = []) =>
    selectMindMapIssues({
      projectId: PROJECT.id,
      issuesMap: Object.fromEntries(issues.map((item) => [item.id, item])),
      loadedIssueIds,
      knownIssueIds: new Set(known),
    }).map((item) => item.id);

  it("draws loaded work items and those the store gained, and drops what left the store", () => {
    expect(select([issue("loaded"), issue("gained")], ["loaded", "deleted"])).toEqual(["loaded", "gained"]);
  });

  it("leaves out archived work items, drafts, other projects and incomplete records", () => {
    const issues = [
      issue("archived", { archived_at: "2027-01-02" }),
      issue("gained-archived", { archived_at: "2027-01-02" }),
      issue("draft", { is_draft: true }),
      issue("foreign", { project_id: "proj-2" }),
      issue("incomplete", { module_ids: undefined }),
    ];
    expect(select(issues, ["archived"])).toEqual([]);
  });

  it("waits for the page of a work item that the store held before", () => {
    expect(select([issue("old")], [], ["old"])).toEqual([]);
    expect(select([issue("old")], ["old"], ["old"])).toEqual(["old"]);
  });
});

describe("getMindMapPageToLoad", () => {
  it("continues with the next page when nothing was removed", () => {
    expect(getMindMapPageToLoad(2, 0, 200)).toBe(2);
  });

  it("goes back as many pages as the removed rows can span, but not before the first", () => {
    expect(getMindMapPageToLoad(2, 1, 200)).toBe(1);
    expect(getMindMapPageToLoad(3, 200, 200)).toBe(2);
    expect(getMindMapPageToLoad(3, 201, 200)).toBe(1);
    expect(getMindMapPageToLoad(1, 900, 200)).toBe(0);
  });
});
