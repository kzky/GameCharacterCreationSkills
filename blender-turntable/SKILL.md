---
name: blender-turntable
description: Render synchronized Blender turntables, a wipe comparison and a cinematic one-minute model showcase for X. Use for 360-degree inspection of geometric normals, normal maps, wireframe and PBR materials, or a social video reel of a Blender model.
---

# Render a Blender turntable

Default to `xhigh` reasoning effort for this workflow unless the user specifies another level. For any subagents already required by the workflow, including nested workers, pass the selected `reasoning_effort` at launch when supported. Otherwise inherit the parent setting.

Use [the bundled renderer](scripts/render_turntable.py) in a background Blender process. By default deliver the inspection movies, wipe comparison, a 59.5-second cinematic reel and a cover image. The inspection passes share one orthographic orbit without a repeated endpoint. The reel uses separate perspective camera moves around the same frozen pose. The source file stays unchanged.

## Choose the subject

Use the supplied `.blend`, including its linked libraries and texture files. If the scene includes a stage, set `--collection` to the model collection. For a saved subject collection or a model-only scene, automatic selection is sufficient. Use `--scene` or `--frame` when the user specifies a scene or pose. Choose `--front` from the model’s orientation. The default starts on its −Y side with Z up.

The renderer inspects polygon surfaces, including tessellated curves, text and evaluated instances. In mixed scenes the report lists omitted volumes, points or strands. If one of these is the requested subject, identify the surface representation needed for geometric normals and wireframe before rendering. For materials that depend on particle IDs or per-instance randomness, compare the PBR preview with the source because converting instances to fixed meshes can change those inputs.

## Render

Run the script from this skill’s installed directory, or use its absolute path. Use a Blender installation with Cycles and H.264 support. On Windows, use the installed `blender.exe` path if Blender is absent from PATH. Encoding uses Blender’s bundled video sequencer.

```sh
blender --background "Model.blend" --python-exit-code 1 --python "scripts/render_turntable.py" -- --output "Model turntables"
```

The inspection defaults are four requested passes, 192 distinct views, 24 fps and 1080 × 1350 pixels. The three unconditional movies and any detected normal-map movie are separate H.264 MP4s. The reel has independent timing and dimensions. Allow for about 1,100–1,430 extra Cycles frames and temporary PNG storage on a full run.

| Pass option | What the movie shows |
|---|---|
| `geometric` | Flat geometric normals of the evaluated mesh, including modifier-generated surfaces. Each evaluated polygon has one normal. |
| `normalmap` | Camera-space surface normals from active material normal maps, including their UV mapping and strength. Unmapped regions use their underlying shading normals. When the subject has no usable map, the renderer records the reason and skips this movie. |
| `wireframe` | Visible polygon edges on neutral shading. Editable mesh edges are preferred. The report identifies parts shown with evaluated topology, including generated surfaces. |
| `pbr` | The original materials and textures under camera-relative studio lights. Choose `--lighting source` to use the file’s existing lights and world. |

Both normal passes encode camera-space XYZ as `RGB = 0.5 × (N + 1)`. Red points right, green up and blue toward the camera. Use `--keep-frames` when the user needs numerical data or individual views. The normal PNGs are 16-bit RGBA. The compressed movies are for viewing.

A height-only bump setup or a disconnected image does not trigger the optional pass. Inspect the detection details for missing images and custom shader inputs. If a material uses a custom decoder the renderer cannot identify, verify its image-color path to the shader’s Normal input and pass its exact name with `--custom-map-material "Material name"`. In a layered material, the displayed normal follows the active closure blend. Geometric normals describe evaluated polygons before shader displacement.

For a subset, pass space-separated names such as `--passes geometric wireframe`. Override inspection timing with `--frames` and `--fps`, dimensions with `--width` and `--height`, or the starting side with e.g. `--front=-X`. Use `--device cpu` for CPU rendering. For quick inspection tests use `--frames 4 --no-wipe --no-reel` in a separate directory.

