---
name: blender-mesh-rigging
description: "Rig a supplied mesh in Blender or refine its armature and skin while preserving its geometry. Analyze human-like, animal-like and hybrid anatomy alongside thin branches. Use for characters, creatures and articulated props needing deform bones, skin weights, FK controls or IK for limbs, digits, wings and other endpoints. Accepts Blender files and meshes imported from formats such as GLB, FBX and OBJ."
---

# Blender mesh rigging

Default to `xhigh` reasoning effort for this workflow unless the user specifies another level. For any subagents already required by the workflow, including nested workers, pass the selected `reasoning_effort` at launch when supported. Otherwise inherit the parent setting.

Deliver an editable Blender rig on the mesh the user supplied. Work in a new rigged .blend or the user's specified destination. Keep the existing objects, vertex order, topology, UVs, materials, shape keys, and resting appearance. Use the existing surface for every moving part. For a regional refinement, carry forward the other bindings, control names, animation paths, and authored poses.

## Read the mesh and its current rig

- Inspect the neutral mesh from front, side and back. Use overhead, underside or isolated views to resolve overlapping parts. Establish the body's own forward, up and left/right directions. Check existing names and symmetry against the visible geometry.
- Identify the existing armature, bind pose, modifier order, shape keys, locked or non-skin vertex groups, object parenting and shared mesh data. Pick the supplied objects in scope. For a mesh with existing animation, sample the neutral state and representative keyed frames before editing.
- Capture the baseline after import and before binding. The [mesh comparison helper](scripts/mesh_snapshot.py) records the original topology, surface data and evaluated positions for later comparison. See [rigging and pose tests](references/rigging-and-pose-tests.md#compare-the-input-and-rigged-mesh) for the commands.

## Map anatomy and thin parts before placing bones

Run both inspections on the supplied geometry, including when a rig already exists. For a regional edit, trace its parent and neighboring chains for context and keep edits in scope.

1. **Trace the body from the center outward.** Identify human-like, animal-like, hybrid or mechanical structure from proportions, joints, attachments and contact surfaces. Follow the pelvis, spine, chest, neck and head into each supported chain. Check shoulders, arms, wrists, palms, thumbs and individual fingers. Check hips, legs, feet or paws, toes and claws. Trace forelegs and hind legs separately, including raised heels and hocks. Follow each wing from its body attachment through folding joints to the fan or membrane. Include jaws, tails and other articulated regions where present. Count actual sides, limbs and digits, including asymmetry. Broad, fused or partly hidden regions still need this inspection.
2. **Trace thin parts independently.** Follow protrusions from socket to tip, including feathers, antennae, tendrils, ribbons, cables and mechanical branches. Use connectivity, seams, surface continuity and attachment points to separate overlapping siblings. One object can contain several branches and one moving link can span several objects.
3. **Reconcile the two maps.** In scratch space, record each region once with its side, parent, joint centers or pivot, bend plane, endpoint or contact, mesh objects and vertex membership. Match existing bones, weights and controls by their actual effect. Decide what to reuse, add or repair. Distinguish independent movement from rigid followers and fixed decoration. Resolve uncertain joints against another view, existing poses or the supplied references before adding a chain.

Use the [anatomy and control examples](references/rigging-and-pose-tests.md#map-anatomy-to-controls) to choose a solution for each region. Skip absent structures. On an articulated prop, follow its pivots and slides.

## Bind and pose the supplied mesh

1. Reuse a compatible armature or create one in the asset frame. **Implement the map.** Add missing deform bones for each independently moving link or supported bend, including broad body regions. Reuse a working deform chain when only an IK handle or FK control is missing. Convert measured world landmarks into armature-local coordinates. Place hinges at physical pivots and flexible chains along centerlines. Preserve the meshes' world placement and existing modifier behavior when parenting and binding.
2. Weight rigid links and their fasteners to their moving bone at 1.0. On flexible regions, paint normalized transitions across adjacent links using the vertices already present. Keep socket and sibling regions isolated. On imported triangulation, identify the branch first, then distribute weights along its length. For regular sections, [ring_weights.py](scripts/ring_weights.py) accepts lists of existing vertex indices. Where geometry only supports a rigid swivel, use that motion and describe its range.
3. Expose the root and body controls. Use FK for direct rotation, folding and curl. For reach, planting or an independently draggable tip, add or reuse a non-deforming IK target at the wrist, foot contact or actual branch tip and connect it to the correct solver. Limit its chain to the intended links, provide bend controls where needed and keep targets outside the chain they solve. Let broad controls carry local tip offsets. Keep skin weights on deform bones. Retain useful FK and planted contacts. Group primary and fine handles for selection in Pose Mode and keep custom display shapes out of the render.
4. Follow the [chain, binding and IK recipes](references/rigging-and-pose-tests.md) for branching appendages, existing FK animation and sparse topology. On a refinement, reuse working constraints and edit only the affected portion of the skin.

## Verify and deliver

Reopen the saved file in Blender. Compare it to the baseline at the same frame and pose. Run [audit_mesh_rig.py](scripts/audit_mesh_rig.py) on the intended bindings. Check every mapped region against the saved rig, including regions that had no bones initially. Rotate FK controls and drag IK targets. Measure the **deformed mesh** at the joint, endpoint, socket and sibling. Test both sides, a broad pose with a local tip offset, support contacts, reset and keyframe playback. Use the [regional pose tests](references/rigging-and-pose-tests.md#exercise-the-animators-controls) to find missing articulation or stray influences. Correct failures and retest. For a refinement, replay earlier poses as well.

Deliver the rigged .blend and a short posing guide. Name the armature, the primary and fine handles, where to select them, how to move or rotate and reset them, and how to insert a key. Summarize the anatomy found, deform bones and controls added or reused, bindings changed, tests performed and any region left rigid or limited by the topology.
