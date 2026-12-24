/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getGitlabSyncOfNewWorkItem, isGitlabSyncChosenInDialog } from "./gitlab-sync";

const projectSync = { is_active: true, sync_new_items_by_default: true };

describe("isGitlabSyncChosenInDialog", () => {
  it.each([
    ["a new work item", { issueId: undefined, isDraft: false, moveToIssue: false }, true],
    ["a work item that is edited", { issueId: "item", isDraft: false, moveToIssue: false }, false],
    ["a new draft", { issueId: undefined, isDraft: true, moveToIssue: false }, false],
    ["a draft that is edited", { issueId: "draft", isDraft: true, moveToIssue: false }, false],
    ["a draft that becomes a work item", { issueId: "draft", isDraft: true, moveToIssue: true }, true],
  ])("answers for %s", (_name, dialog, expected) => {
    expect(isGitlabSyncChosenInDialog(dialog)).toBe(expected);
  });
});

describe("getGitlabSyncOfNewWorkItem", () => {
  it.each([true, false])("starts with the default of the project: %s", (byDefault) => {
    const sync = { ...projectSync, sync_new_items_by_default: byDefault };
    expect(getGitlabSyncOfNewWorkItem("a", sync, null)).toBe(byDefault);
  });

  it("prefers what was chosen for the project", () => {
    expect(getGitlabSyncOfNewWorkItem("a", projectSync, { projectId: "a", enabled: false })).toBe(false);
  });

  it("follows the default of another project, and remembers the choice for the first one", () => {
    const choice = { projectId: "a", enabled: false };
    expect(getGitlabSyncOfNewWorkItem("b", projectSync, choice)).toBe(true);
    expect(getGitlabSyncOfNewWorkItem("a", projectSync, choice)).toBe(false);
  });

  it.each([
    ["is not known", undefined],
    ["was never linked", null],
    ["has stopped", { ...projectSync, is_active: false }],
  ])("leaves it to the server when the sync %s, whatever was chosen", (_name, sync) => {
    expect(getGitlabSyncOfNewWorkItem("a", sync, null)).toBeUndefined();
    expect(getGitlabSyncOfNewWorkItem("a", sync, { projectId: "a", enabled: true })).toBeUndefined();
  });

  it("leaves it to the server without a project", () => {
    expect(getGitlabSyncOfNewWorkItem(null, projectSync, null)).toBeUndefined();
  });
});
