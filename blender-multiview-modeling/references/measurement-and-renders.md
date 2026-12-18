# Measuring and rendering a reconstruction

## Register first

Pick a ground line, longitudinal centerline and repeated landmarks. For each registered elevation, compute pixels per BU as a known pixel separation divided by the corresponding distance in BU. Record camera direction, pixel origin, scale and render gate. In a front view with the centerline at `u0` and the floor at `v0`, a pixel `(u, v)` maps to `x = (u − u0)/scale` and `z = (v0 − v)/scale`. Use the fore-aft axis for a true side view. Choose its sign from the actual facing direction.

Render at the registered aspect ratio. If sampling a smaller render, resample the entire camera frame to the reference raster. Preserve the fixed placement and scale during every comparison. If the drawing has visible perspective, mark its resulting dimensions as estimates.

Prepare a clean binary reference mask with a white subject and black background. Inspect holes between limbs and pale edges on white backgrounds. Render the matching subject with transparent film. Both rasters must have the same framing and dimensions. At one or more reproducible rows or columns, measure the outer extent of the intended feature. Limit the scan to a local window if a tail or neighboring limb would otherwise enter the measurement. For internal points such as pupils and buckles, register explicit landmarks and compare their positions or pairwise spacing directly.

The [silhouette helper](../scripts/compare_silhouettes.py) reports mask intersection-over-union and signed section errors in BU. Make a section file such as the following, using coordinates read from the current registered drawing.

```json
[
  {"name": "Left and right bracers", "axis": "x", "at": 602},
  {"name": "Local feature height", "axis": "y", "at": 572, "span": [0, 310]}
]
```

`axis: x` measures horizontally at a fixed image row. `axis: y` measures vertically at a fixed column. Optional `span` gives the inclusive start and exclusive stop along the measurement direction. The sampled band spans the central scanline and its two neighbors. A missing crossing receives a null measurement.

```sh
python scripts/compare_silhouettes.py --reference-mask front-mask.png --render front-rgba.png --pixels-per-unit 146.4 --sections front-sections.json --output front-fit.json --overlay front-fit.png
```

Run this for each supplied elevation. The overlay marks shared area in gray, reference-only area in amber and model-only area in teal. Save an iteration’s measurements before adjusting geometry. Keep the scale and section definition when measuring the correction. Check several oblique cameras after fitting a silhouette. This exposes issues such as a strap floating off the flank or a pauldron cutting through the arm.

## Five registered passes

Work from the saved model. Use Blender’s active camera or supply one by name. Keep all five passes at the same frame and level of detail. Turn off depth of field and motion blur for this comparison.

| Pass | Contents |
|---|---|
| Gray clay | Neutral, matte material and neutral illumination reveal the modeled form. |
| Camera normals | Encode the shading normal in camera space as `RGB = 0.5 × (N + 1)`. X points right, Y points up and Z points toward the camera. Write raw 16-bit PNG data. |
| Wireframe | Draw the visible boundaries of evaluated polygons on opaque surfaces. Suppress diagonals introduced solely for drawing n-gons and quads. |
| Base color | Route the original base-color signal to unit-strength emission. Preserve textures, procedural inputs and vertex color. Use standard sRGB for the display PNG. |
| PBR | Render the original materials, relief, lights, reflections and color management. A separate studio portrait may include a floor and shadows. |

From the skill directory, substitute the actual paths, subject collection and camera below. The Blender helpers run in a background process. The inspection commands read the saved file. Python image utilities require Pillow and NumPy.

```sh
blender -b model.blend --python-exit-code 1 -P scripts/render_passes.py -- --collection "Subject" --camera "Portrait" --output-dir passes --width 1160 --height 1552 --samples 64
blender -b model.blend --python-exit-code 1 -P scripts/count_geometry.py -- --collection "Subject" --out passes/counts.json
python scripts/make_render_sheet.py --passes passes --counts passes/counts.json --title "Subject" --output passes/comparison.png
```

The [pass renderer](../scripts/render_passes.py) supports opaque Principled materials on ordinary evaluated meshes and curves. For unsupported mixed or transparent materials, preserve the original beauty render and use a material-specific pigment and coverage pass on a working copy. Realize procedural instances on the inspection copy if the renderer requires it. Keep original editable counts from the delivery file and explicitly identify any derived inspection mesh.

## Count the geometry shown

The [geometry counter](../scripts/count_geometry.py) counts direct editable mesh faces before modifiers and evaluated surface faces and triangles at the active frame. Evaluated totals include rendered instances and tessellated curve surfaces. The full subject count includes its occluded back. Multiple passes of one subject share the same count. A different cage, subdivision level or pose-dependent topology needs its own count.

The background counter uses the viewport dependency graph. Before assigning counts to a final render, check render-only objects, differing subdivision and curve resolutions, modifier visibility and procedural render switches. Match them on a disposable copy when needed. Shader bump contributes no mesh faces. Render-time subdivision or displacement can require render-engine statistics. State the evaluation scope if these cannot be determined.

The [sheet builder](../scripts/make_render_sheet.py) consumes the numbered files emitted by the renderer and the geometry JSON. Add `--detail-box LEFT TOP RIGHT BOTTOM` in source pixels for the same close-up beneath each pass. This makes dense topology easier to read. Keep the clean data passes available for compositing. On the presentation sheet place a shared count directly above the five labeled views. For a technical delivery also include the JSON so the counts can be audited.

