/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getGitlabStateActor, getGitlabTokenOwner, getLabelOfGitlabError } from "./gitlab-text";

describe("getGitlabStateActor", () => {
  it.each([
    ["Ming (GitLab) updated the state to", "Ming (GitLab)"],
    ["Ming van der Berg (GitLab) updated the state to", "Ming van der Berg (GitLab)"],
    ["Ming (Ops) (GitLab) updated the state to", "Ming (Ops) (GitLab)"],
    ["Ming (GitLab) (GitLab) updated the state to", "Ming (GitLab) (GitLab)"],
    ["A (GitLab) updated the state to (GitLab) updated the state to", "A (GitLab) updated the state to (GitLab)"],
    ["小明（維運） (GitLab) updated the state to", "小明（維運） (GitLab)"],
  ])("reads the name from %j", (comment, expected) => {
    expect(getGitlabStateActor(comment)).toBe(expected);
  });

  it.each([
    "updated the state to",
    "Beehive updated the state to ",
    "Plane updated the state to ",
    " (GitLab) updated the state to",
    "(GitLab) updated the state to",
    "Ming updated the state to",
    "Ming (GitLab) updated the state to Done",
    "Ming (GitLab) updated the name to",
    "",
    null,
    undefined,
  ])("finds no name in %j", (comment) => {
    expect(getGitlabStateActor(comment)).toBeUndefined();
  });
});

describe("getLabelOfGitlabError", () => {
  it.each([
    ["Two states cannot share the label Doing", "Doing"],
    ["GitLab has no label In review", "In review"],
    ["GitLab has no label my label x", "my label x"],
    ["Two states cannot share the label status::On hold", "status::On hold"],
  ])("reads the label from %j", (message, expected) => {
    expect(getLabelOfGitlabError(message)).toBe(expected);
  });

  it.each(["The project is not connected to GitLab", "The project has no such state", ""])(
    "finds no label in %j",
    (message) => {
      expect(getLabelOfGitlabError(message)).toBeUndefined();
    }
  );
});

describe("getGitlabTokenOwner", () => {
  it.each([
    ["group_5_bot_8dccca", "group"],
    ["project_12_bot", "project"],
    ["project_lead", undefined],
    ["my_group_5_bot", undefined],
  ])("reads the owner from %j", (username, expected) => {
    expect(getGitlabTokenOwner(username)).toBe(expected);
  });
});
