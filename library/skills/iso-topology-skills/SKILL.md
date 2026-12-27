---
name: draw-iso-diagram
description: Create, inspect and continuously edit beautiful 2.5D isometric architecture diagrams with iso-topology. Official Apache-2.0 Skill using the local CLI or MCP server and Studio editor. Use for architecture descriptions, codebase maps, Data + AI pipelines, saved-project edits, readability fixes and Studio handoff.
license: Apache-2.0
---

# Draw and evolve an architecture diagram

Turn the user's architecture into a visible SVG and an editable project. You
write the diagram source; the user describes the system. Preserve architectural
facts while improving readability. Do not require the user to learn YAML,
install a coding agent, or supply a separate model API key for iso-topology.

## Choose the task

- **New diagram from a description:** identify components, directed relationships,
  meaningful groups and the intended reading context, then create the project.
- **Map a repository:** read [repository-map.md](references/repository-map.md)
  before authoring. Separate observed implementation from assumptions.
- **Change a saved diagram:** read [editing.md](references/editing.md). Start from
  the latest project on disk, not source remembered from the conversation.
- **Improve labels, composition or routes:** read
  [visual-review.md](references/visual-review.md). Diagnose the actual output.
- **Let the user adjust it:** follow the Studio handoff in
  [editing.md](references/editing.md), then reread the saved project on return.

Ask only for a missing fact that materially changes the architecture. Otherwise
proceed with a clearly stated assumption. Do not add queues, gateways, databases
or security layers merely to make a diagram more elaborate.

## Use the available engine

Prefer an already connected iso-topology MCP server; otherwise use an available
CLI. Do not configure MCP just to perform a task the CLI can already complete.
Read [runtime.md](references/runtime.md) when the runtime is missing, needs
verification, or you need the terminal equivalent of a tool call.

Start with `iso_capabilities(section="quickstart")` on MCP or
`isotopo capabilities --section quickstart` on the CLI (0.23.8+). Discover additional
vocabulary only when needed; the running version's capabilities and help are the
contract. The quickstart includes executable YAML: use it as the structural starting point. Do not enumerate the full catalog or create throwaway geometry probes before the first requested diagram. Do not copy a shape/icon catalog from memory or require a repository
checkout. Existing source styles and user constraints take precedence.

## Create the first diagram

1. Model stable IDs, concise labels, roles, groups and all required relationships.
   For a new diagram without explicit styling or geometry, let `design` measure
   and compose it. Keep layout automatic: do not invent `place`, `position`, `offset`, fixed group dimensions or row/column constraints unless the user requested that arrangement. Unrequested geometry constraints prevent the engine from comparing better compositions. Prefer isometric orthogonal routing; do not replace it with
   straight connectors to hide a layout issue. Respect an explicitly chosen view.
2. Choose `overview` for a README, `explanation` for detailed technical notes, or
   `deployment` for a larger infrastructure map. Set the intended display width
   when known. Do not force every composition into a square.
3. Write source inside the user's project and validate its exact contents.
   Fix errors; warnings require inspection, not automatic deletion of content.
   Pre-design overlap warnings can describe unresolved placement; assess final
   geometry from the design report, not by hand-positioning every source node.
4. Call `iso_design` with the exact source, format, purpose and an explicit
   `output_dir`, normally `diagrams/architecture`. For an existing project,
   follow the editing reference rather than starting over.
5. Inspect the returned report and the actual submitted SVG. Follow the review
   below before accepting the result. Save the returned `project.isotopo.json`
   as the canonical source-and-layout pair for the next edit.

For deliberately authored compositions, lower-level `render` remains supported.
It does not replay design state. Do not silently replace a user's authored
composition with a new design candidate.

## Review what the user will see

Read [visual-review.md](references/visual-review.md) for review and repair choices.
Check architecture fidelity, readable labels, endpoints/arrows, intersections,
unnecessary bends and visual hierarchy at the intended display size. A successful
command is not visual acceptance. A diagnostic score is not a screenshot.

Inspect the exact SVG returned by `design`, in a browser or by rasterizing that
file. Do not re-render raw source through `iso_snapshot` and mistake its possibly
different layout for the accepted design. PNG export is optional; a missing
rasterizer must not block SVG delivery. If no visual inspection is available,
state that limitation instead of claiming the drawing has been visually reviewed.

For an ordinary request, make at most two focused corrections. Each needs a
specific observed issue; do not repeat an unchanged reflow. Keep the last accepted
project and disclose remaining limitations. A user-requested visual optimization
may justify more work, with measured progress and preserved architecture.

Never remove requested nodes or relationships to improve appearance or scores.
A requested overview can aggregate detail only with an explicit scope and retained
supporting detail. Do not invent a representative endpoint for a real dependency.

## Keep it editable

- Read the latest `.isotopo.json` before each revision. Preserve its source,
  stable IDs, comments and unrelated relationships; use its exact `layout_state`
  as `previous` with MCP. CLI `design` can read the project directly.
- Treat locked positions and authored constraints as authoritative. Reflow is a
  deliberate recomposition, not a default response to every change.
- Render a candidate into a separate revision directory, inspect it, then advance
  the accepted project. Before replacing a served project, check it has not
  changed since you read it. If it changed, reread and reconcile.
- Never write automatically resolved coordinates into authored source as a
  side effect of preview. Keep source and layout state together.
- Advanced node appearances are opt-in. Preserve ordinary node defaults unless
  the user asks for advanced styling. Users need not know the backing technology.

## Deliver and continue

Show the SVG inline when the client supports it, or provide a clickable file
link. Include the actual editable project path, a brief account of what the
figure represents, and any material unresolved warning. Link only artifacts
that were actually generated. Do not claim a project save also refreshed an SVG.

Offer one concrete continuation appropriate to the task, such as adding a
component to this project or refining labels. Open Studio when manual adjustment
is requested, using the latest project and the background startup instructions.
Return the printed URL and stop command; otherwise an exact launch command is
enough. Installation of this skill does not authorize publishing, committing,
external uploads or other unrelated actions.
