# Rigging and pose tests

## Map anatomy to controls

Infer articulation from the mesh and intended poses. A broad palm can carry five separate digit chains even when all six regions share one continuous surface. A thin spike welded to a helmet can follow the head rigidly. If both inspections identify the same part, give it one binding and one coordinated control system.

| Region to inspect | Deform bones and binding | Controls and boundaries |
| --- | --- | --- |
| Trunk, head and jaw | Locate the pelvis and rib cage, distribute bends along the spine and neck, and give a movable lower jaw its own hinge. Keep attached teeth with the corresponding jaw. | Separate whole-body travel from pelvis and chest rotation. Use FK for the neck, head and jaw where appropriate. |
| Shoulder, arm and hand | Check clavicle or scapular movement before placing upper arm, forearm and palm bones. Locate the wrist inside the hand even under a cuff. | Use an independent shoulder control where the socket moves. Solve the arm to the wrist with an elbow pole as needed. Give the palm orientation control without pulling the shoulder into the arm solve. |
| Fingers, thumb and claws | Trace each knuckle and supported bend. Follow the thumb's own opposition plane. Bind a rigid nail or claw to its last link unless it articulates independently. | Use local FK for curl or spread and individual fingertip IK for independent placement. Parent tip handles to the palm frame. End each solve before the palm. |
| Legs, paws, feet and toes | Trace the hip, knee, ankle, foot and toe base. On quadrupeds distinguish the forelimb's shoulder, elbow and carpus from the hind limb's hip, knee and hock. Check which pads, toe tips or hoof surfaces bear weight. | Place the foot or paw control at the support point. Offset the ankle goal from that control by the measured contact-to-joint vector in foot space. Keep the goal outside the solved limb. Provide hock or heel rotation where needed and let local toe controls follow the foot. |
| Wings | Find the shoulder or dorsal hinge, then identify actual folding links, fan pivots and feather roots. A wing may replace a forelimb or attach separately. Keep rigid plates intact. Blend a flexible membrane across the supporting spars. | Use FK for sweep, fold and fan spread. Add a limited IK chain for a wingtip that must reach or plant. Give independently aimed feathers local handles on the fan. Keep the wing and arm independent when their sockets are distinct. |

Check the proposed solution with a simple movement. If a wrist target reaches the correct point but the hand stays behind, inspect the palm bone and its weights. If the whole wing must rotate to raise a short row of feathers, test a separate fan pivot or a group control for the existing links. If a finger already curls correctly and only a drag handle is missing, add the target and solver to the existing chain.

## Choose a chain for each articulation

| Anatomy | Deformation | Animator action |
| --- | --- | --- |
| Rigid casing, hinge, piston | Place a bone on the pivot or slide axis. Weight the entire moving piece to that link at 1.0. Keep fasteners on the same link. | Rotate the hinge or translate the slide on its permitted axis. |
| Planted leg or jointed arm | Place joint centers along the measured bend. Use a limited IK chain with a target at the foot or wrist and a pole when the bend plane needs control. | Drag the foot or hand. Parent planted targets to the root or world frame so a body shift can leave the feet planted. |
| Long tail, antenna or articulated cable | Use several deform links along the centerline, with end IK reaching the visible cap. Preserve authored FK when refining an existing rig. | Drag the tip for reach. Rotate FK controls for curl or intermediate shaping when provided. |
| Fork, claw, toe fan or branched antenna | Solve the stem first. Give each independently poseable terminal span its own chain, anchored at its socket. | Move the whole assembly with the primary handle. Drag each tip relative to its posed socket. |
| Rigid single-link tine or hinged finger | Keep the rigid span and its length. A one-link IK target can serve as an aiming handle. For a physical hinge, limit the free axes. | Drag around the socket's sweep. A target constrained to the permitted arc or sphere can stay on the end. |

Put a control bone's **head** on its grab point and turn off `use_deform`. Use an explicit IK chain length, leave target rotation disabled unless needed, and disable unwanted stretch. With a nearly straight multi-link span, give the rest chain a small preferred bend consistent with the anatomy or use a suitable pole. Check that the neutral mesh still matches the reference. Offset the *custom shape* or give it a short leader when controls share a grab point. Make both individually selectable from a working view.

For a new IK chain, create the edit bones along the measured landmarks and a disconnected non-deforming target bone at the solved endpoint. For an offset contact, use the ankle goal as the solver target and its parent as the animator's foot handle. Parent the control to the chosen upstream frame. After leaving Edit Mode, the native constraint can be set up as follows. In a refinement, first find the existing solver for this endpoint and update it in place.

