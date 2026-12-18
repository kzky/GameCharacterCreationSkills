# Bake and verify

## Choose the method

- **Direct material bake.** Capture varying node inputs on the same mesh. Preserve static values. Evaluate procedural coordinates in their original object and pose. Route the requested signal through emission to exclude lighting. A color attribute used by the shader can follow the same path.
- **Projection.** Register the dense source with the evaluated target at the same pose and transforms. Check direction, scale, silhouette and correspondence before baking. Start with a short, measured ray distance and enough extrusion to clear peaks. Keep unrelated parts out of each pair. Use a hand-fitted cage with identical target topology where one extrusion fails. Inspect a projected white mask against target coverage for misses, then inspect tangent normals under moving light. Never assume a saved image proves a ray hit.
- **Procedural replacement.** For repeated scales or panels, sample the source pattern, color IDs, spacing, orientation and relief. Preserve silhouette-critical geometry. Build a registered UV shell during retopology and generate pigment and height from the same pattern coordinates. Feed height into Bump with calibrated distance. Compare glancing views for depth and highlights. Use the same pattern across compatible LODs. Keep working packed images and implicit render UVs intact. For example, Dragon Warrior LOD1 and LOD2 use matching Scale wrap pigment and relief pairs. Those pairs should bypass a default bake.
- **Multiple LODs.** Reuse color and scalar maps when the UVs and underlying signals agree. Verify on the rendered mesh. Rebake tangent normals when the target basis changes. Use shared mipmaps or smaller derived textures when the destination needs them.

## Run the Cycles helper

From this skill directory, use Blender 5.2 and a fresh output folder. The following are separate example jobs. The projection numbers illustrate scene units and must be measured for each asset.

```text
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/bake.py -- main/atlas.json baked --samples 8
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/bake.py -- character.blend face --object "Face" --layer FaceUV --size 2048 --maps color,roughness,normal
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/bake.py -- low.blend projected --object "Armor" --layer BakeUV --source high.blend --pairs pairs.json --extrusion 0.015 --distance 0.035 --maps normal,ao
```

- The manifest selects only new atlas targets and reads UV.blend beside it. For an existing .blend, specify one or more `--object` globs. Supply a common `--layer` or use the shared render UV name. Verify the choice before baking. All selected objects must occupy unique space in one 0–1 tile. Bake intentional repeats once on an isolated representative and reconnect the texture to compatible copies. Keep the original mapping for tiled and UDIM materials.
- Defaults are the manifest resolution or 4096, half the inter-island gutter as bake dilation, and four CPU samples. Use `--size`, `--margin` and `--samples` to override. Test 512 or 1024 first. Raise samples for noisy AO. Choose final sizes by closest screen coverage. Inspect reduced views for bleeding.
- `--source` appends matching source meshes temporarily. Names correspond exactly unless a JSON file maps each target to a list such as `{"Armor":["Breastplate","Embossed trim"]}`. Provide registered static source meshes. Freeze animated drivers and dependency-heavy modifiers on a separate source copy first. Use manual Cycles for custom cages, UDIM, multi-shader graphs, HDR emission and nonstandard channels.
- `--maps auto` includes color and linked Principled inputs. Projection adds normal, metallic and roughness. For constant-only surfaces keep the existing materials instead of invoking the helper. Specify just the needed subset of `color,normal,roughness,metallic,ao,alpha,emission,height` when preserving existing signals or when source constants differ. Emission captures the color input. Keep the intended strength separately. Height requires direct Bump inputs on all selected source materials. Scalar height is a linear EXR. Other outputs are PNG. AO and height alongside normal remain available as separate images. Check opacity mode in the destination.
- The helper expects visible local meshes and direct Principled materials in every slot. It checks evaluated coverage and rejects ambiguous render settings. It uses every slot on selected meshes. It does not merge materials. Complex graphs or mixed protected regions need a custom pass. For a one-tile bake, fix the reported source of overlap or use a dedicated evaluated target. Never discard rig controls or working UVs to pass a check.
- Projection compares an undilated white mask from the source with direct target coverage and stops on missing target pixels. Check which surfaces were hit visually as well. A hit on the wrong layer can pass this test.
- `--maps-only` omits material reconstruction. Otherwise the helper reloads the target, assigns private material copies, packs the images, saves Textured.blend and reopens it. Check bake.json for the files, hashes and reopen status. Keep atlas.json with its original UV.blend if rerunning.

## Visual comparison

```text
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/review.py -- main/UV.blend baked/Textured.blend views --object "Head*" --layer BakeUV --view oblique --size 1024 --small 256 --samples 16
```

Use the same object names in both files. Without a camera this isolates matching mesh objects, frames the first model, and reuses its framing and studio lights. Use `--camera "Front"` to include the full scene and saved lights. Confirm camera transforms agree. The helper renders before, after, smaller views and a checker on matching UVs. Disable checks with `--checks 0` or set the number of squares. Compare front, back and oblique views and a feature close-up. Inspect borders at actual pixels. For base color and camera-normal comparisons use the companion multiview modeling passes when available, or temporary unlit signal materials. Do not conflate camera-space geometry normals with tangent-space texture maps. Inspect the final rig in a representative pose when available.

## Full-body atlases

Use the approved body manifest. Retain working sets such as a verified head and existing relief maps. Keep constant-material curves editable. Use `--prefix Body_` to distinguish files from other channels. The helper checks original packed file images by name and SHA-256 after reopening.

```text
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/bake.py -- body/atlas.json body-textured --batch-world --maps color,normal,roughness,metallic --prefix Body_
```

For many static objects with constants or signals driven by Geometry Position, `--batch-world` builds a single temporary mesh from evaluated triangles. It transfers world positions, corner normals, material indices and UVs. It reloads the original objects before binding. Check graph dependencies first. Use ordinary baking for local, image-driven, attribute-dependent or complex graphs, AO, projection, reversed transforms and unsupported stacks.

Inspect actual image coverage at delivery size using a white emission mask or a scalar map known to be positive everywhere on the surface. Base color and metallic can legitimately be black. The UV skill's `scripts/pixel_guard.py` exposes `holes(triangles, mask, padding)`. Supply evaluated triangles in pixel units, a Boolean mask with row zero at the UV origin, and zero padding on an already dilated image. It returns triangle indices with missed centers or edge samples. Resolve tiny missed islands through the UV helper's `--protect-pixels` pass and rebake. Check small views for bleed and oblique lighting for tangent seams.
