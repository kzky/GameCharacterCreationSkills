---
name: blender-retopology
description: Build editable Blender level-of-detail (LOD) meshes under configurable face limits for an existing character, creature, prop or named part. Include full UV unwrapping and texture baking by default. Also verify supplied cages against the source using independent surface and edge-loop checks.
---


# Retopologize an existing Blender model

Default to `xhigh` reasoning effort for this workflow unless the user specifies another level. For any subagents already required by the workflow, including nested workers, pass the selected `reasoning_effort` at launch when supported. Otherwise inherit the parent setting.

Use **$blender-multiview-modeling** for camera registration, silhouette measurements, geometry counts and rendering. If installed under its newer name **$blender-multiview-sculpting**, use that companion's equivalent tools. Read the selected companion's `SKILL.md` and `references/measurement-and-renders.md` relative to its folder. Use the retopology team below for the entire job.

## Choose the texture workflow

For every new build, default to `texture_workflow=full`, including single levels and named parts. Apply the mode only within the requested scope. Accept the option or equivalent plain language. For verification only, inspect the supplied assets read-only and skip all UV edits and baking.

| Mode | Behavior |
|---|---|
| `full` (default) | Run **$blender-uv-unwrapping** then **$blender-texture-baking** for every approved LOD before rigging. Include all in-scope surfaces even when no geometry needed texture replacement. |
| `selective` | “Bake only to reduce geometry.” Use the two skills only where textures replace geometry to meet the face budget. |
| `none` | “Geometry only.” Preserve existing UVs and textures through retopology. Skip new unwraps, texture generation and baking. |

The coordinator includes the chosen mode in the brief. When either companion is needed, read and follow its installed `SKILL.md` and relevant references. The user need only invoke this skill. Report any blocked stage and affected levels rather than silently reducing the mode.

## Choose LOD face limits

For a build, default to `face_limits=[100000, 50000, 25000]`. Produce three separately usable models, **LOD0 ≤ 100K**, **LOD1 ≤ 50K** and **LOD2 ≤ 25K**. Accept a replacement list, a single limit or plain language such as “60K and 15K” or “one mesh under 40K”. A single budget produces one model. A range requests one model within the range unless the user asks for multiple levels. Respect explicit lower bounds and strict inequalities. K means 1,000. Sort distinct positive limits largest first. For verification only, inspect the supplied levels and apply only requested limits.

Use **evaluated faces** of the entire in-scope subject at delivery settings for each inclusive cap. This includes mirrored copies, rendered curves, instances, thickness, bevels and subdivision. Honor a different explicit metric such as editable mesh faces or triangles. Report all three separately. Never hide visible geometry or lower only viewport settings to pass.

