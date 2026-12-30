---
name: hindsight
description: Search past agent sessions, memories, rules and notes on demand (pull mode via hindsight CLI) before asking the user to repeat a decision, link or past fix.
---

`hindsight --help` lists every verb.

- `hindsight recall "<subject, project, exact words>"` then `hindsight recall --session <sid>`.
- Narrow with `--project <path fragment>`, `--before YYYY-MM-DD`, `--type msg,session,memory,doc,rule,note`.
- Secrets appear as `[secret]`; never display one found in a raw transcript.
- Nothing convincing: say so, with the queries you tried.
- Missing sessions of a harness: `hindsight doctor`, then ask the user before adding it to `sources`.