```python
end = rig.pose.bones[chain_names[-1]]
ik = end.constraints.new("IK")
ik.name = "Tip reach"
ik.target = rig
ik.subtarget = target_name
ik.chain_count = len(chain_names)
ik.use_tail = True
ik.use_rotation = False
ik.use_stretch = False
for name in chain_names:
    rig.pose.bones[name].ik_stretch = 0.0
```

For broad plus fine IK, parent the fine targets to the moving socket frame or to a sibling frame driven by the broad solution. A dependency from a local target back to any link that target solves creates a cycle. Set local chain lengths to end at the socket. With a neutral local offset, the fingers should ride the wrist, the toes should ride the foot, and the tines should ride the fork.

When adding IK over keyed motion such as finger curl, wing folding or tail sweeps, preserve the authored FK result with the new controls at their defaults. For additive tip offsets, keep the independent FK chain and seed a separate solved chain from its local rotations. Parent the tip target to an attachment at the FK endpoint. Have the deform result follow the solved chain. Alternatively, use a matched IK/FK switch and keep the existing animation in FK. Match the target, orientation and bend plane before switching. Replay several keyed poses with neutral offsets, then drag and reset a tip in a curled or folded pose. Check for snapping, double transforms and loss of the original bend. If the old terminal bone stops short of the visible tip, extend the solver with a link aligned to the remaining span and keep any rigid end fitting attached correctly.

## Bind the existing vertices

Weight regions on the original mesh objects. For rigid assemblies, membership can span several disconnected islands. Assign the plate, its bolts and sliding trim to the appropriate moving link. Map vertices by adjacency, distance along the identified branch and the joint plane. Pure nearest-bone assignment can pull a fingertip, lip, or overlapping plate onto a nearby sibling. Use automatic weights as a starting point only when they suit the surface, then correct the joints and check both sides.

For a flexible digit or tail, order existing vertices from socket to apex. On a regular span, use existing edge loops or rows. Include UV-split duplicates at the same station. On irregular triangulation, follow connected surface neighborhoods within that branch and project the selected vertices onto its centerline to get a continuous distance. Normalize adjacent-bone weights per vertex. Give a fixed rim full weight on its mount and the apex full weight on its end link. For an end with only base and cap vertices, a single pivoting link can move the entire tip. Multiple bend points require suitable vertices between them.

[ring_weights.py](../scripts/ring_weights.py) handles regular sections. Supply existing base-to-tip vertex index lists and the row at each joint. For example, a seven-row finger with two bones meeting at row 3 uses the following call in Blender.

```python
import runpy

bind = runpy.run_path(str(skill_dir / "scripts" / "ring_weights.py"))["bind_flex_rings"]
bind(mesh, rig, rows, joint_rows=[0, 3, 6], bone_names=["Digit base.L", "Digit end.L"],
     socket_bone="Palm.L")
```

Omit `socket_bone` when the base turns with the first link. The helper checks conflicting locked weights before writing and edits deform-group assignments only on the supplied rows. It localizes shared mesh data for an instance-specific edit. Review shape-key drivers and intended instance sharing when that applies. Give new deform bones distinct names from existing modifier or shape-key masks. For a masked or multi-armature skin, identify which modifier owns the affected vertices before redistributing their weights.

Add or reuse an Armature modifier targeting the intended rig. Preserve the existing stack and parenting behavior. Convert a mesh-local point to the rig's edit space with `rig.matrix_world.inverted() @ (mesh.matrix_world @ point)`. This handles rotated parents and non-unit object scale. Use the bind geometry for vertex indices and neutral bone placement. For an inherited rig, record earlier action or NLA samples before editing its rest data or adding a solver.

## Compare the input and rigged mesh

Open a .blend working copy of the supplied asset. For interchange files, import once and save that starting state in scratch space. Record each original object by name before rigging. Compare the saved result in the same Blender version. The comparison uses the recorded scene, view layer and frame, with optional scene or view-layer overrides.

```text
blender --background --factory-startup "input.blend" --python-exit-code 1 --python "<skill>/scripts/mesh_snapshot.py" -- --record "input.npz" --mesh "Body" --mesh "Fork"
blender --background --factory-startup "rigged.blend" --python-exit-code 1 --python "<skill>/scripts/mesh_snapshot.py" -- --compare "input.npz"
```

