# Reference conditions and modeling brief

## Input roles

| Reference | What to read from it | Registration checks |
|---|---|---|
| Source concept (usually first) | Expression or design intent, visible overlaps, material transitions and apparent depth | Record the visible sides and approximate camera angle. Track how features cover one another. |
| Front | Width, stance, landmarks, left/right spacing and asymmetric attachments | Set the centerline and ground line. Note any yaw or crop. |
| Side | Fore-aft proportions, protrusions, clearances and depth of layered forms | Identify the visible side and the direction the subject faces. Align repeated heights with the front. |
| Back | Rear volume, hidden construction, closures and the path of asymmetrical features | Reverse horizontal correspondence relative to the front. Use visible attachment points to trace each part. |

The front, side and back drawings are typically generated from the source concept. Use the concept for design intent and register the three elevations for measurements. Follow the supplied labels if the files appear in a different order.

Consistent pose, scale and coverage across the drawings make the registration stronger. Separate crops, scan margins and small differences in the drawings can be handled with per-view calibration. A known physical dimension sets the scale. Record a chosen working scale when the reference set supplies none.

The following prompt can be reused with any new subject.

```text
Use $blender-multiview-modeling to create an editable 3D model of the attached subject in Blender. Build the subject geometry from scratch unless I explicitly request an existing model or part.

Source concept image used to generate the three views = [file]
Front view = [file]
Side view = [file and facing direction, if known]
Back view = [file]
Known dimension or preferred working scale = [if available]

Use Blender via MCP if available, and launch Blender if needed.
1. Make calibrated enlargements of the face, when present, and every other detailed part. Generate one supplementary image per part and viewpoint with the original crop's framing. Save each crop registration, guide, overlay and difference image. Review each guide against its original crop before use. Retry a changed feature from the original crop. If the retry fails, proceed with the original crops alone.
2. Establish the rough shape, stance and negative spaces with additive and subtractive CSG primitives. Preserve the construction objects and work on a copy of the approved blockout.
3. Use the original enlarged crops to determine shape, silhouette, proportions and placement. Consult accepted generated close-ups only for fine surface detail supported by the originals. Build clean topology to AAA game asset standards. Fit connected, mostly quad cages to continuous anatomy and coarse cages to the support points and major folds of cloth. Route organic edge loops along local contours and anatomical landmarks in the supplied rest pose, allowing them to angle and curve freely. Inspect the editable cage in wireframe before subdividing with Multiresolution and sculpting from broad forms to fine features. For rigid pieces, keep overlapping plates separate, use Booleans for cutouts and bevels for rims, and control curved shells with support loops or creases when subdividing. Compare shape revisions in matched clay views, verify attachments in context and measure widths, depths and landmark errors in Blender units against the registered drawings.
4. Add textures and/or materials. Compare appearances under both clay and final lighting.

Revisit any earlier stage when a comparison reveals a mismatch. Repeat the measurement after correcting the geometry. Use a perspective render near the concept's viewing angle to compare expression, apparent depth and overlap. Check several additional oblique views to see how the forms hold up as the viewpoint changes.

Deliver the Blender model and matched gray clay, camera-space normals, wireframe, unlit base-color and PBR renders. Label the final render sheet with subject-only editable faces, evaluated faces and evaluated triangles.
```
