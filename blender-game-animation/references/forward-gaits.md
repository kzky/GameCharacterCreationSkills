# Measure forward movement

Check each requested forward cycle on a scratch copy. Select the Action and slot, set the actual scene frame range and isolate the NLA and companion tracks that belong to the clip. The checker samples the scene as saved, including drivers and multi-object rigs. For an in-place version, first verify zero net translation, then restore controller travel and orientation on a temporary parent with the original timing. Run the direction check on that moving version.

## Measure travel for every movement mode

Choose the intended `--forward` from the subject's facing and planned path in world space before measuring the clip. Deriving it from the measured root displacement would hide direction errors. Pick the bone that carries the subject or omit `--root-bone` for armature-object travel. Distances use Blender world units. The default `--up` is world +Z.

- **Surface travel** uses `--space planar` (the default). Supply the support normal as `--up`. The checker projects forward and net motion onto that plane to measure speed and heading. Inspect height separately.
- **Free travel** uses `--space 3d` even for level flight. The checker keeps the full forward vector and measures the angle between it and net 3D displacement. Both lateral and vertical deviations from the intended line affect this angle. Use `--forward 0 -3 4` for a climb of four units per three toward −Y. For travel parallel to up, the checker picks a perpendicular side axis and reports it as `side_world_unit_vector`.

Run [check_forward_cycle.py](../scripts/check_forward_cycle.py) in background mode. Replace the example file, rig, bone, frames, direction and tolerances with the actual values.

```sh
blender -b "move-check.blend" --python-exit-code 1 --python "/path/to/check_forward_cycle.py" -- --rig Rig --root-bone root --frames 1 25 --space planar --forward 0 -1 0 --min-travel 0.15 --max-side 0.025
blender -b "flight-check.blend" --python-exit-code 1 --python "/path/to/check_forward_cycle.py" -- --rig Rig --root-bone root --frames 1 49 --space 3d --forward 0 -1 0
```

- `--scene` selects a named scene. `--step` defaults to half a frame. The interval includes both endpoints. A cycle keyed from 1 to 25 at 24 fps lasts one second.
- Confirm the JSON report identifies the expected Action, slot and enabled NLA tracks, strips and ranges. For a bone root, compare the reported bone travel in the initial armature frame with total travel to spot object motion masking a stationary bone.
- Stationary, backward or off-axis net travel fails. The heading tolerance defaults to five degrees. Set `--max-heading`, `--min-travel` and `--max-side` as needed. The last option limits the largest excursion along the side axis. Inspect `net_vertical_travel` and `max_vertical_excursion` along the supplied up axis. A temporary rise can be intentional. Review the entire path against a fixed world reference.
- Group results by locomotion mode and compare `forward_speed_per_second` on the same intended axis within each pair. Require positive travel for each clip and a higher speed for **Fast move forward** than its own **Move forward** companion when available. A longer cycle can travel farther while moving more slowly. Review the body mechanics at gameplay speed.

## Check the visible mechanics

Only measure slip when the same surface point should stay fixed in world space. For flight, swimming or continuous sliding, omit both `--plant` and `--max-slip` unless a genuine stationary contact occurs. The checker measures root travel and specified plants. It cannot judge lift, propulsion or surface contact from the root alone.

- **Planted contact.** Select a vertex on the visible contact patch in Mesh Edit Mode, such as a sole, pad or anchored body segment. In Object Mode run `[v.index for v in bpy.context.active_object.data.vertices if v.select]` in Blender’s Python Console. Verify the index on the evaluated mesh, especially if modifiers change topology. Start another interval when support shifts to a different patch.
- Append `--plant Body 142 3 8 --max-slip 0.002` to the surface example to measure vertex 142 of Body during scene frames 3–8. Repeat `--plant MESH VERTEX FIRST LAST` for other stationary intervals. Choose a tolerance appropriate to the scale. In both modes `--max-slip` limits drift perpendicular to `--up`. Inspect each plant’s vertical excursion separately for loss of contact or penetration. Check the worst slip frame, correct root speed, timing or IK space and resample as needed.
- **Moving contact.** Follow several points along the body or contact surface. Check how the contact region moves relative to the terrain. For a slither, watch the bends pass down the body and check for unintended gaps, penetration or rigid skating. Allow the sliding the motion requires.
- **Free movement.** Track the leading mass and the parts generating thrust or balance against a fixed world reference. Check the phase of strokes, glides or body waves, the resulting path and any unintended altitude drift.
- **Combined propulsion.** Inspect the timing of each contribution against the same root path. For example, in a wing-assisted run, check that push-off and downstroke agree, contacts release cleanly and the recovery clears the ground. Measure slip only during the planted intervals.

Play two connected cycles, adding the full `root_displacement_world` vector to the second. Compare local pose and velocity across the seam. Count the matching closing pose once in playback or a sprite sequence. The report gives the net offset. Save the evaluated root curve separately when the in-place or sprite version needs timed offsets.
