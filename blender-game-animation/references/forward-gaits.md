# Measure a traveling gait

Start with a scratch copy set to play one complete walk or run. Select the Action and its slot, set its actual range, and isolate any NLA or companion object tracks that belong to this clip. The checker samples the scene as saved so it also works with multi-object rigs, drivers and timed NLA strips. Give scene frames for the clip and each planted interval.

Identify the forward vector from a rear landmark to a front landmark on the character in its neutral pose. Express it in **world coordinates** after object and parent transforms. The checker projects it onto the ground plane. Choose a travel bone whose motion carries the whole character. For an armature-object motion root, omit `--root-bone`.

To find a contact vertex, pose the foot at touchdown and select a single vertex on the weight-bearing patch in Mesh Edit Mode. On a dense mesh, isolate the distal foot's vertex group first. Switch to Object Mode and run `[v.index for v in bpy.context.active_object.data.vertices if v.select]` in Blender's Python Console. Confirm the index follows the visible pad in the evaluated mesh. For a modifier that changes topology, identify the index on the evaluated mesh and verify it stays on that patch throughout stance. Start a new interval if the foot rolls onto a different contact patch.

Run [check_forward_cycle.py](../scripts/check_forward_cycle.py) with Blender in background mode. Replace the example rig, bone, direction, vertex, intervals and thresholds with measurements from the actual character. All distances use Blender world units.

```sh
blender -b "walk-check.blend" --python-exit-code 1 --python "/path/to/check_forward_cycle.py" -- --rig Rig --root-bone root --frames 1 25 --forward 0 -1 0 --min-travel 0.15 --max-side 0.025 --plant Body 142 3 8 --max-slip 0.002
```

- `--scene` selects a named scene. `--up` defaults to world +Z. `--step` defaults to half a frame. The interval includes both endpoints. A cycle keyed from 1 to 25 at 24 fps lasts one second.
- The JSON report identifies the Action and slot assigned to the rig and lists its enabled NLA tracks, strips and their timeline ranges. Use these to confirm which clip played. Linked companion objects retain their saved state. The report gives signed forward travel, speed, heading error, largest sideways excursion and height change. The default heading allowance is five degrees and can be changed with `--max-heading`. Set `--min-travel` and `--max-side` to suit the designed stride and body sway. On a bone-rooted rig, the report also gives the travel contributed by the bone inside the armature, expressed in the armature's initial world frame. Inspect that figure if object motion could be masking a stationary bone.
- Repeat `--plant MESH VERTEX FIRST LAST` for each representative stance. The report gives each point's maximum horizontal slip from touchdown, vertical excursion, and worst slip frame. Set `--max-slip` to a meaningful world-space tolerance for the character's scale. Unmeasured feet still need visual review.
- A stationary, backward or off-axis gait fails the direction check. The optional distance and contact bounds also affect the exit code. Inspect the fixed-camera playback and root path for transient sideways or backward steps. If a foot slides, adjust the root speed, stance timing or IK target in its actual parent space, then sample again.

For two-cycle playback, add one cycle's displacement to the second repetition. The matching closing pose marks the boundary. Count that pose once in the playback or sprite sequence. In a requested in-place companion, check contacts with the removed travel reapplied on a temporary parent at the measured speed.
