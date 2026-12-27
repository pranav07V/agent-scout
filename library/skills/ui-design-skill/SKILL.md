---
name: ui-design
description: >-
  Make AI-built interfaces look designed, not generated. Design, build,
  improve or review websites, landing pages, product pages, dashboards, mobile
  and desktop apps, components and design systems. Picks one of ten visual
  directions per product and varies it, adapts Dribbble references without
  copying, adds polish and real 3D (three.js, React) when it helps, and checks
  working states, keyboard, narrow screens and reduced motion. Use for any UI
  request, including "make it beautiful", "like Dribbble", "modern", "it looks
  generic" or "красиво". Skip backend-only work.
---

# UI Design Skill

Make the next useful action easy to find, understand, and complete, and make the result look like the best current product work: light, clear, confident, with one focal point and real content. Start from the product’s content, audience, and established design system.

For anything new without a brand, **choose a direction on purpose** with [visual directions](./skills/visual-directions/SKILL.md) (ten looks and a house taste, see the [gallery](./examples/directions.html)) and **finish it** with [polish](./skills/craft-polish/SKILL.md). Never fall back to one default look; that is what makes results look the same.

## Workflow

1. **Read the brief and the project.** Identify the user, the job they came to do, and the hardest decision on the screen. For an existing UI, inspect the real route, components, tokens, dependencies, and interaction patterns. For an ambiguous brief, use [read-the-brief](./skills/read-the-brief/SKILL.md) and state consequential assumptions.
2. **Choose the right deliverable.** For a build or redesign, follow the normal entry point. For improvements to an existing interface, start from its visual baseline and keep the user’s preferred direction. For a review, give prioritized issues with evidence, impact, and concrete fixes. For a concept or prompt, describe the flow, hierarchy, relevant states, and constraints in the requested format.
3. **Research references before choosing a visual direction.** Open supplied shots first. When web access is available, search Dribbble for new interfaces and substantial visual redesigns, even when the brief has no links. Select a few examples by task and platform, then turn specific observations into design choices and checks. Follow [reference research](./skills/reference-research/SKILL.md) for search, source verification, and offline fallback. For a focused edit, the existing interface is usually the reference. Then **choose the look** with [visual directions](./skills/visual-directions/SKILL.md): extract a spec sheet from the references, pick a direction from the domain and mood, and vary its accent, composition and font so it differs from the last project.
4. **Set the hierarchy.** Pick the main action or piece of information. Group related content and label functions with the product’s own words. Use the [design lock](#design-lock) to describe the direction at a scale that fits the change. Name the direction in the lock; [design recipes](./skills/design-recipes/SKILL.md) map product types to directions, accents and compositions.
5. **Build with the project’s stack.** Reuse components, tokens, and native controls. For a new project, start from the [UI kit](./templates/ui-kit/README.md) (finished components for all ten directions) and a [composition](./references/compositions.md), then make the signature detail your own. For a new project without a specified stack, follow the React + TypeScript + Vite default in [implementation and stacks](./references/implementation.md). Choose compatible primitives when controls need complex behavior. For three.js or 3D models, follow [3D on the web](./skills/craft-3d-web/SKILL.md) and use the [React three.js starter](./templates/react-three-starter/) when it fits. For raw WebGL2, choose the canvas bounds around the subject and trace a user action through the shader and its fallback. Compare silhouettes and interaction with the last screen before reusing a layout. See [craft-webgl](./skills/craft-webgl/SKILL.md) and [webgl-shaders.md](./references/webgl-shaders.md).
6. **Polish, critique, verify.** Measure the rendered page with `node scripts/audit_page.mjs <url> shots`, look at the screenshots, and score it with the anchored [critique](./references/critique.md). Measured problems cap the matching scores. Fix every FAIL and the two weakest points, then measure again with `--baseline`. Done means no FAIL, nothing below 4, and at least 40 of 50. Open the real route. Exercise the main task and the states it reaches, then check the design decisions from the references at the target sizes. Use the [review](./skills/design-review/SKILL.md) and [stress test](./skills/stress-test/SKILL.md) as needed. Report the sources that shaped the result, what changed, and what you actually verified.

## Improve an existing design

1. **Find the baseline.** Inspect the current screen or the version the user prefers. Record its recognizable details, such as the headline treatment, navigation, spacing, surfaces, and accent. Capture wide and narrow views if available.
2. **Tie each change to a task.** Pick the issue to solve and the expected behavior. Preserve familiar routes, terminology, and visual details while improving the requested flow. Reuse its components, tokens, and responsive patterns.
3. **Compare like for like.** Use the same content and viewport for before-and-after checks. Test the changed states and confirm that the screen is still recognizable. Ask about direction only when the intended baseline is genuinely ambiguous and the choice would change the work.

## Design lock

Use this as a short working note for a new view or broader redesign. A focused edit may need a single sentence.

```text
Task and hierarchy — Who comes here, what do they need, and what leads?
Direction and tokens — Which direction (by name), accent option, font and radius system serve the task?
Hero and signature — Which composition (H1–H6, D1–D5, M1–M3) and which one detail belongs to this product?
Composition — How do groups, density, and layout adapt to the available space?
Behavior and stack — Which components and states matter? What does motion clarify?
References, when used — Which source led to each change, and how will you check it?
```

Example for a film review workspace ([demo](./examples/review-desk.html)):

- **Task and hierarchy.** Reviewers watch one cut, inspect time-coded notes, resolve them, and decide whether the cut is ready. The footage gets the widest column and the decision stays pinned in the top bar.
- **Direction and tokens.** Screening-room dark (`#0A0B0E` canvas, `#111318` panels), readable ink, tabular mono timecodes, and one amber accent reserved for the playhead, timeline pins, and open notes.
- **Composition.** Full-height split: `1fr` footage + filmstrip timeline + 3 cut versions beside a `400px` notes rail. Below `1000px`, notes stack cleanly beneath the cuts.
- **Behavior and stack.** Native `<video>` + `<input type="range">` scrubber + frame-strip timeline with clickable avatar pins. Check that every pin seeks, approval unlocks only when open notes reach zero, and each cut keeps its own draft and decision.

## Quality checks

- **First view.** The main action or information is easy to find at the target size. A work app can start with its queue or media, while a landing page can use imagery to make its offer clear.
- **Visual hierarchy.** Give the primary action, selection, and status distinguishable treatments. Read text and controls against their actual backgrounds. Use [color](./skills/craft-color/SKILL.md) and [accessibility](./skills/craft-accessibility-writing/SKILL.md) guidance.
- **Product detail.** Use the product’s vocabulary, realistic units, and a control that fits the task. For example, show available times and capacity together in a booking flow, or let reviewers seek by a note’s timecode.
- **Working states.** Try every changed control in the actual flow. Check reachable loading, empty, error, disabled, and success states. Exercise a recovery path, such as a full date with another day available.
- **Responsive and accessible.** On the web, inspect a wide view around `1280–1440px` and a narrow view around `390px` unless the product targets other sizes. Check keyboard focus, touch, long labels, and motion preferences where applicable. Make sure required content remains readable and operable.
- **Looks designed, not default.** The direction is named in the lock, the [polish](./skills/craft-polish/SKILL.md) screenshot test passes, key numbers are big with small units, cards have one job each, and the result would not be mistaken for the previous project. Finished work is shown in [devices](./references/device-mockups.md) when presented.
- **Evidence.** Verify the decision that each reference informed, such as finding a filter, reading a selected time, or keeping a heading legible over media. Treat a static audit as a code signal. Name any behavior that could not be exercised.

## Minimal, clear, modern

- Give each view a clear priority. A reading tool may lead with text, a queue with the next item, and a booking screen with available times.
- Use spacing and typography to group content. Put a surface, border, or shadow where it conveys a boundary, state, or elevation. Choose density for the job and device.
- Reserve emphasis for action, meaning, or identity. Functional states can use additional color with labels or icons. Keep contrast in every state and theme.
- Write with the product’s vocabulary. Include realistic units and formats. Treat demo content as fictional, and keep real claims grounded in supplied evidence.
- Add a distinctive detail when it helps people recognize the product or understand a state. Motion should explain a change, respond to a gesture, or confirm an action. Use [motion guidance](./skills/craft-motion/SKILL.md) for timings and reduced-motion behavior.

## References

| Task | Read |
| :--- | :--- |
| Turn a vague brief into choices | [Read the brief](./skills/read-the-brief/SKILL.md) |
| Find and apply Dribbble references | [Reference research](./skills/reference-research/SKILL.md), [reference study](./references/reference-analysis.md) |
| Choose the look | [Visual directions](./skills/visual-directions/SKILL.md), [direction library](./references/direction-library.md), [gallery](./examples/directions.html), [design recipes](./skills/design-recipes/SKILL.md), [craft patterns](./skills/craft-patterns/SKILL.md) |
| Start from finished parts | [UI kit](./templates/ui-kit/README.md) ([live demo](./templates/ui-kit/index.html)), [compositions](./references/compositions.md), tokens for [Tailwind](./tokens/tailwind.css) and [shadcn/ui](./tokens/shadcn.css) |
| Use current platform features | [Modern web](./references/modern-web.md): view transitions, scroll-driven animation, container queries, anchor positioning, OKLCH |
| Make it look finished | [Polish](./skills/craft-polish/SKILL.md): type scale, card anatomy, components, depth, compositions, smooth motion, screenshot test; [device mockups](./references/device-mockups.md) for presenting |
| Judge whether it is good enough | [Critique](./references/critique.md): measure the rendered page, anchored ten-point scores, caps from measurements, fix and re-measure |
| Choose components, styling, or libraries | [Implementation and stacks](./references/implementation.md) |
| Build a 3D or immersive site with three.js | [3D on the web](./skills/craft-3d-web/SKILL.md), [three.js in React recipes](./references/threejs-react.md), [starter project](./templates/react-three-starter/) |
| Build real-time raw WebGL2 / GLSL shaders | [WebGL2 shader craft](./skills/craft-webgl/SKILL.md), [GLSL ES 3.00 shader recipes](./references/webgl-shaders.md) |
| Refine visual details | [Typography](./skills/craft-typography/SKILL.md), [layout](./skills/craft-layout/SKILL.md), [color](./skills/craft-color/SKILL.md), [surfaces](./skills/craft-surfaces/SKILL.md), [spatial UI](./skills/craft-spatial-3d/SKILL.md) |
| Check interaction and writing | [Accessibility and UI copy](./skills/craft-accessibility-writing/SKILL.md), [motion](./skills/craft-motion/SKILL.md), [design review](./skills/design-review/SKILL.md), [stress test](./skills/stress-test/SKILL.md) |
| Explore or explain directions | [Design variants](./skills/design-variants/SKILL.md), [explain craft](./skills/explain-craft/SKILL.md), [Apple principles](./skills/apple-principles/SKILL.md), [common template pitfalls](./skills/anti-ai-slop/SKILL.md) |

Use the [working examples](./examples/README.md) to study implementation choices. Draw on design references for principles and create original content and layouts.

## Tools you can run

| Command | What it gives you |
| :--- | :--- |
| `python3 scripts/new_page.py <dir> --direction <id> --layout <split\|bento\|stage\|mosaic\|dashboard> [--react]` | A finished starting page (or `App.tsx`) on the [UI kit](./templates/ui-kit/README.md) in any of the ten directions |
| `node scripts/audit_page.mjs <url-or-file> [dir] [--baseline dir/audit.json]` | Renders the page at desktop and phone sizes. Measures contrast against what is really behind the text, focus, tap targets, overflow, text spilling out of cards, the type scale, accents, template tells, motion hygiene and console errors. Writes a scored report and annotated screenshots ([critique](./references/critique.md)). |
| `scripts/screenshot.sh <url> [dir]` | Desktop 1440 and phone 390 screenshots only (`STILL=1` for final states) |
| `python3 scripts/export_tokens.py` | The directions as [design tokens](./tokens/directions.json), [Tailwind v4](./tokens/tailwind.css) and [shadcn/ui](./tokens/shadcn.css) variables |
| `python3 scripts/audit_design_craft.py <path> --strict` | A static check of source files for common template patterns |

In Claude Code the plugin also adds `/ui-design:build`, `/ui-design:critique`, `/ui-design:directions` and a `design-critic` agent. Prefer platform features from [modern web](./references/modern-web.md) (view transitions, scroll-driven animation, container queries, `@starting-style`, OKLCH) before adding libraries.

## Optional static audit

```bash
python3 scripts/audit_design_craft.py <changed-file-or-directory> --strict
```

Use the auditor when it supports the changed files. Findings are signals to inspect. Verify the main flow in a rendered view where possible. A passing static score cannot verify contrast or keyboard behaviour; the rendered audit can, and neither verifies usability on its own.