## Check the delivery

Read `turntable.json` for the selected scope, pass status, topology basis and decoded movie dimensions, rate and frame count. Surface any missing texture or unsupported shader notes that affect the requested passes. Inspect the front, side, back and one oblique angle for clipping, readable edges and material appearance, and check the transition from the last angle back to the first. Return the movie paths and state why an optional pass was skipped. A populated output directory is preserved by allocating a numbered sibling for the new run.

## Wipe comparison

The renderer combines the finished pass movies into `<model> - Wipe comparison.mp4` whenever at least two passes are available. It plays two continuous rotations and reveals PBR, wireframe, geometric normals and normal-mapped normals in sequence, then returns to the starting pass. Each diagonal wipe pauses at the midpoint so the viewer can compare the same features at the same angle. A caption below the image identifies the outgoing and incoming passes.

Check registration and the loop. Only successfully rendered passes appear. Use `--no-wipe` to skip the comparison, `--no-reel` to skip the showcase and cover, or both for individual movies only. A subset without PBR automatically skips the reel.

## Finish with a cinematic reel

The [showcase pass](scripts/reel.py) runs after the comparison. Deliver `<model> - Showcase reel.mp4` and `<model> - Reel cover.png` alongside the technical outputs. The reel is an H.264 MP4 with 1,428 frames at 24 fps and a locally synthesized instrumental score in stereo AAC. Use `--silent-reel` if requested. Preparing a file for X does not publish it.

**Open on the whole subject for five seconds.** From the very first frame, show a well-lit view that makes the object recognizable at phone size. Choose an angle that separates its defining features. Keep the entire silhouette visible, including projecting parts, and aim to fill about 90% of the frame along the limiting dimension. Leave a narrow clear margin throughout the gentle camera move. Check the opening frame and cover at thumbnail size and adjust `--reel-angle` if features overlap.

Cut to a distinctive detail at five seconds, then move from any available artwork through a registered material reveal into tracking shots, an overhead view and a final orbit. A short title dissolves back to the full view. Keep the sequence readable muted.

- If the project has matching concept art or reference views, supply up to four PNGs or JPEGs with repeated `--reel-reference` flags in viewing order. With no references, the edit uses a rear sweep. With only PBR, another camera move replaces the technical reveal.
- Choose a flattering three-quarter view with `--reel-angle 40` (degrees from `--front`, positive in the inspection orbit direction). Set a short `--reel-title` for filenames containing version numbers or production codes.
- For an unfamiliar model, run `--reel-preview` in a separate output directory first. It produces small start, middle and end stills for each camera move. Inspect for occlusion, empty space, lighting and clipping. The automatic close-ups use visible surface points. To refine them, repeat `--reel-focus "Object name"` with exact renderable subject mesh names, in order for the detail at five seconds, low, rear-side, back, front and profile details. Use small distinctive parts. Pass the same choices to the full run without `--reel-preview`.
- Automatic framing chooses 1440 × 1080 for wide subjects, 1080 × 1080 for balanced subjects or 960 × 1200 for tall subjects. Override with `--reel-size WIDTH HEIGHT`. Match the inspection aspect ratio to the reel where practical. Studio mode adds a curved backdrop and moving warm and cool lights. `--lighting source` preserves the source environment and lamps.

```sh
blender --background "Model.blend" --python-exit-code 1 --python "scripts/render_turntable.py" -- --output "Model turntables" --reel-title "Aurora" --reel-reference "Concept.png" --reel-reference "Side.png" --reel-focus "Lens"
```

Check `turntable.json` under `reel` for status, filename, cover, decoded size, timing, audio and the shot list. Review the actual MP4 at phone size. Check the opening hook, aligned pass transitions, music level, title legibility and last-to-first cut. Confirm playback with sound and muted. Include the reel and cover paths, duration and any omitted deliverables in the response.
