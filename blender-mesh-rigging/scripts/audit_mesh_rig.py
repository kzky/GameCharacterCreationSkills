"""Audit the bindings and draggable endpoints of the supplied Blender meshes."""

import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def require(condition, message):
    if not condition:
        raise ValueError(message)


def bone_parented(obj, rig):
    return obj.parent == rig and obj.parent_type == "BONE"


def audit_mesh(obj, rig, deform_names, tolerance, *, require_render=True):
    modifiers = [m for m in obj.modifiers if m.type == "ARMATURE" and m.object == rig]
    active = [m for m in modifiers if m.show_viewport]
    if not active and bone_parented(obj, rig):
        require(obj.parent_bone in rig.data.bones, f"{obj.name}: unresolved bone parent {obj.parent_bone!r}")
        return {"binding": "bone parent", "bone": obj.parent_bone}, set()
    require(len(active) == 1 and active[0].use_vertex_groups,
            f"{obj.name}: expected one enabled vertex-group Armature modifier targeting {rig.name}")
    mod = active[0]
    render_modifiers = [m.name for m in modifiers if m.show_render and m.use_vertex_groups]
    require(render_modifiers or not require_render,
            f"{obj.name}: no render-enabled vertex-group Armature modifier targeting {rig.name}")
    mask = None
    if mod.vertex_group:
        mask = obj.vertex_groups.get(mod.vertex_group)
        require(mask is not None, f"{obj.name}: missing modifier mask {mod.vertex_group!r}")
    skin_indices = {group.index for group in obj.vertex_groups if group.name in deform_names}
    used = set()
    invalid = 0
    examples = []
    checked = 0
    for vert in obj.data.vertices:
        if mask is not None:
            value = next((g.weight for g in vert.groups if g.group == mask.index), 0.0)
            if (1.0 - value if mod.invert_vertex_group else value) <= 0.0:
                continue
        checked += 1
        weights = [g for g in vert.groups if g.group in skin_indices and g.weight != 0.0]
        total = sum(g.weight for g in weights)
        if any(not math.isfinite(g.weight) or g.weight < 0.0 for g in weights) or abs(total - 1.0) > tolerance:
            invalid += 1
            if len(examples) < 5:
                examples.append((vert.index, round(total, 6)))
        used.update(g.group for g in weights)
    require(not invalid, f"{obj.name}: {invalid} vertices have invalid deform weights. Examples (index, sum) {examples}")
    require(checked > 0, f"{obj.name}: no vertices covered by this binding")
    result = {"binding": "vertex groups", "checked_vertices": checked, "mesh_vertices": len(obj.data.vertices),
              "viewport_modifier": mod.name, "render_modifiers": render_modifiers}
    if mask is not None:
        result["mask"] = mask.name
    return result, {obj.vertex_groups[index].name for index in used}


def ik_counts(rig, graph):
    constraints = [
        (bone, con) for bone in rig.evaluated_get(graph).pose.bones
        for con in bone.constraints if con.type == "IK" and not con.mute
    ]
    active = 0
    targetless = []
    for bone, con in constraints:
        if con.target is None:
            targetless.append(bone.name)
            continue
        if con.target.type == "ARMATURE" and con.subtarget:
            require(con.subtarget in con.target.pose.bones, f"{bone.name}: missing IK bone {con.subtarget}")
        if con.influence > 0.0:
            require(con.is_valid, f"{bone.name}: invalid active IK constraint {con.name}")
            active += 1
    return len(constraints) - len(targetless), active, targetless


def world_points(marker, meshes, graph):
    name, indices = marker["mesh"], marker["verts"]
    require(name in meshes, f"{name}: witness mesh is outside the audited set")
    evaluated = meshes[name].evaluated_get(graph)
    data = evaluated.to_mesh()
    try:
        require(indices and all(type(i) is int and 0 <= i < len(data.vertices) for i in indices),
                f"{name}: supply valid evaluated vertex indices for each witness")
        return [evaluated.matrix_world @ data.vertices[i].co for i in indices]
    finally:
        evaluated.to_mesh_clear()


def centroid(points):
    return sum(points, Vector((0, 0, 0))) / len(points)


