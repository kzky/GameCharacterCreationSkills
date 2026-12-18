# Atlas workflow

## Allocation

Use camera coverage at the closest expected view. Measure the screen width of a feature and its corresponding texture span in pixels. Increase the span if the source detail blurs in the target view. Choose the smallest set that passes at full size and at the intended distance. Weigh extra materials, memory and streaming against close-up detail.

| Preset | Main | Optional head | Optional accessory |
|---|---|---|---|
| Mobile or distant | 2048 | 1024 | Shared |
| Standard | 4096 | 2048 | 1024–2048 |
| Hero | 4096 | 4096 | 2048 |
| Cinematic | 8192 or authored UDIMs | 4096–8192 | 4096 |

Typical LOD0, LOD1 and LOD2 budgets are 4K, 2K–4K and 1K–2K. Prefer the same images and mipmaps across compatible levels. A lower polygon count alone does not require a new image. Preserve existing maps of other sizes. Use UDIMs only with a compatible destination. The helper processes one 0–1 atlas at a time.

Use body and clothing as 1×. Start the face and lips at 2×, eyes at 2–3×, hands and signature accessories at 1.5–2×, repeated armor at 0.75–1× and concealed surfaces at 0.25–0.5×. Linear density doubles at four times the area. Compute measured texels per world unit as texture width × sqrt(UV area / world surface area) for square images. Measure the same region in both domains. Review atypical ratios on a checker. On one continuous object, split UV charts along sensible seams and scale selected charts about their centers before the final pack. Never split the geometry merely to allocate density.

## Blender command line

Run from this skill directory with Blender 5.2. Use a fresh output folder for every invocation. Fully qualify paths when working elsewhere.

```text
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/atlas.py -- character.blend audit --collection Subject --audit
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/atlas.py -- character.blend main --collection Subject --preset standard --feature "*Clasp*=1.75"
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/atlas.py -- main/UV.blend head --object "Head*" --size 2048 --layer FaceUV
```

The last example assumes the head was excluded from the main run. To split sets use disjoint collections or repeat `--object` with case-sensitive name globs for each group. Chain each new set from the latest delivered file. Bake the first set before adding the next if using the automatic manifest path. The helper does not classify objects by visibility. Audit the requested collection first.

- `--audit` creates only atlas.json. Review every preserve-review entry, implicit image mapping and missing resource. The inventory lists top-level nodes. Manually trace complex groups. A scene with no missing layouts yields only the inventory. Send a valid existing layout to the baker by .blend path.
- By default only objects with no UV layer are unwrapped. `--repack` copies valid render charts to a fresh atlas layer for a specifically requested set. `--repair` adds a new layout for meshes that fail unique-tile tests. Neither flag overwrites existing layers. Use narrow selections for these flags. For a damaged region inside an otherwise valid map duplicate the map, pin the good islands and fit the repaired faces by hand. Keep protected image connections on the original map.
- `--feature "glob=weight"` overrides object-name hints. Last matching pattern wins. The packer normalizes disconnected object surfaces in world space. Review features embedded in one mesh manually. `--angle 60` controls automatic projection. Artist-marked seams use angle-based unwrap unless `--smart` is supplied. The automatic path isolates conflicting faces and lists them in the report. Recheck folded faces closely for distortion.
- `--size` overrides the preset. The default inter-island gutter is 8, 16 or 32 pixels at 2K, 4K or 8K. Change with `--gutter`. Aim for 75% occupancy when practical. Repack with `--shape CONCAVE` for irregular pieces or try `AABB` for a quick pass. Compare area and edge continuity. Investigate low fill, long thin strips and fragmentation. Never trade away needed padding to hit the target.
- The helper writes atlas.json and layout.svg, then saves UV.blend only after the new base atlas passes geometric checks. Inspect both the reopened flag and evaluated.valid. Layout triangles show coverage. The check uses two float32 ULPs at 1.0 for shared-edge noise. Generated geometry can change the result. In particular, bevels, shell thickness, mirrors and subdivision can introduce repeats. For unique detail on these surfaces use a separate evaluated export copy or explicitly resolve modifier UVs. Preserve the editable master.
- If subdivision folds a new chart, try a second run with `--smooth-new`. This changes only the UV smoothing of Subdivision Surface and Multires modifiers on previously unmapped objects. Compare the two layouts and checker views. Smoothing can shrink boundaries and distort detail. The report records changed settings.
- Use a UV-driven checker material on a temporary copy or the companion baker's review.py. Inspect front, side, rear, feature and oblique views at intended resolutions. Fix severe anisotropy, orientation errors and mip bleed before accepting. Inspect the exported target when it uses a different triangulation or tangent basis.

## Modifier and pixel coverage recovery

1. Keep the trial atlas.json. Read the individual and combined evaluated checks. A combined failure with individually clean objects can indicate overlap between objects. Check affected pairs and atlas assignments. A saved file can have a valid base layout and still fail after modifiers.
2. Start again from the same registered pre-atlas copy with any approved face and accessory sets. Confirm the same frame, topology, materials and modifier settings as the trial. The helper checks face counts, material names and modifier types. Review the revision as well.
3. Preserve intentional repeats. For unique detail on generated surfaces use `--resolve-from trial/atlas.json` on a separate delivery copy. Only previously unmapped meshes with reported individual evaluated UV failures qualify. The helper captures evaluated static Mirror, Solidify and Bevel stacks, including accompanying Weighted Normal, and removes those modifiers on the copy. It checks geometry, material assignments and vertex groups after reopening. Retain the original live file. Handle animated, shared, linked or shape-keyed stacks separately. Use seams or `--smooth-new` on unmapped Multires or subdivision targets. Keep accepted UV sets intact.
4. Small charts can miss every pixel center. Use `--protect-pixels` on automatic layouts at final size. The [pixel guard](../scripts/pixel_guard.py) tests triangle edges and centers, then enlarges undersampled faces in unused patches without moving unaffected islands. Check added seams and stretching. Correct artist charts manually. If space runs out, split the set or increase resolution.
5. Reopen the result and require both atlas.valid and evaluated.valid for the new set. Reconcile all reported parts, including separate sets. Compare transforms, evaluated normals, material appearance, group weights and LOD counts to the source. Check actual texels after baking.

```text
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/atlas.py -- face-approved.blend body --collection Subject --layer BodyUV --size 4096 --resolve-from trial/atlas.json --protect-pixels --shape CONCAVE
```
