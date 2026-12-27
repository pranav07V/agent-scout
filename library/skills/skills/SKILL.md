---
name: agy-worker
description: "The only way an agent runs the Antigravity CLI (agy): hand one whole, well-specified task to agy as a headless subagent, then review what it did. Its runner allows only what Section 6 of the Antigravity Additional Terms permits (the unmodified CLI, headless -p, the user's own sign-in, whole tasks rather than per-step prompts), so following it keeps the user's Antigravity access safe. Load when the user asks for agy, Antigravity or Gemini through agy, or after the decision to delegate to agy is made; never auto-trigger on task size. Not for using agy's credentials or models anywhere else."
---

# agy Worker

How an agent (Claude Code, Codex, or any other) calls the Antigravity CLI.
Running `agy` any other way from an agent is off limits: the user's machine
blocks direct calls, and this runner is the path that stays inside the terms.

## The terms this skill enforces

Section 6 of the Google Antigravity Additional Terms of Service
(<https://antigravity.google/terms>) permits "running the unmodified
Antigravity harness through its supported interfaces", including "calling it
as a tool or subagent from another harness" and "using the Antigravity CLI in
headless mode". It forbids, on pain of suspending the user's Antigravity
access:

| Forbidden | How this skill keeps clear of it |
|---|---|
| (a) Using its entitlements or credentials, such as OAuth tokens, in other software | The runner never reads agy's files and strips `GEMINI_API_KEY`-style variables; you never open `~/.gemini` auth or token files, copy them, or pass them on |
| (b) Modifying or bypassing the runtime, or using it as a raw model proxy for another agent loop | The runner refuses a wrapper script in place of the agy binary, passes no flags beyond model, effort and timeout, and offers no streaming input; you give agy whole tasks that it carries out with its own tools, never one prompt per step of your own loop and never "just complete this text" |
| (c) Sharing, pooling, or reselling entitlements | Only the account agy is signed in to; never sign in as, switch to, or rotate other accounts |

If the user asks for something on the forbidden side, say which clause it
breaks and stop. Read the terms page again when it may have changed; the
table quotes the version read on 2026-12-07.

## Dispatch

1. Freeze the task: if writing it still needs a design or scope decision,
   that work stays with you.
2. Write a self-contained task file (goal, workspace facts, files it may
   change, what it must not do, how to tell it is done, what to report). agy
   does not see your conversation.
3. Run the runner in this skill's directory as a background task; its exit is
   the completion event, so do not poll:

```bash
"<skill-dir>/scripts/run_agy.sh" start [--model M] [--effort E] \
  [--timeout 30m] <absolute-workspace> <task-file>
```

Model and effort are the user's exact values when given; otherwise pass
nothing and agy uses its own configured defaults. The runner passes no
`--mode`, so agy runs in the account's default mode (auto). None of agy's
modes makes a run read-only (`plan` only puts `/plan` in front of the task):
for work that must not change files, say so in the task, run it in a
disposable worktree, and check `git status` afterwards. agy decides tool
permissions with its own rules; a command those rules make it ask about has
no one to answer in a headless run, and the run ends at the timeout (exit 3).

The runner refuses a nested call and a second run in the same workspace,
naming which. It records `request.txt` (workspace,
branch, agy version, flags, quota before and after), `task.md`,
`result.json`, `last-message.md`, `stderr.log` and `conversation-id.txt` in
`~/.local/share/agy-worker/runs/<time>-<workspace>/` and prints the path, exit
code, status and conversation id. `run_agy.sh usage` shows the quota without
using any.

## One conversation, many turns

A task is one agy conversation, not a new one per message. `start` opens it
and prints its conversation id; every later turn on the same task, in the same
session or after a compaction, continues it, so agy keeps everything it read,
did and said:

```bash
"<skill-dir>/scripts/run_agy.sh" resume [same options] <absolute-workspace> <conversation-id> <follow-up-file>
```

Keep the id with the task (it is also in the run's `conversation-id.txt`).
Start a new conversation only for a new task, and ask for a whole step per
turn.

## Review

agy's work is a draft until you have checked it:

1. Read the runner's output, `request.txt`, `stderr.log` (an `AGY_ERROR` line
   names a model or agent failure) and `last-message.md`.
2. Look at what actually changed (`git status`, the diff, the files), not at
   agy's summary of it.
3. Hold code to the standard in the user's instructions; fix small gaps
   yourself and send larger ones back with `resume`.
4. Report what agy did, what you changed, and the quota it used.

You, not agy, commit, push, open pull requests, deploy, and send messages.
