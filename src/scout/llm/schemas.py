"""Strict Pydantic v2 schemas for all LLM outputs in Agent Scout."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TriageItemResult(BaseModel):
    item_id: str
    kind: Literal["skill", "mcp", "tool_site", "repo", "skip"]
    relevance: float = Field(ge=0.0, le=10.0)
    novelty: float = Field(ge=0.0, le=10.0)
    works_with: list[Literal["claude", "codex", "antigravity", "general"]] = Field(
        default_factory=list
    )
    summary: str = Field(max_length=400)
    why: str = Field(max_length=400)
    red_flags: list[str] = Field(default_factory=list)


class TriageBatchResult(BaseModel):
    results: list[TriageItemResult] = Field(default_factory=list)


class InjectionVerdict(BaseModel):
    injection_suspected: bool
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    evidence: list[str] = Field(default_factory=list)
    summary: str = Field(max_length=400, default="")


class ToolCardDraft(BaseModel):
    slug: str = Field(min_length=2, max_length=48)
    name: str = Field(max_length=120)
    what_it_does: str = Field(max_length=400)
    when_to_use: list[str] = Field(default_factory=list)
    needs_auth: bool = False
    auth_notes: str = Field(default="None", max_length=200)
    sample_usage: str = Field(default="", max_length=800)


class ReflectionProposal(BaseModel):
    new_lessons: list[str] = Field(default_factory=list)
    retire_lessons: list[str] = Field(default_factory=list)
    source_weight_adjustments: dict[str, float] = Field(default_factory=dict)
    rationale: str = Field(max_length=1200, default="")
