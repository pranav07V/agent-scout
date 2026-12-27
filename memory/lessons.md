# Scout Judgment Lessons

These active lessons are injected into the triage prompt and updated via weekly `reflect` PRs.

- Prefer focused, reusable `SKILL.md` packages, MCP servers, and concrete agent utilities over giant general-purpose frameworks (>40k stars) unless the repo ships dedicated agent skills.
- Prioritize candidates that work cleanly across Claude Code, Google Antigravity, and Codex CLI (`agentskills.io` format).
- Reject vague "awesome-prompts" dumps, wrapper-only repos with no documentation, and engagement-bait collections.
- Treat inbox items (from X/LinkedIn PC signals or manual links) as high-priority leads, but still apply full security vetting.
- Avoid duplicating capabilities already present in the active library; prefer one high-quality skill per capability.
- Apply stricter quality and utility filtering to github_search candidates; do not let surface-level SKILL.md structure inflate scores (>=8.5) when the actual capability is trivial or low-quality.
