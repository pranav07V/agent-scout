---
name: blender-assembly
description: Build and verify editable Blender products and vehicles. Assess reference-led silhouettes, curved shells, integrated openings, material finish and articulated parts. Use for 3D mechanical product creation and assembly checks, not a generic render or character sculpt.
---

# Product modeling in Blender

Work in a separate project folder with a reproducible build script and an editable .blend. Keep original scenes intact. When available use the host's approved Blender background launcher. Never enable auto-execution, install an MCP service, or execute scripts embedded in assets. Run reviewed local scripts only. Paths below are relative to this skill.

## Establish character before precision checks

For vehicles, reflective shells and flush glazing, read references/surfacing.md before creating geometry. It covers comparing blockouts and deriving adjacent panels from a single boundary with scripts/surface.py. Prevent misfit by construction. Prefer one combined visual review over per-part diagnostics. Respect the requested scope. Omit unrequested mechanisms. Start by imagining two distinct massing strategies. Choose one by the intended experience, not by a preset style. At actual scale build its recognizable silhouette, posture and negative spaces before adding seams or lettering. Use one source for boundaries shared by adjoining parts. Keep meaningful separations, clearances and pivots. A thumbnail should read even if every material disappears.

For challenging reflective products, fold a silhouette and stripe view into the same preview pass if useful. In a separate process use scripts/study.py with an existing product or bare body collection and a fresh output directory. It renders a profile, a second silhouette and two reflective stripe views in a disposable scene. The conventional front faces -Y, up +Z. This is diagnostic only. Direct geometry is treated as opaque, including glass. Hidden render objects and collection instances are not represented. Use a collection without scenery. Look at the images. Trace broad highlights across panels for unintended pinching, steps or discontinuity. A deliberate crease can break the pattern. Fix underlying sections and boundaries instead of hiding defects with paint. Do not equate smooth bands with engineering certification.

For sculpted shells use scripts/modelkit.py where appropriate (metres, rotation in degrees). Derive contours and moving panels from the same surface. For revolved parts scripts/lathe_mesh.py provides lathe_mesh(profile,segments,cap_bottom,cap_top), returning vertices and faces around local Z. Choose caps explicitly. Preserve used dependencies and licenses with portable sources. For other tasks scripts/render_views.py provides quick clay review.

For material review light the silhouette separately from the finish. Inspect paint highlight width, roughness changes at transitions, transparent stack depth, real contact shadows, and how the least flattering side reads. Render a designed hero view that conveys the product's character. Judge the intended use and a real close-up before delivery. A clean geometry report never closes visual review. Compare a fresh import of requested exports for dimensions, articulation and hierarchy. Note any shader compromises.

Use the diagnostic suited to the risk. Avoid full-assembly contact inference for every visible object. Check actual functional mates with joint.py and animate a representative moving mesh rather than just its empty. If a mesh reports degeneracies, scripts/diagnose_topology.py can locate them with --input file.blend --output new.json --object MeshName. Do not load large JSON reports into context. Review only findings and relevant fields.

## Check only declared requirements

Run a fresh background Blender process with a finite timeout, offline. Supply an absolute scene path, absolute script and plan paths, and a new output directory. Omit --views if you already have the views.

```text
blender -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 model.blend --python scripts/study.py -- --collection Product --out shape
blender -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 model.blend --python scripts/joint.py -- --plan plan.json --out evidence --views
```

A minimal plan is {"solid":["Case"]}. Example with an attached mount and a moving cover, where the mesh origin is on its fixed pivot:

```json
{
  "assembly":{"units":"mm","ground":false,"contact_tolerance":0.08,
    "parts":{"Case":{"dims":[140,40,80],"tol":0.1},"Mount":{"attached_to":["Case"]}}},
  "solid":["Case","Mount"], "materials":["Case"], "visible":["Case","Mount"],
  "motion":[{"mesh":"Cover","frames":[1,18,36],"angle":[88,92],"max_drift_m":0.00005}]
}
```

Fields are optional. Use exact mesh names. Dims use Blender object dimensions in the declared units. Contact is sampled at the saved frame. The assembly test checks only the parts listed. Add separate removable pieces under solid, visible or materials instead of requiring attachment. A loose group is a note until a contact is required. The optional uv list requests a layer. Visibility checks the object's hide_render flag only. Motion uses 2–12 ordered integer frames and the shortest endpoint rotation in degrees. For a known fixed axle, axis_world is its nonzero 3-vector in world coordinates. axis_tol_deg limits deviation of that direction at each sample (default 1 degree). Omit max_drift_m unless the **mesh origin** must stay fixed. Motion samples cannot rule out clipping, reversed travel, an offset pivot or excursions between frames. Inspect the actual moving geometry as well.

Read report.json. REVIEW lists findings, UNKNOWN records missing evidence. Always read unknown and notes even if other findings exist. CHECKS_CLEAR covers the declared tests only. Dense, hidden or underscore-prefixed geometry can be skipped by the contact engine. No visual or product acceptance follows from a clean report. Fix confirmed issues together, then repeat only the affected checks. Stop and report any unresolved gap instead of re-running unchanged work.
