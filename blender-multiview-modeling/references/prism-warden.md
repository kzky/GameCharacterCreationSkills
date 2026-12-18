# Worked example · Prism Warden

The original assignment was to reconstruct a static dragon warrior with curved horns, overlapping armor, a crimson cowl, colored scales and an asymmetric coiled tail. The four input roles are described in the [modeling brief](modeling-brief.md).

## Registration and refinement

The character faces −Y with +Z up. The registration used **146.4 source pixels per BU** and a nominal 10 BU floor-to-horn height. The perspective image guided the expression, horn overlap and facial crest. The front established the forearm and shoulder spans. The side established muzzle projection, chest depth and the path of the returning tail.

The early front render put the outside edges of the bracers **4.754 BU** apart at the sample row. The drawing measured **5.246 BU**. Extending the elbow flares brought that section to **5.253 BU**, a signed error of **+0.007 BU**. A profile check also exposed excess chest depth. The initial **2.486 BU** section became **2.172 BU** against a **2.138 BU** target. Those changes remain visible in the three-quarter views.

Final silhouette intersection-over-union was **87.1% front**, **85.4% profile** and **85.0% rear**. The rear span across the tail and greaves remained 0.164 BU wider at the sampled height. These are results for this particular reconstruction.

## Final renders and polygon counts

All five passes show the same full figure at frame 1, from camera `PORTRAIT 01 • champion`, at **1160 × 1552**. Counts cover collection `01   •   Prism Warden` and its descendants. The set contains 179 editable mesh objects and 77 rendered curve objects. The shared head-detail crop uses `--detail-box 371 51 871 384` in these images.

| Quantity | Full character |
|---|---:|
| Editable mesh faces | 557,097 |
| Evaluated faces from mesh objects | 589,791 |
| Evaluated faces from curve objects | 52,500 |
| **Total evaluated polygon faces** | **642,291** |
| **Evaluated triangles** | **1,201,180** |

The separate head-only control cage was outside this subject collection. The wireframe uses the evaluated polygon boundaries. Its drawing implementation suppresses internal triangulation diagonals. The [geometry count report](example-counts.json) records the frame, collection, dependency graph and per-type breakdown.

| Render pass | How to read it |
|---|---|
| Gray clay | Neutral lighting reveals the horn ribbing, armor edges and cowl folds. |
| Camera-space normals | Raw 16-bit RGB encodes right, up and toward-camera directions. |
| Wireframe | Visible edges of the evaluated faces, including the converted curves. |
| Base color | Unlit pigment includes the vertex-colored scales and procedural material inputs. |
| PBR | The final lights, material response, relief and reflections. |

