"""Skin existing cross-sections of a Blender mesh using adjacent deform bones."""

import math

from mathutils import Vector


def bind_flex_rings(mesh, rig, rings, joint_rows, bone_names, blend_fraction=0.35, *, socket_bone=None):
    """Skin ordered base-to-tip rows. Return the bone/weight pairs for each row.

    Each row is a collection of unique mesh vertex indices (an apex may be one).
    joint_rows names the socket, each internal joint, and the final row by index.
    bone_names lists one deform bone per interval. An optional socket_bone holds
    the first row on a separate mount. Other regions, non-deforming groups and
    locked weights keep their assignments. Call in Object Mode and add the Armature modifier
    as part of the mesh's regular binding.
    """
    if mesh.type != "MESH" or rig.type != "ARMATURE" or mesh.mode != "OBJECT":
        raise ValueError("Pass a mesh in Object Mode and its armature")
    rows = [tuple(row) for row in rings]
    joints = tuple(joint_rows)
    bones = tuple(bone_names)
    if len(rows) < 2 or not bones or len(joints) != len(bones) + 1:
        raise ValueError("Supply at least two rows and one bone per joint interval")
    if any(type(i) is not int for i in joints) or joints[0] != 0 or joints[-1] != len(rows) - 1:
        raise ValueError("Use integer joint rows, starting at the first row and ending at the last")
    if any(a >= b for a, b in zip(joints, joints[1:])):
        raise ValueError("Joint rows must increase from socket to tip")
    if not 0.0 < blend_fraction <= 0.5:
        raise ValueError("Use a blend fraction in (0, 0.5]")
    influences = bones if socket_bone is None else (socket_bone, *bones)
    if len(set(influences)) != len(influences) or any(
        name not in rig.data.bones or not rig.data.bones[name].use_deform for name in influences
    ):
        raise ValueError("Use distinct, existing deform bones for each interval and the optional mount")

    vertices = mesh.data.vertices
    touched = [index for row in rows for index in row]
    if not all(rows) or any(type(i) is not int or i < 0 or i >= len(vertices) for i in touched):
        raise ValueError("Each row needs valid mesh vertex indices")
    if len(set(touched)) != len(touched):
        raise ValueError("A mesh vertex can occur in only one row")

    # Measure row spacing in world space so uneven sampling and object scale are respected.
    centers = [
        mesh.matrix_world @ (sum((vertices[i].co for i in row), Vector((0, 0, 0))) / len(row))
        for row in rows
    ]
    stations = [0.0]
    for a, b in zip(centers, centers[1:]):
        step = (b - a).length
        if not math.isfinite(step) or step <= 0.0:
            raise ValueError("Combine vertices at the same cross-section into a single row")
        stations.append(stations[-1] + step)
    pivots = [stations[row] for row in joints]
    result = []
    link = 0
    for distance in stations:
        if socket_bone is not None and distance == 0.0:
            result.append([(socket_bone, 1.0)])
            continue
        if socket_bone is not None and distance < blend_fraction * pivots[1]:
            t = distance / (blend_fraction * pivots[1])
            smooth = t * t * (3.0 - 2.0 * t)
            result.append([(socket_bone, 1.0 - smooth), (bones[0], smooth)])
            continue
        while link + 1 < len(bones) and distance > pivots[link + 1]:
            link += 1
        weights = [(bones[link], 1.0)]
        # Only the two joints bordering the current link can influence this station.
        for joint in (link, link + 1):
            if joint == 0 or joint == len(bones):
                continue
            pivot = pivots[joint]
            radius = blend_fraction * min(pivot - pivots[joint - 1], pivots[joint + 1] - pivot)
            if abs(distance - pivot) < radius:
                t = 0.5 + 0.5 * (distance - pivot) / radius
                smooth = t * t * (3.0 - 2.0 * t)
                weights = [(bones[joint - 1], 1.0 - smooth), (bones[joint], smooth)]
                break
        result.append(weights)

    deform_names = {bone.name for bone in rig.data.bones if bone.use_deform}
    locked = {group.index: group.name for group in mesh.vertex_groups
              if group.name in deform_names and group.lock_weight}
    if locked:
        locked_names = set(locked.values())
        for row, weights in zip(rows, result):
            wanted = {name: value for name, value in weights if name in locked_names}
            for index in row:
                actual = {locked[g.group]: g.weight for g in vertices[index].groups if g.group in locked}
                for name in actual.keys() | wanted.keys():
                    if abs(actual.get(name, 0.0) - wanted.get(name, 0.0)) > 1e-6:
                        raise ValueError(f"Weight on vertex {index} would change locked group {name!r}")

    # Skin weights live on the mesh datablock. Isolate an instance before changing them.
    if mesh.data.users > 1:
        mesh.data = mesh.data.copy()
    for group in mesh.vertex_groups:
        if group.name in deform_names and not group.lock_weight:
            group.remove(touched)
    groups = {
        name: mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name) for name in influences
    }
    for row, weights in zip(rows, result):
        for name, value in weights:
            if not groups[name].lock_weight:
                groups[name].add(row, value, "REPLACE")
    return result
