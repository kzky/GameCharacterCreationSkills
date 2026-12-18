---
name: blender-uv-unwrapping
description: Audit, preserve, repair and unwrap Blender UVs for existing high-poly meshes, retopology cages and LODs. Plan texture sets, prioritize faces and featured parts, pack atlases and validate texel density before painting or baking.
---

# Blender UV unwrapping

Default to `xhigh` reasoning effort for this workflow unless the user specifies another level. For any subagents already required by the workflow, including nested workers, pass the selected `reasoning_effort` at launch when supported. Otherwise inherit the parent setting.

Work on the supplied geometry. Keep the source file unchanged. Only make new LODs when requested. For a complete texture workflow, hand each verified layout to **$blender-texture-baking** before rigging. For a UV-only request, finish with the layouts and checks.

## Decide what needs work

1. Identify the subject collection, visible parts, intended cameras, source and target, frame, feature regions, preset and existing resources. Exclude stages and construction meshes. Resolve missing textures and linked assets before changing mappings. Keep live curves and instances unless conversion on a delivery copy is in scope.
2. Use the audit in [Atlas workflow](references/atlas.md). Trace each shader through UV Map and Texture Coordinate nodes, node groups and implicit render UVs. Record layers, texture files, color attributes, repeated parts, shared data, modifier effects and UV-dependent drivers. A UV layer may map only a decal or part of a surface.
3. Keep working textures and their UVs, including intentional stacks, tiling and UDIMs. Use a valid unique existing layout directly when it serves the requested set. Repair only affected regions. Add a separate bake layer for incompatible mappings. Keep existing render UVs active and point new texture nodes to the intended layer explicitly.
4. For multiple LODs, check correspondence and materials first. Transfer compatible charts between levels before independently unwrapping missing surfaces. Compare registered views under the same lighting. Share color and scalar images when the UVs agree. Recheck tangent normals on each evaluated mesh.

## Build and review

Start with a shared 4K set and extra face density for a standard character. Use the preset table and seam criteria in the reference. Split a face or interchangeable accessory when camera detail, reuse, customization or shading warrants a separate set. A 2K face is a starting point for a close-up. Preserve uniform material constants where useful.

Plan seams on the copy. Prefer natural boundaries, the back of the skull, inner limbs, cloth seams, undercuts and hard edges. Keep the central face, visible lips, eyelids, markings and engravings continuous. Use controlled seams on important anatomy. Inspect automatic projection as a first pass. Adjust individual islands or seam paths when a smooth feature breaks or stretches. Keep direction-sensitive fibers and text oriented correctly.

Check the base and evaluated layouts separately for overlaps, collapsed faces, tile bounds, distortion, padding and visible seams. Distinguish deliberate reuse from unique bake targets. Inspect checker renders at full size and reduced size. Reopen each saved file and verify original UVs, packed resources, material appearance, vertex order, topology, shape keys and rig bindings. Record any exceptions. A script pass alone does not establish visual quality.

Deliver an editable copy, UV layout per set, checker views, and a short report of preserved, repaired, unwrapped and unresolved regions, density, occupancy and intended maps. For verification only, leave the files untouched and report findings.

When generated geometry fails the combined check or tiny faces miss pixel centers, follow [Modifier and pixel coverage recovery](references/atlas.md#modifier-and-pixel-coverage-recovery). Retain live masters and verify the evaluated export copy before baking.
