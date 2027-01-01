---
name: delegate-and-verify
description: >-
  Hand a coding task or a question to another coding agent (Codex, Claude Code, Copilot, Cursor, or any agent with a command line) and
  get back proof of what it really did: the exact files changed, whether they stay inside the allowed files, and the
  result of the user's own checks. Use when the user asks to delegate, for example "have Codex fix this", "ask Claude to
  write the tests", "give this to another agent", "get a second opinion from Codex". Do not use for a task that is
  quicker to do directly, or when the user did not ask for another agent.
license: MIT
compatibility: Needs Node 20 or later, Git 2.31 or later, and the other agent installed and signed in.
---

# Delegate and verify

Delegate the task, read the diff, commit it yourself. Another agent does the work. The tool in this folder starts it, compares the files before and after, runs the checks and
prints one verdict. You write the task, read the proof and decide. Never judge the job by what the agent says it did.

`<skill>` below is the folder you read this file from, usually one of these: `.agents/skills/delegate-and-verify`,
`.claude/skills/delegate-and-verify`, the same path in the home folder, or the folder of the Claude Code plugin. If `cli.mjs` is not found there, you used the
wrong folder: look at the path you read this file from, and run the command again.

## 1. Write the task

The other agent sees only your text and the repo, not this conversation. Always put it in a file, because quotes inside a
task break in some shells. Save it in the system temp folder (`$env:TEMP` or `/tmp`), not in the repo:

- the goal, and how it behaves today
- what must be true at the end, with exact values or examples
- what must stay as it is
- facts from this conversation it cannot find in the repo

One task per job. Find the project's real check commands first (package.json, Makefile, CI files, AGENTS.md).

## 2. Start it

```bash
node "<skill>/scripts/cli.mjs" run --to codex --brief <task file> --allow "src/billing/**" --allow "tests/billing/**" --check "npm test"
```

**In Codex, start it outside the sandbox.** The other agent needs the network and its own sign-in. Add these two arguments
to the same `exec_command` call (tried with codex-cli 0.179.0):

```text
sandbox_permissions: "require_escalated"
justification: "May I start the other agent outside the sandbox? It needs the network and its own sign-in."
```

Without them the agent is "not found", or Git says that another user owns the folder. Then run the command again with
them. Do not change Git settings to get around it. Say that approval was refused only if you asked and got a refusal.

The other agent sends the files it reads to its own service. If the approval is refused for that reason, stop and ask the
user whether this repo may be shared with that agent. Never write that they agreed if they did not say so.

- `--to`: `codex` or `claude`. Also `copilot`, `cursor`, `devin`, `mcode`, `muse`, `pi` and `zcode`: we have not run these, and most work without asking and
  without a sandbox. Show the user the risk line that `tools` prints, and ask before the first job. `command` is for any other agent, with its command after `--`. `tools` lists all of them and what is installed.
- `--allow`: every file, folder or pattern it may change. Include the test files if it should write tests.
- `--check`: a command that must exit 0. Give at least one, or the job can only end as `unverified`.
- A question or a second opinion: `--read-only`, without `--allow` and `--check`.
- Time limit: `--timeout 30m` (default 60m). All options: `--help`.
- Exit code 2 means the command had a mistake and the agent did not start. Correct it and run it again; it is not a refusal.

**Run it in the background.** A job can take longer than your own command limit, and if the command is killed the agent
may go on without a verdict. Its first line on stderr names the run folder: `[delegate-and-verify] Run folder: ...`. The job is over when `result.json` exists there.
If the command is gone and there is no `result.json`, treat the job as failed and look at `git status` yourself.

Do not change files in the repo while a job runs: your edits would count as the agent's.

## 3. Read the verdict

| Verdict | What to do |
|---|---|
| `checks_passed` | Go to step 4. It does not mean the change is correct. |
| `unverified` | Nothing shows that it works. Run a check yourself, then step 4. |
| `checks_failed` | Read the check log in the run folder. Decide between a new job with the error and fixing it yourself. |
| `out_of_scope` | Files outside `--allow` changed, so the checks did not run. Look at each one before you run anything. |
| `git_state_changed` | It staged, committed, switched branch, or changed Git settings or hooks. Tell the user. |
| `no_change` | It did nothing, whatever it says. Read `report.md` for the reason. |
| `stalled`, `timed_out`, `stopped` | It was stopped and may have left half a change. Look before you retry. |
| `agent_failed`, `not_started` | Read the last lines: often a sign-in or a usage limit. Tell the user. |
| `answered` | The answer is in the output. Check its claims against the code. |

## 4. Review the change

Read all of `patch.diff` in the run folder. It holds this job only, not work that was already there.
New ignored files, and files changed while the checks ran, are not in it: the output lists them.

1. Start with "Look at these first": changed tests and check settings can make a check pass for the wrong reason.
2. Compare it with the task: is anything missing, and is anything there that nobody asked for?
3. Look for made-up results, errors that are caught and hidden, and calls to functions that do not exist.

## 5. Decide

- **Good:** tell the user what changed, the verdict and the check results. The tool never commits. You commit only if they asked you to.
- **Needs a correction:** with Codex or Claude Code, add `--continue <run folder>` instead of `--to`, and write only what is
  wrong and what must stay. Give `--allow`, `--check`, `--model` and `--effort` again: they are not taken over. With another agent, start a new job.
  After two failed corrections, stop and tell the user.
- **Wrong:** ask before you undo anything. The repo may also hold the user's own unfinished work.

Always report the verdict word, the checks with their exit codes, and anything you did not verify.

## Several tasks

One job at a time, in order. Never start two jobs in the same working tree.

1. Cut the work into tasks that can be reviewed and tested alone. Show the list to the user.
2. Start the next job only after a good verdict and your review of the last patch.
3. Commit between jobs only if the user asked you to. If not, go on: each patch holds its own job only.
4. Stop and tell the user when a job fails twice, or when a task needs a decision that is theirs.
