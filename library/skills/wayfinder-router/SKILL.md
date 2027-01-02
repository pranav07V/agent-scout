---
name: wayfinder
description: Use before grep/find for locating files, symbols, docs, call paths, or impact. Returns ranked line ranges (~260 tok), slices, signature maps, shortest call paths, and blast radius. Reserve grep for exact literal strings.
---

Prefer `wayfinder` MCP tools (`route`, `slice`, `neighbors`, `path`, `impact`, `map`) or CLI (`wayfinder route "<query>"`).
On `ABSTAIN`, fall back to scoped `grep`.
