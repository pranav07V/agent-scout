# Agent Scout

Goal: $0 standalone public bot that discovers, curates, and security-vets AI agent skills (`SKILL.md`), MCP servers, and tool cards, proposes them via GitHub PRs, learns from merge/close verdicts, and syncs approved skills locally via Windows Directory Junctions / POSIX symlinks.

## Non-Negotiable Rules
- Python 3.11+, `uv`/`pip`, `pytest`, `ruff`. Strict type hints, small testable functions.
- Every LLM call goes through `LLMRouter` and returns Pydantic-validated JSON.
- LLM calls reading untrusted scraped text have **no tools and no write access**.
- **Never** execute, install (`pip`/`npm`), or import anything fetched from a candidate repo.
- **Curate, don't hallucinate:** If a candidate repo contains human-written `SKILL.md` files, fetch and vet them directly and pin the commit SHA. Only write `bot_written: true` Tool Cards for websites, APIs, or non-skill utilities.
- On Windows 11, `scout sync` uses NTFS Directory Junctions (no Admin/Developer Mode required) and never overwrites non-managed folders.
- Every source adapter has saved fixtures and offline tests (zero live network in `pytest`).
- Secrets come only from environment variables; never log or print secrets.
