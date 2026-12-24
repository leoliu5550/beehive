/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

const GITLAB_ACTOR = /^(.*\S \(GitLab\)) updated the state to$/s;

/**
 * Who changed a state in GitLab without having a Beehive account, as `<name> (GitLab)`, read from the comment of
 * the activity. `undefined` for every other comment: the activity's actor made the change then.
 */
export function getGitlabStateActor(comment: string | null | undefined): string | undefined {
  return GITLAB_ACTOR.exec(comment ?? "")?.[1];
}

/** The GitLab label that an error about the labels of states ends with, such as `GitLab has no label Doing`. */
export function getLabelOfGitlabError(message: string): string | undefined {
  return /^.*?\blabel (.+)$/s.exec(message)?.[1];
}

/**
 * Whether a token belongs to a group or a project of GitLab, which then answers with a made-up bot as its user, such as
 * `group_5_bot_8dccca`. `undefined` for the token of a person.
 */
export function getGitlabTokenOwner(username: string): "group" | "project" | undefined {
  return /^(group|project)_\d+_bot/.exec(username)?.[1] as "group" | "project" | undefined;
}