def measure_probe(probe, rig, meshes):
    name = probe["control"]
    pb = rig.pose.bones.get(name)
    require(pb is not None and not pb.bone.use_deform, f"{name}: expected a non-deforming pose control")
    delta = Vector(probe["delta_world"])
    epsilon = float(probe["tolerance"])
    require(len(delta) == 3 and all(math.isfinite(v) for v in delta)
            and math.isfinite(epsilon) and 0.0 < 2.0 * epsilon < delta.length,
            f"{name}: use a finite world displacement greater than twice the positive tolerance")
    original = pb.location.copy()

    def update():
        rig.update_tag()
        bpy.context.view_layer.update()
        return bpy.context.evaluated_depsgraph_get()

    def sample():
        graph = update()
        evaluated = rig.evaluated_get(graph)
        head = evaluated.matrix_world @ evaluated.pose.bones[name].head
        tip = centroid(world_points(probe["tip"], meshes, graph))
        fixed = [v for mark in probe.get("fixed", []) for v in world_points(mark, meshes, graph)]
        return head, tip, fixed

    head0, tip0, fixed0 = sample()
    require((tip0 - head0).length <= epsilon, f"{name}: mesh witness misses the control at the starting pose")
    # Convert a world displacement to the control's local location channels, including its parent frame.
    start = pb.matrix.copy()
    moved = start.copy()
    moved.translation += rig.matrix_world.inverted().to_3x3() @ delta
    def local_translation(matrix):
        return rig.convert_space(pose_bone=pb, matrix=matrix, from_space="POSE", to_space="LOCAL").translation

    try:
        pb.location = original + local_translation(moved) - local_translation(start)
        head, tip, fixed = sample()
        errors = {
            "handle": (head - (head0 + delta)).length,
            "tip": (tip - head).length,
            "fixed": max(((a - b).length for a, b in zip(fixed, fixed0)), default=0.0),
        }
    finally:
        pb.location = original
        update()
    restored_head, restored_tip, restored_fixed = sample()
    errors["restore"] = max(
        (restored_head - head0).length, (restored_tip - tip0).length,
        max(((a - b).length for a, b in zip(restored_fixed, fixed0)), default=0.0),
    )
    require(max(errors.values()) <= epsilon, f"{name}: world errors {errors} exceed tolerance {epsilon}")
    return {"control": name, "max_world_error": max(errors.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", help="scene name (default: active scene)")
    parser.add_argument("--view-layer", help="view layer within the scene")
    parser.add_argument("--rig", help="armature name (default: the sole armature in the view layer)")
    parser.add_argument("--mesh", action="append", help="name of an expected bound mesh, repeat for each object")
    parser.add_argument("--probes", type=Path, help="JSON file with reachable mesh endpoint drags")
    parser.add_argument("--viewport-only", action="store_true", help="allow an intentionally viewport-only binding")
    parser.add_argument("--weight-tolerance", type=float, default=1e-4)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    require(0.0 <= args.weight_tolerance < 1.0, "Weight tolerance must lie in [0, 1)")
    window = bpy.context.window
    if args.scene:
        window.scene = bpy.data.scenes[args.scene]
    if args.view_layer:
        window.view_layer = window.scene.view_layers[args.view_layer]
    layer = bpy.context.view_layer
    arms = [obj for obj in layer.objects if obj.type == "ARMATURE"]
    rig = layer.objects.get(args.rig) if args.rig else (arms[0] if len(arms) == 1 else None)
    require(rig is not None and rig.type == "ARMATURE", "Choose an armature in this view layer with --rig")
    if args.mesh:
        meshes = {}
        for name in args.mesh:
            obj = layer.objects.get(name)
            require(obj is not None and obj.type == "MESH", f"{name}: expected a mesh in this view layer")
            meshes[name] = obj
    else:
        meshes = {
            obj.name: obj for obj in layer.objects if obj.type == "MESH"
            and (bone_parented(obj, rig) or any(mod.type == "ARMATURE" and mod.object == rig for mod in obj.modifiers))
        }
    require(meshes, f"{rig.name}: no bound meshes found")
    layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    deform = {b.name for b in rig.data.bones if b.use_deform}
    by_mesh = {}
    used = set()
    for obj in meshes.values():
        binding, weights = audit_mesh(obj, rig, deform, args.weight_tolerance, require_render=not args.viewport_only)
        by_mesh[obj.name] = binding
        used.update(weights)
    configured, active, targetless = ik_counts(rig, graph)
    report = {
        "scene": window.scene.name, "rig": rig.name, "meshes": len(meshes),
        "bindings": by_mesh,
        "weighted_deform_bones": len(used),
        "deform_bones_without_skin_weights": sorted(deform - used),
        "configured_target_ik": configured, "active_target_ik": active, "targetless_ik_bones": targetless,
        "tip_probes": [],
    }
    if args.probes:
        probes = json.loads(args.probes.read_text(encoding="utf-8-sig"))["probes"]
        require(isinstance(probes, list) and probes, "Supply one or more tip probes")
        report["tip_probes"] = [measure_probe(probe, rig, meshes) for probe in probes]
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