The snapshot compares original vertex coordinates and connectivity, material slots and face assignments, UVs, vertex colors, face smoothing, custom normals, and shape-key geometry. It also measures the maximum displacement of corresponding evaluated vertices in world space. Its default tolerance accounts for part size and floating-point precision at the mesh's world position. Use `--frame` while recording additional keyed samples and `--tolerance` for a particular world-unit limit when comparing. Use the same shape-key and modifier state on each side. For a procedural mesh with changing evaluated vertex order, use stable surface landmarks for the pose comparison. Inspect material appearance, image links and shape-key animation separately where authored.

## Audit the binding and drag a tip

Run [audit_mesh_rig.py](../scripts/audit_mesh_rig.py) on the rigged file. Pass the names of all expected moving mesh objects so the check catches a missing binding. It checks normalized deform weights, respects the Armature modifier's affected region, and recognizes rigid bone-parented attachments. By default it verifies that skinning is enabled for both the viewport and rendering. Use `--viewport-only` for an intentionally viewport-only skin. If the report names a different render modifier, verify its masks and motion in the render configuration. The script also reports targeted IK and inherited targetless IK. For specialized deformers, use their actual evaluated motion as the test.

```text
blender --background --factory-startup "rigged.blend" --python-exit-code 1 --python "<skill>/scripts/audit_mesh_rig.py" -- --rig "Creature Rig" --mesh "Body" --mesh "Fork" --probes "drags.json"
```

For `--probes`, select one evaluated apex vertex or a set whose centroid lies at the control head. Pick a reachable sideways drag in world units. Use stable evaluated indices and choose a small tolerance relative to the displacement. List the fixed socket and opposing tip where those vertices should stay in place. Replace the example indices and dimensions with measurements from the asset.

```json
{
  "probes": [
    {
      "control": "Tip IK.L",
      "delta_world": [-0.018, 0.009, 0.012],
      "tolerance": 0.0005,
      "tip": {"mesh": "Fork", "verts": [87]},
      "fixed": [{"mesh": "Fork", "verts": [0, 92]}]
    }
  ]
}
```

The probe moves and restores the control in memory. It checks control displacement, visible tip tracking, fixed vertices and reset. For a one-link swivel, choose a displacement whose destination lies on the reachable arc. For a free aiming handle, check direction and link length separately.

## Exercise the animator's controls

Check the anatomy map against the evaluated surface. A mesh can pass a weight audit even if the whole hand follows one bone and every finger is immobile. For each applicable region, check both the intended movement and a nearby region that should stay still.

| Pose | What to verify |
| --- | --- |
| Turn the chest, nod and open the jaw | The movement follows the intended joints. The cranium and upper teeth stay with the head when only the jaw rotates. |
| Reach, rotate the palm, oppose the thumb and curl individual digits | The elbow bends predictably. Fingertips follow the turned hand and retain their local offsets. An isolated digit leaves neighboring digits still. |
| Shift weight over planted feet, then lift one paw or roll onto the toes | Measure the visible support point against the ground. Check the knee, hock and elbow from the side. The other planted limbs keep their contacts. |
| Spread and fold each wing, then adjust a local feather or tip | Check the root, folding joints, fan and any membrane from above and behind. A local adjustment leaves the opposite wing and independent arms undisturbed. |

- Drag each requested endpoint from neutral and from a broad pose. Check its socket, an opposing branch and the visible tip. Observe a deep bend on organic joints and verify that hard parts retain their shape. For an out-of-reach drag, check the intended stop or extension.
- Move a wrist or fork after offsetting a fine tip, and move the body over planted feet where applicable. Check that the local target rides the intended parent. For established FK, reset new tip offsets and replay the earlier poses.
- Try the actual controls in Pose Mode. In headless Blender, make the armature active, select only the intended pose bone, and run `bpy.ops.transform.translate("EXEC_DEFAULT", value=delta, orient_type="GLOBAL")` in the existing background context. A 3D Viewport area override can crash Blender 4.2 in background mode. Confirm the operator finishes and measure the mesh motion. This catches selection and transform-lock problems that direct channel assignments can miss.
- On a scratch copy, insert two transform keys, step between them, then reopen to verify playback. Try `Alt+G` and `Alt+R` and any rig-specific reset properties. In the handoff, give exact control names and the shortest sequence from opening the file to reaching the first pose.