1. Register one dense source and lock its frame, camera gates, transforms and pose for every level. Reuse accepted guides for consistent flow. Fit each level to that original, even when reusing a reviewed cage as a starting point. Review each LOD independently.
2. Split each budget between anatomy and parts with a margin for generated geometry. Count early. Preserve silhouette, contacts, articulation and facial loops. At lower budgets reduce interior rows and simplify profiles. In `full` or `selective` mode, bake small relief or pigment to packed maps where helpful. Record merged, baked, retained or omitted parts and validate their appearance. Avoid padding a simple subject to reach a ceiling.
3. Save a separate `<subject>-LOD<index>-<limit>.blend` per level unless requested otherwise. For a combined file isolate each level for viewing, rendering and counting. Compare adjacent levels from matched cameras for shifts in shape, material or pose. Reopen and run the checks below for **each** saved level. Use [the budget checker](references/verification.md#check-lod-limits) with the companion's count reports. If over budget, revise and remeasure. Report unresolved conflicts without marking a failing level accepted.
4. Return each model and a table of caps, actual counts, fit, texture mode and review results. Distinguish any reused or identical levels and explain when further reduction would break a required feature.

## Complete UVs and texture detail

Preserve working maps, active render UVs, intentional repeats and useful material constants in every mode. Keep the dense reference, part correspondence, registered pose and frame available. In `none` mode continue directly to geometry verification.

During simplification, the parts worker can use both skills to replace detail on affected regions. Compare silhouettes and grazing-angle highlights against the source and neighboring levels. In `selective` mode verify those replacements and stop texture work there.

In `full` mode, the assembly worker completes the following steps on each level after geometry review.

1. Use **$blender-uv-unwrapping** to audit the entire requested model or part. Reuse valid mappings, unwrap missing regions and resolve conflicts on the evaluated surfaces. Verify the layouts and checker views.
2. Lock evaluated geometry, triangulation and shading normals. Use **$blender-texture-baking** to bake remaining detail, bind maps and pack the images. Reuse compatible textures across levels, including earlier detail replacements. Verify tangent normals per target. If all resources already work, document their verification and reuse.
3. Reopen the textured copy. Check actual coverage on thin details, matched full and close-up views, and transitions between levels. Recount geometry after any modifier changes. Rebuild affected maps and repeat checks if geometry, shading or UVs change.

Keep the registered live pre-atlas mesh alongside the evaluated UV report. When generated surfaces require unique UVs, the UV skill can realize only the conflicting static stacks on a delivery copy. Prefer seam or UV smoothing corrections for Multires. Record both editable and evaluated counts, verify group weights and shading against the approved level, and test small trim for texel coverage.

## Coordinate the retopology

The invoking agent spawns one **coordinator subagent** and gives it the brief, input paths and working directory. The coordinator assigns **four distinct worker subagents** to the roles below. If only the invoking agent can spawn workers, it launches them on the coordinator’s behalf and relays their results. Schedule work as slots become available. An agent that already has a role begins that assignment.

| Pair | Modeling worker | Independent critic |
|---|---|---|
| Anatomy and parts assembly | `anatomy_assembly` registers the source, fits the continuous body or structural base cage where in scope, defines attachment boundaries and integrates accepted parts. It owns the assembly `.blend`. | `assembly_critic` checks the base and assembled model against the source for proportions, pose, silhouette, attachments, clearance and the overall face budget. It verifies the saved delivery. |
| Part retopology | `parts_retopology` prepares wireframe proposals when enabled and builds the detailed cages in a separate working `.blend` at assembly scale. It owns topology and attributes within each assigned part or mesh region. | `parts_critic` compares proposals and cages with the corresponding source regions, independently measures surface fit, and tests edge flow, editability and attribute transfer. |

The coordinator gives each worker the skill path, assigned objects or regions, source revision and frame, and the relevant file paths. For a named-part request, limit edits to the selection and use its surroundings to check placement and contact. For verification only, keep both supplied models read-only. The modeling workers identify corresponding parts and prepare registered views from the supplied files. Send those files directly to both critics for the checks under **Verify and deliver**.

For each review, the critic opens the identified revision read-only and uses a disposable copy for edit tests. Return **accept**, **revise** or **needs evidence** with the revision, part or region, and the view, measurement or Blender operation supporting the decision. For **revise**, identify the discrepancy and the check to repeat. For **needs evidence**, name the missing artifact or measurement. On a build, the coordinator sends the owning worker’s correction or evidence back to the same critic. On a verification-only request, report the findings directly.

## Set the scope and baseline

The anatomy and assembly worker establishes the common baseline. The coordinator shares it with both pairs.

1. Copy the specified `.blend` to a new path before editing. Reopen the copy in a dedicated Blender session. Check relative textures, linked libraries and caches if the copy moves to a different directory.
2. Make a source-to-cage inventory at the chosen frame. Record subject collections, component names, transforms, shared mesh data, modifiers, materials, UVs, color attributes, vertex groups and shape keys. Identify renderable curves, procedural instances, hidden construction meshes and the stage. For a whole character, include the face, body, appendages, wardrobe and small fittings wherever present. A named selection sets a narrower scope. “Every mesh in the file” also includes auxiliary meshes. Track their results separately from subject counts. Retain live curves and instances when their native controls matter, or convert them on the copy when the brief calls for editable polygon cages.
3. Reuse the registered cameras and supplied views. With only a Blender file, use its evaluated source as the measurement reference. Capture matched front, side, back and oblique views as appropriate to the subject. Record model size in Blender units (BU), frame, modifier levels, section locations and a tolerance based on image scale and the thinnest feature that matters. Honor any requested face budget.
4. Assign each editable region to one modeling worker. For adjoining regions of one continuous mesh, agree on the boundary loop, vertex count, order and positions in a common coordinate system before editing. For separate pieces, record the attachment landmarks, object transforms and intended clearance or contact. Share the baseline as soon as these are fixed so local cage work can proceed while the assembly critic reviews the base.

## Choose whether to use a wireframe reference prior

`reference_prior` defaults to `true` when building a cage. Accept either the boolean option or a plain-language choice. With `reference_prior=false` or “without a reference prior,” go straight from the baseline to building the cage from the sculpt. Skip guide generation and the use of existing wireframe proposals. Both modes use the same surface and editing checks.

With `reference_prior=true`, the parts retopology worker prepares the guides and the parts critic reviews them before they are used to build the corresponding cage.

1. Frame the evaluated sculpt or selected part in four registered orthographic views (front, right, back and left). Use the same frame, orthographic scale and image dimensions across views. Reuse supplied wireframe proposals that match the sculpt and framing unless the user requests fresh guides. For each view that needs a proposal, render a clean camera-space normal PNG from Blender using the companion’s normal pass, or reuse a matching normal render.
2. For each view needing a guide, inspect its normal render and use **$imagegen** to edit that image in a separate call. Ask for a neutral shaded surface with legible, predominantly quad wireframe lines. Preserve the projection, silhouette, pose, crop, visible overlaps and background. Show plausible loops around joints and openings, support edges around rims and seams, and broader quads on flatter surfaces. Match the requested face budget when choosing the apparent density.
3. Give each proposal and its matching normal render to the parts critic to check silhouette and landmark drift. Regenerate a drifting view from its normal render and resubmit it. Save accepted proposals with view-specific names such as `Front - Proposed wireframe.png`. Use them to plan edge flow across views. Resolve conflicting lines and hidden surfaces against the sculpt. Label generated images as proposals and render the final editable wireframe from the actual Blender cage.

## Build the base and part cages

Fit each part locally. Use quad bands where a continuous editing loop serves the form. Place poles or triangle transitions on quieter surfaces. Simplify broad areas until the next reduction breaks a useful loop, moves a silhouette or exceeds the tolerance. An automatic remesh can start a region. Check its edge flow on the resulting mesh.

| Region | Editing structure and fit check |
|---|---|
| Face, when present | Close bands around each visible eye opening and along the lip border. Follow the brow, nose, cheek and chin planes. Check pupil seating, mouth depth, tooth clearance and the thickness of each lid in profile. |
| Body and appendages | Run rings around joints, digits and tapered tails. Place extra rows where a joint turns or the tail curls. Inspect the spaces between fingers, limbs and nearby ornaments. |
| Plates, straps, cloth and hard surfaces | Follow rim, bevel, seam and fold directions. Hold corners and holes with local support. Retain the independent layers and check thickness, strap clearance and contact in oblique views. |

Limit projection to the corresponding part and side of a thin fold. A closest-point fit across nearby surfaces can move a lip into its lining or snap a strap to the body. Preserve material assignments, corner UV seams, pigment, normals and other attributes that drive appearance. Preserve vertex correspondence for required shape keys, or transfer and validate those keys when that work is in scope. Verify weights and the evaluated pose when an armature is present. Record the disposition of every in-scope part, including any whose existing topology was retained for a specific reason.

## Assemble the reviewed cages

1. The parts worker submits each candidate through the coordinator with its saved revision, source-to-cage mapping, attachment or boundary group, and corresponding source and cage views. The parts critic runs the local checks below against that revision. Pass accepted revisions to the anatomy and assembly worker.
2. Have the assembly critic review any new base cage before integration. In the assembly file, integrate each accepted part at its registered transform. Join and weld matching boundaries where the source surface is continuous. Preserve separate objects and their intended contact where the source has layers or fittings. Record which part revisions went into the saved assembly.
3. The assembly critic inspects that assembly against the source from the registered and oblique views. Route local cage defects to `parts_retopology` and base-cage, placement or integration defects to `anatomy_assembly`. If integration or a later fix changes a reviewed loop, shared boundary or attachment, have both critics recheck the affected regions on the same assembled revision.

## Verify and deliver

The parts critic runs the per-part distance, mesh, attribute and editing checks. The assembly critic runs the whole-subject distance, silhouette, section and contact checks, inspects the integrated base cage, and verifies the delivery counts and requested passes. Give each critic the source and the candidate files so it can reproduce the checks independently.

- Measure the two evaluated surfaces **in both directions in world space**. Report per-part and area-weighted whole-subject 95th-percentile and sampled maximum distances in BU, with the model size and sample count. Probe narrow rims, nostrils, teeth, hems or engravings separately when necessary. Run the [surface and editing checks](references/verification.md).
- Use the companion’s silhouette overlays and fixed-section measurements for all available elevations. Inspect a perspective view near the original and several oblique angles. Recheck any corrected feature from the same cameras with the same samples and sections. Record the residual and any unresolved fit issue.
- Inspect loose geometry, winding, degenerate faces, branched or unexpected boundaries, and self-intersections. Distinguish a fold cutting through itself from deliberate contact between separate pieces. On disposable copies, exercise Blender’s **loop select, ring select and one loop cut** on representative control bands, including both eyelids and the lip when present. Verify that the inserted row closes around the intended feature. Name reusable control bands with vertex groups.
- Reopen the delivered file. Reconcile the inventory, geometry, attributes, materials, modifiers and resource paths. Use the companion’s counter on source and cage to report editable mesh faces, evaluated faces, and evaluated triangles for the same subject and frame. Report auxiliary counts separately. For render deliverables, use the [matched-pass workflow](references/verification.md#render-and-count) for gray, camera-space normals, editable cage wireframe, base color and PBR. Label the counts and the topology shown on the comparison sheet.

For each build the assembly critic verifies the chosen texture mode on the exact saved level. In `full` mode include the textured Blender file, UV layouts, maps, matched previews and a record of reused and baked regions. In `selective` mode report the replacements and their checks. Flag unresolved UV conflicts, missing resources or incomplete coverage in the required scope.

The coordinator matches the parts critic’s decisions to the integrated part revisions and the assembly critic’s decision to the exact delivery file. Return the artifact paths, both review outcomes and any open findings to the invoking agent. Accept a build only when both critics have accepted their respective geometry and the required texture checks have passed.
