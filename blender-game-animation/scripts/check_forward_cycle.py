"""Measure one forward movement cycle in Blender. See references/forward-gaits.md."""

import argparse
import json
import math
import sys
from dataclasses import dataclass, field

import bpy
from mathutils import Vector


def finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"Expected a finite number, got {value}")
    return number


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rig", required=True, help="Armature object in the scene")
    parser.add_argument("--root-bone", help="Omit to measure the armature object origin")
    parser.add_argument("--scene", help="Defaults to the saved active scene")
    parser.add_argument("--frames", type=finite_float, nargs=2, required=True)
    parser.add_argument("--space", choices=("planar", "3d"), default="planar",
                        help="Check travel in the support plane (default) or along the full 3D axis")
    parser.add_argument("--forward", type=finite_float, nargs=3, required=True,
                        help="Intended world direction, projected onto the plane only in planar mode")
    parser.add_argument("--up", type=finite_float, nargs=3, default=(0, 0, 1),
                        help="Support normal or up reference for height and lateral motion")
    parser.add_argument("--step", type=finite_float, default=0.5)
    parser.add_argument("--max-heading", type=finite_float, default=5.0,
                        help="Maximum angle in degrees between net travel and the intended axis")
    parser.add_argument("--min-travel", type=finite_float, default=0.0)
    parser.add_argument("--max-side", type=finite_float)
    parser.add_argument("--plant", action="append", nargs=4, default=[],
                        metavar=("MESH", "VERTEX", "FIRST", "LAST"))
    parser.add_argument("--max-slip", type=finite_float,
                        help="Maximum plant drift in the plane perpendicular to --up")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if args.frames[1] <= args.frames[0] or args.step <= 0:
        parser.error("The frame range and sample step must have positive length")
    if not 0 <= args.max_heading < 90:
        parser.error("--max-heading must be in [0, 90) degrees")
    if any(x is not None and x < 0 for x in (args.min_travel, args.max_side, args.max_slip)):
        parser.error("Distance bounds must be nonnegative")
    if args.max_slip is not None and not args.plant:
        parser.error("--max-slip requires a measured --plant interval")
    return args


def travel_axes(forward, up, space):
    forward = Vector(forward).normalized()
    up = Vector(up).normalized()
    if not forward.length or not up.length:
        raise ValueError("Forward and up must both be nonzero")
    side = up.cross(forward)
    if side.length < 1e-6:
        if space == "planar":
            raise ValueError("Planar travel needs a forward direction independent of up")
        # A vertical flight path has no unique left-right axis. Keep up for height.
        side = forward.orthogonal()
    side.normalize()
    if space == "planar":
        forward = side.cross(up).normalized()
    return forward, side, up


def scene_object(name, object_type):
    obj = bpy.context.view_layer.objects.get(name)
    if obj is None or obj.type != object_type:
        raise ValueError(f"Expected a {object_type} named {name!r} in the active view layer")
    return obj


def action_binding(owner):
    action = getattr(owner, "action", None)
    slot = getattr(owner, "action_slot", None)
    return {"action": action.name if action else None, "slot": slot.identifier if slot else None}


def describe_strip(strip):
    description = {
        "name": strip.name, "type": strip.type, "frames": [strip.frame_start, strip.frame_end],
        "extrapolation": strip.extrapolation, **action_binding(strip),
    }
    if strip.type == "META":
        description["children"] = [describe_strip(child) for child in strip.strips if not child.mute]
    return description


def rig_playback(rig):
    animation = rig.animation_data
    nla_enabled = bool(animation and animation.use_nla)
    playback = {**action_binding(animation), "nla_enabled": nla_enabled, "nla_tracks": []}
    if nla_enabled:
        solo = any(track.is_solo for track in animation.nla_tracks)
        for track in animation.nla_tracks:
            if track.mute or (solo and not track.is_solo):
                continue
            strips = [describe_strip(strip) for strip in track.strips if not strip.mute]
            playback["nla_tracks"].append({"name": track.name, "strips": strips})
    return playback


