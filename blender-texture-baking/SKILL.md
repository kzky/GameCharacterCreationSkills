---
name: blender-texture-baking
description: Bake Blender procedural materials and PBR maps, transfer high-poly detail to UV-mapped targets, or replace repetitive LOD detail with textures. Preserve existing images and verify packed results against matched renders.
---

# Blender texture baking

Default to `xhigh` reasoning effort for this workflow unless the user specifies another level. For any subagents already required by the workflow, including nested workers, pass the selected `reasoning_effort` at launch when supported. Otherwise inherit the parent setting.

Identify the supplied mesh, optional dense reference, registered pose and frame, requested regions, texture budget and destination. Work in new files. For a high-poly-only input bake directly on that mesh. Generate new LODs only on request.

1. Inspect materials, linked files, active UVs and shader dependencies. Preserve working image textures, valid mapping, simple material constants and useful live controls. For missing or incompatible UVs, use **$blender-uv-unwrapping** on the affected regions. Reuse an existing unique layout directly or take the verified atlas.json and UV.blend together.
2. Choose direct material baking, selected-to-active projection, or procedural replacement using [Bake and verify](references/baking.md). Bake only channels and regions that need conversion. For mixed objects protect unrelated material slots. Use a scratch copy to isolate regions and transfer back only the intended nodes.
3. Lock evaluated topology, triangulation, split normals, tangent convention and UVs before a tangent bake. Keep the editable master. Rebuild affected maps if these change. Match source and target by anatomy and side. Test clearance around thin folds, eyes, lips, layered armor, straps and adjacent fingers.
4. Bind maps explicitly to the bake UVs. Use sRGB for base color and color emission, Non-Color for scalar and vector data. Preserve linear high-range emission in EXR when needed. Use an OpenGL tangent Normal Map node by default. Keep AO separate from albedo. Avoid applying the same relief twice.
5. Reopen the saved file. Check packed images, paths, shader connections and unchanged geometry. Render matched PBR, base color, checker and normal views, including featured close-ups and reduced-size views. Check for projection misses, bleed, shading seams, lost color or detail and changes across LODs. Repair and retest affected parts. Keep a review finding open when evidence is incomplete.

Return the editable textured copy, map files, UV layouts, matched previews and report. Record source and target correspondence, preserved resources, generated channels, image sizes, color spaces, cage settings, affected materials and unresolved differences. For a maps-only request, leave the model unchanged.

For multiple sets or many small parts, follow [Full-body atlases](references/baking.md#full-body-atlases). Resolve modifier conflicts through the UV skill first. Verify actual coverage of thin trim and perforations after baking.
