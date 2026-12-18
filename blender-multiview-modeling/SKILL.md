---
name: blender-multiview-modeling
description: Reconstruct an editable static character, creature, or object in Blender from a concept image and its derived front, side, and back views. Use paired modeling and critique workers to fit the anatomy, assembly, and individual parts, then deliver five registered render passes with verified polygon counts.
---

# Model from multiple views in Blender

Default to `xhigh` reasoning effort for this workflow unless the user specifies another level. For any subagents already required by the workflow, including nested workers, pass the selected `reasoning_effort` at launch when supported. Otherwise inherit the parent setting.

## Coordinate the reconstruction

For a new reconstruction, build all subject geometry from scratch using the supplied images. Start the blockout with fresh Blender primitives and construct each part for this subject. Use an existing model, base mesh or premade part only when the user explicitly asks to use it. Workers can build on blockouts and parts created during this reconstruction.

The invoking agent spawns one **coordinator subagent** and gives it the user's brief, source paths and working directory. For a full reconstruction the coordinator dispatches four distinct worker subagents, one for each role below. Give each worker the skill path, its role and the files for its assignment. An agent already assigned a role starts with that assignment.

| Pair | Modeling worker | Independent critic |
|---|---|---|
| Anatomy and assembly | `anatomy_assembly` registers the views, builds the structural blockout, integrates the parts and owns the assembly `.blend`, materials and final renders. | `assembly_critic` checks proportions, stance, connections and occlusion on the whole subject, then verifies the delivery renders and counts. |
| Part reconstruction | `parts_reconstructor` makes calibrated crops and supplementary close-ups, then builds editable parts in a separate working file at assembly scale. | `parts_critic` checks each generated guide against its original crop and each reconstructed part against the registered crops and attachment landmarks. |

The coordinator passes saved revisions between workers and schedules ready assignments as agent slots permit. If only the invoking agent can launch workers, it launches them on the coordinator's behalf and relays their results. For a render-only follow-up, the coordinator sends the saved model directly to the anatomy and assembly pair for the final passes.

For each review, identify the candidate by file revision and part or collection. The critic inspects that revision read-only and compares it directly with the references. Return **accept** for a fit supported by the evidence, **revise** with the view, discrepancy and check to repeat, or **needs evidence** when a required artifact is missing. Identify inferred details in hidden areas.

For a measurement, name the landmark precisely and share its pixel coordinates or the sampled row or column in the registered view. Record the target, measured value, signed error (model minus reference) and tolerance in Blender units (BU). Set tolerance from the original resolution, feature size and agreement between views. The coordinator sends each correction to the responsible modeling worker, then returns the new revision to its critic to repeat the same check. Keep both readings. For a missing artifact, retrieve it or report which check remains open.

## Register the references

Follow the user's view labels. The source concept image, usually supplied first, is the design from which the front, side and back views were generated. Identify it by its role even if the files are reordered. Use it to read the subject's identity, expression, materials and overlapping forms. Register the front, side and back views for dimensions and landmark positions. If a generated view changes a distinctive feature, use the concept to identify the intended form and the consistent elevations to size and place it.

Check that the pose, outfit and attachments correspond across the drawings. Record the baseline, centerline, crop, foreshortening, asymmetry and which way the profile faces. Rear views reverse left and right on screen. With missing views, use the supported measurements and identify inferred depths or hidden surfaces. Ask only when missing information would materially change the model.

Set a common up axis and forward direction. Calibrate each elevation against the same physical dimension or repeated landmarks. If no real dimension is given, record a working height in BU. Lock each orthographic camera's transform, scale and render aspect. Share the registered views, pixels per BU, and which view controls each disputed feature via the coordinator. The modeling brief includes a reusable prompt and describes the four input views. [Reference conditions and modeling brief](references/modeling-brief.md)

## Strict close-up fidelity requirements

**The original enlarged crops control shape, silhouette, proportions, landmark placement and measurements throughout modeling and review.** Use the registered views together to resolve depth. An accepted generated close-up may clarify fine surface detail supported by the originals. It can never override the supplied references or serve as a measurement source.

Generate a separate image for each part and viewpoint being studied. Preserve the controlling crop's exact aspect ratio, framing, viewpoint and orientation. Keep visible contours, feature counts, relative positions, overlaps and asymmetries intact. Do not redesign, simplify, embellish, symmetrize or rearrange observed features.

