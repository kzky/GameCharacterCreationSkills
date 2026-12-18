# Generate and use upscaled part references

Choose a modeling question for each part. Identify which supplied view best shows each contour, projection or attachment. Keep enough adjoining context in each crop to locate the part. Record the view and side. The same part generally occupies a different pixel rectangle in each drawing.

## Make the registered enlargement

Use the calibrated, full-frame drawing. Measure its pixels per BU at that resolution. Choose a crop rectangle in source pixel coordinates from the top left, with the right and bottom edges exclusive. Choose an enlargement that makes the feature legible in the modeling workspace. For this 3× head crop example, supply front.png and adjust the box and calibration to your drawing. Run from the project directory with Python and Pillow. Set the skill path to its installed location.

```powershell
$skillDir = Join-Path $env:USERPROFILE '.agents/skills/blender-multiview-modeling'
python "$skillDir/scripts/upscale_detail.py" "front.png" --view front --part head --box 381 9 750 267 --scale 3 --pixels-per-unit 146.4 --output work/front-head.png
```

The [crop helper](../scripts/upscale_detail.py) writes the enlarged PNG and a JSON record beside it. This rectangle covers 369 × 258 source pixels and produces 1107 × 774 pixels at 439.2 px/BU. Repeat for the profile or rear where the part is visible, using that drawing’s own rectangle and calibration. Keep the source and the enlarged crop together while refining the mesh.

## Generate supplementary detail guides

Keep the original enlargement unchanged. For each part and viewpoint, supply that enlargement as the controlling image. Supply other registered crops for depth and the source concept for identity, expression and materials. If an overlap hides a feature, choose another supplied view that shows it and make a separate crop. Label any detail hidden in all views as inferred.

Request a single image at the enlarged crop's dimensions. Preserve its camera angle, crop edges, aspect ratio, orientation, silhouette, feature boundaries, spacing, handedness, expression and visible attachments. Clarify only surface detail supported by the supplied images. Do not invent features, fill occluded areas, change the design or combine multiple views in a generated sheet. Assemble comparison sheets only after reviewing the individual images.

## Review each generated close-up

1. Compare the guide with its controlling enlargement at the same pixel dimensions. If only the resolution differs, uniformly resize the entire guide to match. Reject changes of aspect ratio or framing. Never move, crop, stretch or warp the subject to conceal a mismatch.
2. Save a translucent overlay and an absolute pixel difference image beside the crop and guide for each revision. For incompatible frames, pad the shorter edges for inspection and mark the guide as rejected. Use the difference image to locate changes, then inspect the contours and internal landmarks directly. Differences in shading alone do not establish shape drift.
3. The parts critic checks the silhouette, landmark positions, feature count, relative sizes, overlaps and asymmetries against the original. Use the original source resolution and feature size to judge positional tolerance. A changed, missing or invented feature fails review even when the overall silhouette matches. Return **needs evidence** if the comparison files are missing.
4. Record the part, view, revision, decision and discrepancy. For a failed guide, retry from the unchanged crop with the discrepancy identified. Compare the retry against that same crop. If it still fails, exclude both guides from modeling and record that the original crops were used alone.

Use accepted guides only for supplementary surface detail. Take all dimensions and shape decisions from the registered originals. If a conflict appears later, follow the originals and withdraw the conflicting guide.

## Measure the model at the same feature

Render the model from the locked orthographic camera. Match the full drawing’s frame, aspect and raster before extracting the detail. For example, the example profile is 1024 × 1535 while the example camera uses a 1024 × 1536 gate. Resample the full profile onto that gate once, record the transform and choose the crop coordinates in the registered frame. Apply the **same rectangle and factor** to the registered drawing and render. For silhouette measurements, threshold the reference mask and render alpha in that frame before enlargement. For internal features, pick corresponding landmarks or measure section depths directly on the mesh.

For crop origin `(L,T)` and enlargement `k`, a point at enlarged pixel-edge coordinates `(u,v)` corresponds to source coordinates `(L + u/k, T + v/k)`. A separation of `d` enlarged pixels is `d / (k × source pixels per BU)` BU. Use the appropriate axis and sign when converting positions to world coordinates. Report signed error as model minus reference. For example, two landmarks 72 source pixels apart are 216 pixels apart in a 3× crop. At 146.4 source pixels per BU both give 0.492 BU. A mesh spacing of 0.495 BU differs by about half a source pixel.

Check position as well as size. At the same scale, a part may span 628 pixels in both the drawing and the registered render while both rendered edges sit 2 pixels to the right, or about +0.014 BU. Use the tolerance for that drawing to decide whether an adjustment is warranted. After an edit, repeat the same crop and measurement, then inspect the correction from the concept's approximate viewing angle and other oblique angles.