@dataclass
class Plant:
    mesh: object
    vertex: int
    first: float
    last: float
    samples: list = field(default_factory=list)

    def sample(self, frame, depsgraph):
        if self.first <= frame <= self.last:
            obj = self.mesh.evaluated_get(depsgraph)
            if self.vertex >= len(obj.data.vertices):
                raise ValueError(f"Missing vertex {self.vertex} on {obj.name} at frame {frame}")
            point = obj.matrix_world @ obj.data.vertices[self.vertex].co
            self.samples.append((frame, point))

    def report(self, up):
        touchdown = self.samples[0][1]
        slip, worst_frame, height = 0.0, self.first, 0.0
        for frame, point in self.samples:
            delta = point - touchdown
            vertical = delta.dot(up)
            horizontal = (delta - up * vertical).length
            if horizontal > slip:
                slip, worst_frame = horizontal, frame
            height = max(height, abs(vertical))
        return {"mesh": self.mesh.name, "vertex": self.vertex, "frames": [self.first, self.last],
                "max_horizontal_slip": slip, "worst_slip_frame": worst_frame,
                "max_vertical_excursion": height}


def measure(args):
    if args.scene:
        bpy.context.window.scene = bpy.data.scenes[args.scene]
    scene = bpy.context.scene
    rig = scene_object(args.rig, "ARMATURE")
    if args.root_bone and args.root_bone not in rig.pose.bones:
        raise ValueError(f"Missing bone {args.root_bone!r} on {rig.name}")

    space = getattr(args, "space", "planar")
    forward, side, up = travel_axes(args.forward, args.up, space)
    first, last = args.frames
    times = {first, last}
    times.update(first + i * args.step for i in range(1, math.ceil((last - first) / args.step)))
    plants = []
    for mesh, index, start, end in args.plant:
        plant = Plant(scene_object(mesh, "MESH"), int(index), finite_float(start), finite_float(end))
        if plant.vertex < 0 or not first <= plant.first < plant.last <= last:
            raise ValueError(f"Invalid vertex or plant range for {mesh!r}: {index}, {start}..{end}")
        plants.append(plant)
        times.update((plant.first, plant.last))

    root_path = []
    for frame in sorted(times):
        whole = math.floor(frame)
        scene.frame_set(whole, subframe=frame - whole)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = rig.evaluated_get(depsgraph)
        matrix = evaluated.matrix_world
        if args.root_bone:
            bone_head = evaluated.pose.bones[args.root_bone].head.copy()
            if frame == first:
                start_basis = matrix.to_3x3()
                start_head = bone_head
            root_path.append(matrix @ bone_head)
        else:
            root_path.append(matrix.translation.copy())
        for plant in plants:
            plant.sample(frame, depsgraph)

    start = root_path[0]
    offsets = [point - start for point in root_path]
    net = offsets[-1]
    travel = net.dot(forward)
    lateral = net.dot(side)
    off_axis = net.cross(forward).length if space == "3d" else abs(lateral)
    heading = math.degrees(math.atan2(off_axis, travel)) if travel or off_axis else None
    max_side = max(abs(offset.dot(side)) for offset in offsets)
    duration = (last - first) * scene.render.fps_base / scene.render.fps
    contacts = [plant.report(up) for plant in plants]
    checks = {"positive_forward_travel": travel > 0, "minimum_travel": travel >= args.min_travel,
              "end_heading": heading is not None and heading <= args.max_heading}
    if args.max_side is not None:
        checks["side_excursion"] = max_side <= args.max_side
    if args.max_slip is not None:
        checks["planted_contacts"] = all(p["max_horizontal_slip"] <= args.max_slip for p in contacts)
    report = {
        "scene": scene.name, "rig": rig.name, "root_bone": args.root_bone, "frames": [first, last],
        "rig_playback": rig_playback(rig),
        "samples": len(root_path), "space": space, "forward_world_unit_vector": list(forward),
        "side_world_unit_vector": list(side), "up_world_unit_vector": list(up),
        "root_displacement_world": list(net), "net_vertical_travel": net.dot(up),
        "distance_unit": "Blender world unit", "duration_seconds": duration,
        "forward_travel": travel, "forward_speed_per_second": travel / duration,
        "net_side_travel": lateral, "max_side_excursion": max_side,
        "max_vertical_excursion": max(abs(offset.dot(up)) for offset in offsets),
        "heading_error_degrees": heading,
        "plants": contacts, "checks": checks,
    }
    if args.root_bone:
        bone_travel = start_basis @ (bone_head - start_head)
        report["bone_forward_travel_in_initial_object_frame"] = bone_travel.dot(forward)
    return report


if __name__ == "__main__":
    result = measure(arguments())
    print(json.dumps(result, indent=2, allow_nan=False), flush=True)
    failed = [name for name, passed in result["checks"].items() if not passed]
    if failed:
        raise RuntimeError("Forward movement check failed: " + ", ".join(failed))
