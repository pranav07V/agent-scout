# Agent Scout

A **$0, standalone, public-ready** curation bot that discovers AI agent skills (`SKILL.md`), MCP servers, and useful tool websites, vets them through a **3-layer security pipeline**, proposes the best 2–3 per day via GitHub PRs (with optional Telegram alerts), learns from your merge/close verdicts each week, and syncs approved skills into **Google Antigravity**, **Codex CLI**, and **Claude Code** via Windows Directory Junctions / POSIX symlinks.

## Architecture

```
GitHub Actions (every 6h + PC repository_dispatch)
  ├── discover  -> GitHub Search/Trending/Releases, HN, Bluesky, Directories, Doc Watcher, Inbox
  ├── dedupe    -> Free heuristics (no megarepo bias) + SQLite FTS5 near-duplicate check
  ├── triage    -> Batched LLMRouter (5-6 items/call) + active memory/lessons.md injection
  ├── vet       -> 1) Static scanner  2) Groq Prompt Guard 2  3) Clean-context LLM judge
  └── propose   -> Curates human SKILL.md (pinned SHA) or Tool Card -> GitHub PR + Telegram card
                                                                            │
                                                      [You Merge / Close] ──┴──> weekly reflect.yml (PR)
                                                              │
                                          Local Windows PC: git pull && scout sync --apply
                                          (NTFS Directory Junctions -> Antigravity / Codex / Claude Code)
```

## Quick Start (Windows 11)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env   # add GEMINI_API_KEY (and optionally GROQ_API_KEY, OPENROUTER_API_KEY)
.\.venv\Scripts\scout.exe doctor
.\.venv\Scripts\scout.exe sync            # dry-run preview
.\.venv\Scripts\scout.exe sync --apply    # creates NTFS Directory Junctions (no Admin needed)
```

Register automatic logon sync on Windows 11:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_sync_task.ps1
```

## GitHub Actions Setup (Public Repo, $0)

1. Push to a new **public** GitHub repository.
2. Under **Settings → Actions → General → Workflow permissions**, enable **Read and write permissions** and **Allow GitHub Actions to create and approve pull requests**.
3. Create one pinned Issue titled `inbox` with label `inbox` for manual links and PC-agent signals.
4. Add repository secrets:
   - Required (at least one): `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`
   - Optional Telegram hybrid alerts: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_SKILL_TOPIC_ID`

## Connecting Your Local PC Agent (`bridge/scout_bridge.py`)

Copy `bridge/scout_bridge.py` into your local PC agent. It runs a local relevance gate, strips all private data (screenshots, X handles, personal notes), and forwards only scrubbed public URLs via a fine-grained PAT (`SCOUT_INBOX_TOKEN`) scoped solely to this repo.
