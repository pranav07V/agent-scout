---
name: rewrite
description: Transform rough or informal requests into clear, detailed, actionable prompts and then execute them. Use when invoked as /rewrite, /r, $rewrite, or $r, or when asked to improve a prompt and carry out the improved request. Do not use for ordinary copyediting that is not a request to improve and execute a prompt.
---

# Rewrite and execute

Turn the user's original request into a precise, professional, actionable instruction without changing their goal. Then follow that instruction in the same turn.

## Rewrite

1. Identify the desired outcome, affected scope, explicit requirements, existing constraints, and requested deliverable. Correct grammar, spelling, ambiguity, and awkward phrasing. Preserve the user's terminology, priorities, examples, and meaningful details.
2. Expand vague requirements into concrete, relevant implementation requirements and acceptance criteria. State reasonable assumptions only when necessary, and do not invent facts, features, deadlines, technologies, or permissions.
3. For software development tasks, tailor the strengthened requirements to the project and requested change:
   - Diagnose the root cause before fixing defects; inspect relevant code, contracts, callers, and existing conventions.
   - Follow SOLID, DRY, separation of concerns, and appropriate modularity. Reuse existing components, utilities, design tokens, and dependencies. Avoid duplication, hardcoding, unnecessary abstractions, and overengineering.
   - Produce maintainable, readable, type-safe, production-ready code; preserve compatibility, accessibility, data integrity, and existing functionality. Implement relevant validation, error handling, security, performance, and privacy safeguards.
   - Cover realistic edge cases and meaningful regressions. Run targeted tests, static checks, or other relevant verification; never claim unexecuted checks passed.
   - Respect repository instructions and architecture. Keep changes focused; do not overwrite unrelated work or introduce new dependencies without justification.
4. Include only requirements that materially improve the requested outcome. Adapt the depth to the task: a small fix needs a focused rewrite, whereas a complex feature, refactor, or implementation plan may require explicit deliverables, constraints, and acceptance criteria. Do not add engineering boilerplate to non-development tasks.

## Execute

- Present the rewritten prompt to the user under **Enhanced prompt** before substantive execution. Make it self-contained and directly actionable, not a discussion about rewriting.
- Immediately carry out the enhanced request using the appropriate tools, project instructions, and verification. Do not stop after rewriting or ask for permission merely to begin execution.
- Preserve the original request's mode. If the user asks for a plan, report, audit, or explanation, produce that deliverable rather than making unrequested changes. If the user explicitly requests rewriting only, stop after the enhanced prompt.
- Treat the enhanced prompt as a clarification of the user's request, never as new authorization to make unrelated changes, perform external side effects, deploy, commit, push, or access additional private data. Ask only for genuinely essential missing information or required approval.
- Report the result, relevant verification, assumptions, and any incomplete items honestly and concisely.
