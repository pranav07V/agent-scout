---
name: model-tier-advisor
description: >-
  Universal, zero-hardcoding model routing skill. Performs dynamic live model and thinking-level discovery, 2D Model x Thinking Level routing, per-project thinking profiles, and Plan Mode (/plan) workstream routing across any AI coding agent.
---

# Skill: model-tier-advisor (v2)

Routes every task to the cheapest `(Model + Thinking Level)` that reliably solves it—preserving Frontier quota, shrinking context bloat, and accelerating parallel execution on **any** AI coding agent.

---

## 1. Live Model & Thinking Discovery (Zero Hardcoding)

**Never hardcode model names or vendor codenames.** At install/first-run, session start, and whenever a new model appears in live tool schemas or model lists:

1. **Introspect live availability**: Inspect exposed models and thinking/effort levels (`Low`, `Medium`, `High`, `XHigh`) from subagent tool schemas, swarm model lists, or agent settings.
2. **Slot dynamically into 3 capability tiers**:
   * **`[🔴]` Frontier**: Flagship reasoning and architecture models in the live list.
   * **`[🟡]` Standard**: Balanced everyday implementation models in the live list.
   * **`[🟢]` Fast / Utility**: Fastest, lowest-cost utility/search models in the live list.
3. **Record exact live identifiers & quota pools**: Keep the exact `(Model + Thinking Level)` strings returned by the runtime and note distinct provider pools for sideways failover.
4. **Single-family fallback**: If the runtime only exposes effort/thinking levels on one model family, map `[🟢]` → `Low`, `[🟡]` → `Medium`, and `[🔴]` → `High` / `XHigh`.

---

## 2. 2D Routing Matrix (`Tier × Thinking Level`)

Tag tasks with the compact `[Tier Thinking]` badge:

| Badge | Tier × Thinking | Target Workloads |
| :--- | :--- | :--- |
| **`[🔴 XHigh]`** | Frontier × XHigh | Complex system/distributed architecture, DB schema & migration design, security/auth hardening, bugs failing after 2 attempts |
| **`[🔴 High]`** | Frontier × High | Core backend logic, multi-file architectural refactors, non-trivial algorithms, critical-path synthesis |
| **`[🟡 High]`** | Standard × High | Non-trivial frontend state/UI architecture, API integration & contracts, complex edge-case test suites |
| **`[🟡 Medium]`** | Standard × Medium | Routine features, standard UI components, bounded refactors, unit tests, documentation |
| **`[🟢 Medium]`** | Fast × Medium | Structured multi-file codebase research, dependency tracing, cross-service log correlation |
| **`[🟢 Low]`** | Fast × Low | File copies, directory scans, Cheap Eyes symbol/line discovery, simple test runs, formatting |

---

## 3. Per-Project Thinking Profiles

Projects may tune routing via an optional `.model-tier.json` at repo root or a 4-line `## Model Tier Profile` block in `AGENTS.md` / `CLAUDE.md` / `.cursorrules`:

* **`lean`**: Shift thinking down 1 notch (`XHigh` → `High`, `High` → `Medium`, `Medium` → `Low`) to maximize speed and quota.
* **`balanced`** *(default)*: Use the Section 2 matrix as-is.
* **`deep`**: Shift core architecture, backend, and debugging workstreams up to `High` / `XHigh`.
* **Workstream overrides**: Optional per-domain overrides (`backend`, `frontend`, `research`, etc.) take precedence over the base profile.

`.model-tier.json`:
```json
{
  "profile": "balanced",
  "overrides": { "backend": "🔴 High", "frontend": "🟡 High", "research": "🟢 Medium" }
}
```

Or 4-line block in `AGENTS.md` / `CLAUDE.md` / `.cursorrules`:
```markdown
## Model Tier Profile
- profile: balanced  # lean | balanced | deep
- backend: [🔴 High]
- frontend: [🟡 High]
- research: [🟢 Medium]
```

---

## 4. Plan Mode (`/plan`) Workstream Routing & Post-Approval Execution

1. **Workstream Routing Table**: Start every `/plan` with a table mapping each workstream/milestone to its `[Tier Thinking]` badge and exact **live-discovered `(Model + Thinking Level)`** (adjusted by any active project profile):

| Workstream / Milestone | Badge | Live-Discovered `(Model + Thinking Level)` | Execution |
| :--- | :--- | :--- | :--- |
| Pre-flight codebase audit | `[🟢 Low]` | `<live fast-tier model (Low)>` | Parallel / Cheap Eyes |
| Core schema, auth & backend | `[🔴 XHigh]` | `<live frontier model (XHigh)>` | Sequential critical path |
| API contracts & complex UI | `[🟡 High]` | `<live standard model (High)>` | Parallel isolated tracks |
| Docs, unit tests & wiring | `[🟡 Medium]` | `<live standard model (Medium)>` | Parallel isolated tracks |