Before using a guide, follow the [close-up review procedure](references/detail-crops.md#review-each-generated-close-up). Save a registered overlay and difference image for each attempt. Reject and regenerate any guide that changes an observed feature. If the retry still fails, continue from the original crops alone. Record the decision for each part and view.

## Build clean topology and natural edge flow

**The finished editable mesh must have the clean topology and deliberate edge flow expected of a AAA game asset.** Use well-proportioned faces and smooth changes in density. Add loops where they support the silhouette, curvature, creases or articulation. Remove redundant loops, sliver faces, duplicate geometry and unintended gaps.

On organic objects and parts, follow the natural contours, anatomical landmarks and bend lines of the form. **Align edges with world axes or the orthographic grid only where that alignment follows the form.** Preserve the rest pose shown in the references. In an A-pose, run edge rows along the sloping upper arm and wrap loops around it. Even in a T-pose, curve loops over the deltoid and into the armpit as the arm joins the torso. On a curved tail, orient each cross-sectional loop roughly perpendicular to the local centerline.

Place loops on either side of major joint creases. Where the flow needs to change direction or density, place poles in flatter, low-strain areas away from folds and silhouette breaks. Check the cage before subdivision so smoothing cannot hide poor routing.

## Model and review in four stages

1. **Prepare the detail references.** Using the registered views, the coordinator and modeling workers identify every distinct face and the parts that define identity, silhouette or articulation. The parts reconstructor crops each part with its adjoining forms, records the source rectangles, enlargement factors and pixels per BU, and uses the crops and source concept to generate supplementary close-ups. Frame each face closely enough to read the expression. Save each guide beside its controlling crop for the parts critic to review under the fidelity requirements above. [Detail-reference procedure](references/detail-crops.md)

2. **Fit the structural blockout.** While the parts pair prepares guides, the anatomy and assembly worker uses positive CSG primitives and cutouts in a dedicated Blender scene to establish mass, stance, negative space and overlap depth. Preserve the construction objects. Use Blender MCP, launching Blender if needed, or an isolated background process. The assembly critic checks widths, depths, silhouette and landmark positions through the locked cameras. Compare expression and overlaps in a perspective render near the concept's viewing angle and inspect additional oblique views, including a reverse angle when rear detail matters. The coordinator passes the accepted blockout revision, world transforms and attachment landmarks to the parts reconstructor. [Measurement procedure](references/measurement-and-renders.md) and [worked comparison](references/prism-warden.md)

3. **Reconstruct and assemble the parts.** Starting from a copy of the accepted CSG blockout, the parts reconstructor fits each surface to the original enlarged crops and recorded attachment landmarks. Consult accepted guides only for supported fine detail after the shape fits.

   - **Continuous anatomy.** Fit a connected, low-resolution, mostly quad control cage across CSG masses that form one continuous surface. Clean up irregular Boolean junctions on the working copy or rebuild the cage over them. On a face, route loops around the lids and mouth and fit the socket, brow, muzzle or nose projection and jaw. On a wing, follow the wrist, finger joints and membrane insertions. Subdivide the cage with Blender's Multiresolution modifier using Catmull–Clark. Sculpt broad planes at low levels, then refine features such as lid rims and lip creases at higher levels.
   - **Draped cloth.** Fit a coarse cage to the supports and contact points. Place the major folds and their lines of convergence in the cage, then sculpt their depth and taper with Multiresolution. For a cowl, use the neckline and shoulder contacts to locate any gathering visible beneath the throat.
   - **Rigid pieces.** Keep overlapping armor plates and buckles separately editable. Use Booleans for openings and bevels for rims. Where a curved shell needs a Subdivision Surface modifier, use support loops or edge creases to hold its profile.

   Preserve editability with a named object, collection or selectable mesh region for a continuous surface. Submit the part revision, its placement, a clay close-up matching the original crop, an in-context view and a visible landmark spacing or section in BU. For a shape revision, give the parts critic before-and-after clay renders with the same cameras, framing and lighting. Use front and three-quarter views when they expose the feature.

   The parts critic inspects the editable cage in wireframe from multiple angles. Trace loops across joints and transitions. Request revision where a grid cuts across the anatomy, spacing changes abruptly or poles cause pinching, even when the smooth render looks correct.

   Compare the evaluated shape and silhouette with the original registered crops. Check organic transitions for pinching, cloth folds for direction, depth and contact, and rigid pieces for rim definition and separation as applicable. Independently measure the attachment or feature against its registered crop. On a revision, repeat the same measurement.

   The anatomy and assembly worker integrates each accepted part at its recorded placement. The assembly critic examines the assembled silhouette, seams, contact and occlusion in profile, from the concept's approximate angle and from additional oblique views. Route local shape corrections to the parts reconstructor and placement or supporting-mass corrections to the assembly worker. If either edit changes a shared attachment, send the affected revisions to both critics. Revisit a crop or the blockout when it is the source of a mismatch.

4. **Finish the materials.** After the parts fit, the anatomy and assembly worker uses geometry for silhouette breaks and overlapping forms, and pigment, roughness, metallic response and relief for surface detail. The assembly critic compares neutral clay and final lighting against the references. Route a form discrepancy back to the worker who owns the geometry and recheck it before the final render.

## Verify and deliver

The anatomy and assembly worker reopens the saved model and verifies geometry, materials, cameras and external dependencies. Use one saved perspective camera, pose, frame, crop and resolution for **gray clay, camera-space normals, visible polygon wireframe, unlit base color, and PBR**. Supply the clean individual images and a labeled comparison sheet. Use transparent backgrounds unless the brief calls for another treatment. Include registered front, side and back comparisons for a full reconstruction wherever the corresponding drawings are available.

Count **editable mesh faces**, **evaluated faces** and **evaluated triangles** in the saved subject collection at the stated frame or level of detail. For parts using Subdivision Surface or Multiresolution, match the evaluated level used for counting to the level shown in the renders. Include rendered curve geometry where appropriate. Exclude the stage, lights, cameras, reference planes and hidden blockout. Label the counts on the sheet and identify any pass displaying a different mesh. Keep the numerical normal and base-color pixels clean. [Rendering and counting commands](references/measurement-and-renders.md)

The assembly critic verifies the counts against the saved file and inspects the passes at full size and sheet size for aligned silhouettes, readable topology, correct channel conventions and faithful unlit color. For a full reconstruction, the coordinator confirms that the saved assembly contains the part revisions accepted by the parts critic. For either workflow, match the assembly critic's decision to the delivery revision and return the artifact paths, review outcomes and any unresolved deviations or evidence gaps to the invoking agent.
