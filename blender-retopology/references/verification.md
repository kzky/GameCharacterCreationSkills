# Verify a retopology in Blender

Run Blender checks in a disposable background process. The commands below assume the current directory is the installed `blender-retopology` skill. Substitute actual file paths, object names, collection and camera. Write reports and renders into the current project’s work or delivery directory. The examples use `qa/` for an existing output directory.

## Measure the corresponding surfaces

```sh
blender -b --factory-startup --python-exit-code 1 -P scripts/compare_surfaces.py -- source.blend cage.blend --collection "Character" --out qa/surface-fit.json
```

Keep source and cage object names aligned. Use `--cage-collection` when the collection name differs. Repeated `--object` limits the comparison to named parts. Choose the saved frame explicitly for posed assets. The report compares evaluated geometry in world space and measures each part against its counterpart. Area-weight the aggregate so fine details receive their own checks without dominating the whole-model percentile. Relate the largest sampled distance to its location, local thickness and camera scale. Sampling gives an estimate of the extreme distance.

Use working inspection copies to map renamed, split or joined parts to corresponding regions. Match evaluated visibility, instances, subdivision and curve resolutions to the intended delivery. Run separate checks for requested hidden helpers and for delicate features within a larger mesh. Restrict a ray or sampling patch to the correct opposing surface at a lid, lip or cloth fold. Record the mapping and evaluation settings.

## Test a control loop in Edit Mode

```sh
blender -b cage.blend --python-exit-code 1 -P scripts/test_edit_loop.py -- --object "Eyelids" --group "Aperture.L" --out qa/left-eye.json
```

Assign exactly one closed vertex row to the test group. Use the same procedure on the other eyelid, the lip and representative bands on the subject. The helper exercises Blender’s own operators on a disposable mesh. Inspect whether loop select matches the named cycle, whether the neighboring quad ring crosses it once per vertex, and whether one loop cut inserts the expected number of vertices and faces in a closed cycle. For an intentionally open strip, inspect its endpoints and test the expected termination separately. Rebuild an unintended interruption and rerun the same test.

## Register shape checks

Use the companion’s [camera and silhouette procedure](../../blender-multiview-modeling/references/measurement-and-renders.md). With an existing model as reference, extract the alpha channel of each source render as a white-on-black mask. Supply the matching cage RGBA render, the calibrated pixels per BU at that resolution, and the same section definitions to `compare_silhouettes.py`. Inspect the overlay as well as the overlap score. The width of a limb can shrink while a nearby strap keeps the full silhouette unchanged. Preserve the scan window and view for any repeat measurement.

## Render and count

```sh
blender -b source.blend --python-exit-code 1 -P ../blender-multiview-modeling/scripts/count_geometry.py -- --collection "Character" --out qa/source-counts.json
blender -b cage.blend --python-exit-code 1 -P ../blender-multiview-modeling/scripts/count_geometry.py -- --collection "Character" --out qa/cage-counts.json
blender -b cage.blend --python-exit-code 1 -P scripts/render_cage_passes.py -- --collection "Character" --camera "Portrait" --output-dir qa/cage --width 1160 --height 1552 --samples 64
python ../blender-multiview-modeling/scripts/make_render_sheet.py --passes qa/cage --counts qa/cage-counts.json --title "Character retopology" --output qa/cage-sheet.png
```

Use the companion’s `render_passes.py` on the source for the matching gray, camera normals, evaluated wireframe, base color and PBR images. The local adapter uses that renderer for the cage and draws the editable edges of mesh objects, including shape keys and supported deformers before subdivision. A Mirror or Array shows its authored side or element. For a live curve, use the companion renderer for its evaluated wire and label it. For stacks with a deformation after a generator, or with Geometry Nodes, prepare a pose-equivalent inspection mesh and verify its connectivity before using its wires. Label the source wire as evaluated and the cage wire as editable. For a side-by-side comparison, align the two sets under the same camera, frame, lights, resolution and color settings. Keep the clean normal and base-color PNGs available separately from labels.

The companion’s renderer covers opaque Principled materials. For materials or procedural geometry outside its supported inputs, follow its [pass definitions and evaluation limits](../../blender-multiview-modeling/references/measurement-and-renders.md#five-registered-passes) and identify any derived inspection geometry. Inspect decals, seams, small fittings and color boundaries at full resolution. A reduction in face count is meaningful only for the recorded collection and evaluation level.


## Check LOD limits

Run the companion counter on each isolated, reopened level. Use the installed blender-multiview-sculpting directory in place of blender-multiview-modeling in the commands above when that is the companion name. Confirm matched curve resolution, modifier visibility, render settings, frame and subject scope before comparing counts.

```sh
python scripts/check_lod_limits.py
python scripts/check_lod_limits.py --counts LOD0.json LOD1.json LOD2.json --out budget.json
python scripts/check_lod_limits.py --limits 60K 15K --counts high.json low.json
python scripts/check_lod_limits.py --metric evaluated_triangles --limits 40000 --counts single.json
```

With no reports, the helper prints a plan. Pass custom limits as space-separated positive integers or K values. Reports are always in descending detail order, even if the supplied limits were unordered. For a strict limit of fewer than N faces, pass N minus one. To change the persistent defaults, update both the entry point and the helper's default list.

A nonzero exit signals invalid input, mismatched frames or modifier settings, rising counts or a missed cap. Check equal counts for duplicate geometry and verify any requested minimum separately. The budget report covers counts only. Record per-level surface and editorial decisions with the reviewed file revisions. For merged or baked details, compare the mapped regions or corresponding combined surfaces and inspect the visible result in matched views.