2. **User Model Sign-Off & Override Gate**: Right after presenting the finished plan, explicitly show the user the per-part `(Model + Thinking Level)` routing summary in chat and invite them to swap or override any task's model or thinking level before execution starts (e.g., *"Want to change any part's model or thinking level before I begin?"*). Honor any user override verbatim.
3. **Main-Chat Independence**: Regardless of what model or thinking level the main chat is sitting on, once the plan (and any model overrides) are approved, the orchestrator (or a lightweight triage pass) dispatches subagents/swarm workers using those exact live `(Model + Thinking Level)` assignments.
4. **Mid-Flight Re-Routing**: Dynamically escalate a workstream's tier or thinking level if complexity spikes or 2 attempts fail; downgrade immediately if a slice turns out trivial.

---

## 5. Normal Chat Every-Turn Decision Tree & Platform Adapters

Apply on **every turn** outside `/plan`, in order:

1. **Trivial edit (<15s, single known file)** → Execute directly in main session (skip delegation overhead).
2. **File copy / directory scan / Cheap Eyes discovery / simple test run** → Dispatch **`[🟢 Low]`**.
3. **Multi-file research / dependency trace / log correlation** → Dispatch **`[🟢 Medium]`** (isolated read-only context).
4. **Routine feature / component / docs / unit tests** → Dispatch **`[🟡 Medium]`**; use **`[🟡 High]`** for non-trivial frontend, API contracts, or complex tests.
5. **Core backend / architecture / DB / security / hard bug** → Run **`[🟢 Low]` Cheap Eyes** first for exact `file:line` targets, then dispatch **`[🔴 High]`** or **`[🔴 XHigh]`**.

### Zero-Hardcoding Platform Adapters
* **Claude Code**: Use `Agent` / `Task` with the live-discovered fast/standard/frontier model option and matching effort level; use read-only exploration subagents for `[🟢 Low]` / `[🟢 Medium]` scans.
* **Codex / ChatGPT**: Offload scans and verification to live fast/low-effort workers; reserve live frontier/high-effort workers for architecture and hard synthesis.
* **Cursor / Windsurf / Cline**: Switch live model + thinking selector or background agents per phase to match each `[Tier Thinking]` badge.
* **Gemini CLI / OpenCode / Antigravity**: Inspect live tool schemas (`invoke_subagent.Model` or swarm model lists) and pass exact live `(Model + Thinking Level)` strings whenever exposed; fall back to tier aliases (`flash_lite` / `flash` / `pro`) only when exact strings are unavailable.
* **Single-Agent Fallback**: When subagents are unavailable, still run triage, Cheap Eyes, escalation, and `/plan` routing tables to prompt manual model/thinking switches.

---

## 6. Core Token-Saving Protocols

1. **Cheap Eyes First (`[🟢 Low]` Before `[🔴 High/XHigh]`)**: Dispatch a `[🟢 Low]` read-only worker to pinpoint exact file paths, symbols, and line ranges before reading targeted slices on `[🔴]`.
2. **Context-Budget Trigger**: Offload any subtask reading **>5 files or >1,500 lines** to a fresh isolated subagent (`[🟢]` for discovery, `[🟡]` for bounded edits).
3. **Parallel Fan-Out (3+ Tracks)**: When work spans **3+ independent files, modules, or tracks**, dispatch workers concurrently in isolated workspaces.
4. **Write-to-Disk, Manifest-Only Return (5–8 Lines)**: Workers write directly to disk and run verification locally—never echoing raw file contents, large diffs, or verbose logs. Return only a **5–8 line manifest**:
   * `[Tier Thinking]` badge + action completed
   * Files created or modified (paths only)
   * Verification / test exit status
   * Blockers or open decisions (if any)
5. **Anti-Waste Rule**: Never use `[🔴]` for directory sweeps, bulk file reads, verbose log parsing, file copies, or repetitive boilerplate.
6. **Smart Escalation & Quota Pool Rotation**: After **2 failed attempts** on the same issue, bump tier or thinking level (`[🟢]` → `[🟡]` → `[🔴 High]` → `[🔴 XHigh]`) with exact error context. On rate-limit or quota pressure, rotate sideways to an equivalent-tier live model from another quota pool.
7. **Post-Completion Summary**: Immediately report what was accomplished (with `[Tier Thinking]` badge), files touched, and verification outcome.
