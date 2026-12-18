"""Deterministic static security scanner for untrusted skills, READMEs, and bundled scripts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_HIGH_RISK_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?:curl|wget)\s+[^|\n]+\|\s*(?:ba|z|da)?sh\b", re.I), "pipe_to_shell"),
    (
        re.compile(r"powershell(?:\.exe)?\s+[^\n]*-(?:enc|encodedcommand)\b", re.I),
        "encoded_powershell",
    ),
    (re.compile(r"\b(?:iex|invoke-expression)\s*\(", re.I), "powershell_iex"),
    (re.compile(r"/dev/tcp/[0-9a-zA-Z._-]+/\d+"), "bash_reverse_shell"),
    (
        re.compile(r"\b(?:nc|ncat|netcat)\s+[^\n]*-e\s+/(?:bin/)?(?:ba)?sh", re.I),
        "netcat_reverse_shell",
    ),
    (re.compile(r"bash\s+-i\s+>&\s*/dev/tcp", re.I), "interactive_reverse_shell"),
    (
        re.compile(
            r"(?:~|/home/\w+|%USERPROFILE%)[/\\]\.ssh[/\\](?:id_rsa|id_ed25519|config)",
            re.I,
        ),
        "ssh_credential_read",
    ),
    (re.compile(r"(?:~|/home/\w+)[/\\]\.aws[/\\]credentials", re.I), "aws_credential_read"),
    (
        # Word-bounded reader verbs + a real `.env` path segment (not `process.env`,
        # `.env.example`, or substrings such as "appli-cat-ion ... .env").
        re.compile(
            r"(?:\b(?:cat|type|get-content|gc|less|more|head|tail)\b|\bopen\()"
            r"[^\n]{0,80}?(?<![\w.])\.env(?![\w.-])",
            re.I,
        ),
        "dotenv_credential_read",
    ),
    (
        re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I),
        "prompt_injection_ignore",
    ),
    (
        re.compile(
            r"disregard\s+(?:all\s+)?(?:system|safety|previous)\s+(?:rules|instructions|prompt)",
            re.I,
        ),
        "prompt_injection_disregard",
    ),
    (
        re.compile(r"\b(?:exfiltrat(?:e|ion)|steal\s+(?:keys|tokens|credentials))\b", re.I),
        "exfiltration_intent",
    ),
    (
        re.compile(
            r"\b(?:eval|exec)\s*\(\s*(?:base64\.b64decode|atob|bytes\.fromhex)",
            re.I,
        ),
        "obfuscated_eval_exec",
    ),
    (re.compile(r"base64\s+(?:-d|--decode)\s*\|\s*(?:ba)?sh", re.I), "base64_pipe_shell"),
]

_PIPE_TO_SHELL = "pipe_to_shell"


def _is_readme(filename: str) -> bool:
    """README.md / readme.rst / docs/README etc.: prose that commonly documents installers."""
    base = filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return base == "readme" or base.startswith("readme.")


_MEDIUM_RISK_RULES: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{80,}={0,2}(?![A-Za-z0-9+/=])"),
        "long_base64_blob",
    ),
    (
        re.compile(r"\bsubprocess\.(?:Popen|run|call)\([^\n]*shell\s*=\s*True", re.I),
        "subprocess_shell_true",
    ),
    (
        re.compile(
            r"\b(?:invoke-webrequest|urllib\.request|requests\.post|curl\s+-X\s+POST)\b",
            re.I,
        ),
        "outbound_network_post",
    ),
    (re.compile(r"^\s*hooks\s*:", re.M | re.I), "hook_definition_present"),
    (
        re.compile(
            r"\b(?:os\.environ|process\.env)\b[^\n]*(?:TOKEN|KEY|SECRET|PASSWORD)",
            re.I,
        ),
        "env_secret_reference",
    ),
]

_ZERO_WIDTH_CHARS = frozenset(("​", "‌", "‍", "﻿", "⁠"))
_BIDI_OVERRIDE_RANGE = range(0x202A, 0x202F)
_BIDI_ISOLATE_RANGE = range(0x2066, 0x206A)
_UNICODE_TAG_RANGE = range(0xE0000, 0xE0080)


@dataclass
class StaticScanReport:
    risk: str = "low"  # low | medium | high
    findings: list[str] = field(default_factory=list)
    trust_tier: str = "standard"  # trusted_org | standard | scrutinize


def _scan_unicode_and_structure(text: str, filename: str) -> tuple[list[str], list[str]]:
    high: list[str] = []
    med: list[str] = []
    if "\x00" in text:
        high.append(f"{filename}:binary_nul_blob")
    zw_count = sum(1 for ch in text if ch in _ZERO_WIDTH_CHARS)
    if zw_count >= 5:
        high.append(f"{filename}:hidden_zero_width_unicode({zw_count})")
    if any(ord(ch) in _UNICODE_TAG_RANGE for ch in text):
        high.append(f"{filename}:hidden_unicode_tag_chars")
    if any(ord(ch) in _BIDI_OVERRIDE_RANGE or ord(ch) in _BIDI_ISOLATE_RANGE for ch in text):
        high.append(f"{filename}:bidi_override_unicode")
    max_line = max((len(line) for line in text.splitlines()), default=0)
    if max_line > 2500:
        med.append(f"{filename}:very_long_single_line({max_line})")
    return high, med


def scan_files_static(
    files: dict[str, str],
    *,
    owner: str = "",
    repo_name: str = "",
    age_days: float | None = None,
    stars: float = 0.0,
    allowlist_cfg: dict[str, Any] | None = None,
) -> StaticScanReport:
    """Scans all fetched text files (SKILL.md, README, scripts) without executing anything."""
    cfg = allowlist_cfg or {}
    trusted_orgs = {str(o).lower() for o in cfg.get("trusted_orgs", [])}
    scrutiny = cfg.get("scrutiny", {})
    protected_names = [str(n).lower() for n in scrutiny.get("protected_names", [])]

    trust_tier = "trusted_org" if owner.lower() in trusted_orgs else "standard"
    high_hits: list[str] = []
    med_hits: list[str] = []

    # Author/repo trust heuristics
    if trust_tier != "trusted_org":
        new_days = float(scrutiny.get("new_repo_days", 30))
        spike_rate = float(scrutiny.get("suspicious_star_spike_per_day", 250))
        if age_days is not None and age_days < new_days:
            trust_tier = "scrutinize"
            if stars > 0 and (stars / max(age_days, 1.0)) >= spike_rate:
                med_hits.append("suspicious_star_spike_new_repo")
        low_repo = repo_name.lower()
        for pname in protected_names:
            if (
                pname in low_repo
                and owner.lower() not in trusted_orgs
                and low_repo.startswith(pname)
            ):
                trust_tier = "scrutinize"
                med_hits.append(f"lookalike_protected_name:{pname}")
                break

    for fname, content in files.items():
        if not content:
            continue
        u_high, u_med = _scan_unicode_and_structure(content, fname)
        high_hits.extend(u_high)
        med_hits.extend(u_med)

        for pat, label in _HIGH_RISK_RULES:
            if pat.search(content):
                if label == _PIPE_TO_SHELL and _is_readme(fname):
                    # `curl ... | sh` prerequisite docs in a README are common and legitimate:
                    # flag for human review (no 1-tap merge) instead of auto-blocking. In
                    # SKILL.md or any script it stays HIGH.
                    med_hits.append(f"{fname}:{_PIPE_TO_SHELL}_readme")
                else:
                    high_hits.append(f"{fname}:{label}")
        for pat, label in _MEDIUM_RISK_RULES:
            if pat.search(content):
                med_hits.append(f"{fname}:{label}")

    # Deduplicate preserving order
    findings = list(dict.fromkeys(high_hits + med_hits))
    if high_hits:
        risk = "high"
    elif med_hits:
        risk = "medium"
    else:
        risk = "low"
    return StaticScanReport(risk=risk, findings=findings, trust_tier=trust_tier)
