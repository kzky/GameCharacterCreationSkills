# 🎮 Game Character Creation Skills

[![Play the 40-second Game Character Creation Skills reel](media/game-character-creation.webp)](https://cdn.jsdelivr.net/gh/kzky/GameCharacterCreationSkills@033b2a7/media/game-character-creation.mp4)

[Watch the demo reel](https://cdn.jsdelivr.net/gh/kzky/GameCharacterCreationSkills@033b2a7/media/game-character-creation.mp4) (40 sec, 720p)

These Codex skills take you from a single concept image to an editable Blender character with a rig, game animations, and a 360° showcase.

They’re built for iteration. Try a heavier walk, give the tail a little more follow-through. Pick a step from the [skill guide](#skill-guide) and rerun just the part you want to change.

**Feel free to use these skills, update them, and share your modified versions** ☺️. If you find a better way to do something, pass it on!

## ⚙️ Requirements

- **Model** — GPT-6.3 or newer
- **Reasoning effort** — `xhigh` or higher
- **Blender** — The UV and baking helpers target Blender 5.2. Turntable renders use Cycles and H.264 encoding.

The full workflow also uses image generation, image editing, and nested subagents.

> **⚠️ Token usage** — Multi-agent workflows use more tokens. Separate agents build, review, and revise the work. To try things out, start with one mesh, one level of detail, or one animation clip.

## 📦 Installation

Ask your agent.
```
Use $skill-installer to install all skills from https://github.com/kzky/GameCharacterCreationSkills.

Discover the skill directories, install any missing skills,
preserve existing local modifications, and verify the installation.
```
## 📖 Skill guide

Follow stages 1–5 for a full character. You can run the turntable on any saved model along the way.

### 🎨 1–2 · Reference views and modeling

| Skill | What it does | Required input | Optional parameters |
| --- | --- | --- | --- |
| `generate-reference-views-for-3d-model` | Produces a refined concept, an aligned turnaround sheet, and separate front, side, and back images. | One source image | Pose (natural idle by default), profile direction, background, details to preserve |
| `blender-multiview-modeling` | Builds an editable static model and checks it against the references. Includes five matching render passes and polygon counts. | Concept art and available reference three-views  | View labels, profile direction, physical scale, an existing base mesh to reuse |

For the best fit, supply all three views alongside the concept. If a view is missing, the modeling skill flags which shapes it had to infer.

### 🧩 3 · Retopology, UVs, and baking

Run `$blender-retopology` to do all three steps. By default, it calls the UV and baking skills in that order for each level of detail (LOD). You can also call either skill on its own.

| Skill | What it does | Required input | Optional parameters |
| --- | --- | --- | --- |
| `blender-retopology` | Builds editable LOD meshes and checks their shape, edge flow, and face counts against the source. | Source `.blend` | `face_limits`, `texture_workflow`, `reference_prior`, named part, verification only |
| `blender-uv-unwrapping` | Preserves usable UVs, repairs or unwraps the rest, and checks the packed layout with a checker texture. | A mesh or LOD in Blender | Collection or objects, texture preset, resolution, padding, priority regions, audit only |
| `blender-texture-baking` | Bakes materials or transfers high-poly detail to texture maps. Checks the result against the source. | Target mesh with materials, or a verified `atlas.json` with its `UV.blend` | High-poly source, UV layer, map channels, resolution, samples, maps only |

| Retopology parameter | Default | How to change it |
| --- | --- | --- |
| `face_limits` | `[100000, 50000, 25000]` | Set one cap per LOD. For example, `[40000, 10000]` makes two meshes. Caps count faces after modifiers unless you request a different metric. |
| `texture_workflow` | `full` | Use `selective` to bake only where textures replace geometry, or `none` to keep existing UVs and textures and skip new texture work. |
| `reference_prior` | `true` | Set to `false` to build directly from the sculpt without wireframe proposals. |

For UVs, choose `mobile`, `standard` (default), `hero`, or `cinematic`. A standard character starts with a shared 4K texture set and extra detail on the face. For baking, request just the maps you need, such as `color`, `roughness`, and `normal`.

### 🦴 4–5 · Rigging and animation

| Skill | What it does | Required input | Optional parameters |
| --- | --- | --- | --- |
| `blender-mesh-rigging` | Builds or refines bones, skin weights, and pose controls. Includes a posing guide. | A mesh in `.blend`, `.glb`, `.fbx`, or `.obj` format | Region to refine, existing rig, FK or IK controls, output path |
| `blender-game-animation` | Refines the rig against concept poses and creates separate Blender Actions, sprite sheets, and editable effects for featured attacks. | A rigged character | Specific clips, `featured_attack_count=2`, motion references, in-place copies, preview reels, per-Action exports |

The default animation set has **seven Actions** — idle, walk, run, two standard attacks, and two featured attacks. Set `featured_attack_count=0` for the five core Actions, or name just the clips you want. Preview reels come in landscape and portrait with captions by default.

### 🎥 Anytime · Turntable and showcase

| Skill | What it does | Required input | Optional parameters |
| --- | --- | --- | --- |
| `blender-turntable` | Renders synchronized 360° inspection videos, a wipe comparison, a 59.5-second showcase reel, and a cover image. | A `.blend` with its linked assets | Scene, collection, pose frame, starting view, passes, resolution, frame rate, lighting, reel title, reference images, silent reel |

The inspection videos default to 192 views at 24 fps and 1080 × 1350 pixels. The renderer supports four passes — `geometric`, `wireframe`, `pbr`, and `normalmap`. It skips `normalmap` when the model has no usable normal map.

For a quick check between revisions, try this prompt.

```text
Use $blender-turntable on Model.blend. Render only the wireframe and PBR
passes at 720 × 900. Skip the wipe comparison and showcase reel.
```
