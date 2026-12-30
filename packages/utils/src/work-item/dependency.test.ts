/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { IState, TIssue, TIssueDependencySummary } from "@plane/types";
import {
  BLOCKED_BY_ERROR_CODE,
  formatDependencyItemLabel,
  getBlockedByErrorFromApi,
  getBlockedStateErrorToast,
  getIncompleteBlockers,
  isBlockedTargetStateGroup,
  isPrerequisiteCompleted,
} from "./dependency";

const makeBlocker = (overrides: Partial<TIssueDependencySummary> = {}): TIssueDependencySummary => ({
  id: "a-1",
  sequence_id: 1,
  name: "Prerequisite A",
  project_id: "proj-1",
  project_identifier: "PROJ",
  state_id: "state-started",
  state_name: "In Progress",
  state_group: "started",
  ...overrides,
});

describe("dependency status helpers", () => {
  it("treats only completed as satisfying a prerequisite (cancelled counts as incomplete)", () => {
    expect(isPrerequisiteCompleted("completed")).toBe(true);
    expect(isPrerequisiteCompleted("cancelled")).toBe(false);
    expect(isPrerequisiteCompleted("started")).toBe(false);
    expect(isPrerequisiteCompleted("unstarted")).toBe(false);
    expect(isPrerequisiteCompleted("backlog")).toBe(false);
    expect(isPrerequisiteCompleted("triage")).toBe(false);
    expect(isPrerequisiteCompleted(null)).toBe(false);
  });

  it("blocks started and completed target state groups only", () => {
    expect(isBlockedTargetStateGroup("started")).toBe(true);
    expect(isBlockedTargetStateGroup("completed")).toBe(true);
    expect(isBlockedTargetStateGroup("backlog")).toBe(false);
    expect(isBlockedTargetStateGroup("unstarted")).toBe(false);
    expect(isBlockedTargetStateGroup("cancelled")).toBe(false);
    expect(isBlockedTargetStateGroup("triage")).toBe(false);
  });

  it("formats dependency labels with project identifier when available", () => {
    expect(formatDependencyItemLabel(makeBlocker())).toBe("PROJ-1 Prerequisite A");
    expect(formatDependencyItemLabel(makeBlocker({ project_identifier: "" }))).toBe("Prerequisite A");
  });
});

describe("getIncompleteBlockers", () => {
  const states: Record<string, IState> = {
    "state-started": { id: "state-started", name: "In Progress", group: "started" } as IState,
    "state-done": { id: "state-done", name: "Done", group: "completed" } as IState,
    "state-cancelled": { id: "state-cancelled", name: "Cancelled", group: "cancelled" } as IState,
  };

  it("uses live issue state from store to immediately unblock when prerequisite is completed", () => {
    const blocker = makeBlocker({ id: "a-1", state_id: "state-started", state_group: "started" });
    const liveIssues: Record<string, TIssue> = {
      "a-1": {
        id: "a-1",
        sequence_id: 1,
        name: "Prerequisite A",
        project_id: "proj-1",
        state_id: "state-done",
      } as TIssue,
    };

    expect(
      getIncompleteBlockers(
        { blocked_by_issues: [blocker] },
        (id) => liveIssues[id],
        (id) => (id ? states[id] : undefined)
      )
    ).toEqual([]);
  });

  it("keeps cancelled prerequisites as incomplete blockers", () => {
    const blocker = makeBlocker({ id: "a-1", state_id: "state-done", state_group: "completed" });
    const liveIssues: Record<string, TIssue> = {
      "a-1": {
        id: "a-1",
        sequence_id: 1,
        name: "Prerequisite A",
        project_id: "proj-1",
        state_id: "state-cancelled",
      } as TIssue,
    };

    const result = getIncompleteBlockers(
      { blocked_by_issues: [blocker] },
      (id) => liveIssues[id],
      (id) => (id ? states[id] : undefined)
    );
    expect(result).toHaveLength(1);
    expect(result[0].state_group).toBe("cancelled");
    expect(result[0].state_name).toBe("Cancelled");
  });
});

const mockTranslate = (key: string, params?: Record<string, unknown>) =>
  params ? `${key}:${JSON.stringify(params)}` : key;

describe("getBlockedByErrorFromApi & getBlockedStateErrorToast", () => {
  it("parses direct API error payloads and axios-shaped responses", () => {
    const payload = {
      code: BLOCKED_BY_ERROR_CODE,
      blocking_count: 1,
      blocking_issues: [makeBlocker()],
    };
    expect(getBlockedByErrorFromApi(payload)?.blocking_count).toBe(1);
    expect(getBlockedByErrorFromApi({ response: { data: payload } })?.blocking_issues).toHaveLength(1);
    expect(getBlockedByErrorFromApi({ code: "other" })).toBeNull();
  });

  it("formats toast with up to 3 item names plus overflow count", () => {
    const blockers = [1, 2, 3, 4].map((seq) => makeBlocker({ id: `a-${seq}`, sequence_id: seq, name: `Item ${seq}` }));
    const toast = getBlockedStateErrorToast(
      { code: BLOCKED_BY_ERROR_CODE, blocking_count: 4, blocking_issues: blockers },
      mockTranslate
    );
    expect(toast).toEqual({
      title: "issue.dependency.state_blocked_title",
      message: 'issue.dependency.state_blocked_message:{"items":"PROJ-1 Item 1, PROJ-2 Item 2, PROJ-3 Item 3 (+1)"}',
    });
  });

  it("falls back to count-only toast when prerequisites are hidden across projects", () => {
    const toast = getBlockedStateErrorToast(
      { code: BLOCKED_BY_ERROR_CODE, blocking_count: 2, blocking_issues: [] },
      mockTranslate
    );
    expect(toast).toEqual({
      title: "issue.dependency.state_blocked_title",
      message: 'issue.dependency.state_blocked_count_message:{"count":2}',
    });
  });
});
