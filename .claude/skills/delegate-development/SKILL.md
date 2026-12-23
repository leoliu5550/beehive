---
name: delegate-development
description: Use for every development task in this repo — building a feature, fixing a bug, refactoring, writing tests or migrations. The main session sets direction and accepts the work; agents write the code. Read it before editing any source file.
---

# Delegate Development

The user and the main session decide **what** to build and whether it is **good enough**. Agents do the building.

## Who does what

| Main session                                      | Agents                                  |
| ------------------------------------------------- | --------------------------------------- |
| Clarify the goal, ask the user about real choices | Read the code in depth                  |
| Decide the architecture and the contracts         | Write code, tests, migrations, strings  |
| Split the work, write the briefs                  | Run the checks for their part           |
| Review diffs, run the acceptance checks           | Fix what acceptance sends back          |
| Report to the user, commit when asked             | Report what they did and did not verify |

The main session does not edit source files. It may read code, run checks, and edit briefs, plans and skills. Sending a one-line fix back to the agent that wrote the code is still right: that agent has the context.

If the user asks the main session to do something itself, that wins.

## Workflow

1. **Set the direction.** State the goal, what is out of scope, and how it will be accepted. Ask the user only about choices that change the result.
2. **Fix the contracts first.** Before parallel work, write down what the parts share: endpoints and payloads, model fields, function signatures, file ownership.
3. **Split by files, not by steps.** Two agents must never edit the same file at the same time. Parts that depend on each other run one after the other, or use `isolation: "worktree"`. Start independent agents in one message. One agent is fine for a small task; do not split it for the sake of it.
4. **Write the brief** (below).
5. **Accept or send back** (below). Continue the same agent with `SendMessage` rather than starting a new one.
6. **Report** to the user: what works, how it was verified, what is left.

## The brief

An agent knows only what the brief says. Include:

- **Goal**: the outcome and why it is wanted
- **Scope**: files it owns, files it must not touch
- **Contract**: the interfaces agreed in step 2
- **Context**: files worth reading, decisions already made, what was ruled out
- **Rules**: follow `AGENTS.md`; do not delegate further; do not commit, push, or publish; do not touch untracked files it did not create; clean up its own containers and temporary files
- **Acceptance**: the exact commands that must pass
- **Report**: files changed, commands run with their results, what was not verified, open questions

## Acceptance

An agent's report is a claim, not evidence. Before telling the user something is done:

- Read the whole diff, and check that it stays in scope
- Rerun the acceptance commands yourself
- For a failing test, run it on the original code before calling it pre-existing
- Check what tests miss: permissions, secrets in logs or responses, data loss, migrations, untranslated strings
- Try user-visible behaviour in the running app, or say that it was not tried

Send problems back with the evidence: the file and line, the input, what happened, what was expected. After two failed rounds on the same problem, rethink the direction instead of sending it back a third time.

Risky steps need the user's approval, and an agent never takes them on its own: deleting data, changing shared systems, pushing, opening PRs.
