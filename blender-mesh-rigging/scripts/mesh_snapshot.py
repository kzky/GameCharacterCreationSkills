"""Compare the supplied Blender mesh data and its evaluated surface before and after rigging."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np


def values(items, prop, width, dtype):
    flat = np.empty(len(items) * width, dtype=dtype)
    if flat.size:
        items.foreach_get(prop, flat)
    return flat


def digest(items, prop, width=1, dtype=np.int32):
    return hashlib.sha256(values(items, prop, width, dtype).tobytes()).hexdigest()


def surface_data(obj):
    mesh = obj.data
    keys = mesh.shape_keys
    return {
        "base positions": digest(mesh.vertices, "co", 3, np.float32),
        "edges": digest(mesh.edges, "vertices", 2),
        "loop vertices": digest(mesh.loops, "vertex_index"),
        "loop edges": digest(mesh.loops, "edge_index"),
        "face starts": digest(mesh.polygons, "loop_start"),
        "face sizes": digest(mesh.polygons, "loop_total"),
        "face materials": digest(mesh.polygons, "material_index"),
        "material slots": [[s.link, s.material.name_full if s.material else None] for s in obj.material_slots],
        "smooth faces": digest(mesh.polygons, "use_smooth", dtype=np.bool_),
        "custom normals": digest(mesh.corner_normals, "vector", 3, np.float32) if mesh.has_custom_normals else None,
        "UV layers": [
            [uv.name, uv.active, uv.active_render, digest(uv.uv, "vector", 2, np.float32)]
            for uv in mesh.uv_layers
        ],
        "color attributes": [
            [c.name, c.domain, c.data_type, digest(c.data, "color", 4, np.float32)]
            for c in mesh.color_attributes
        ],
        "shape key mode": keys.use_relative if keys else None,
        "shape keys": [
            [key.name, key.relative_key.name if key.relative_key else None, key.vertex_group,
             key.interpolation, digest(key.data, "co", 3, np.float32)]
            for key in keys.key_blocks
        ] if keys else [],
    }


def evaluated_points(obj, graph):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        local = values(mesh.vertices, "co", 3, np.float32).reshape(-1, 3)
        matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
        return local @ matrix[:3, :3].T + matrix[:3, 3]
    finally:
        evaluated.to_mesh_clear()


def mesh_in_layer(name):
    obj = bpy.context.view_layer.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise ValueError(f"Expected original mesh {name!r} in the active view layer")
    return obj


def record(args):
    if not args.mesh:
        raise ValueError("Use --mesh for each supplied mesh to record")
    scene = bpy.context.scene
    if args.frame is not None:
        scene.frame_set(args.frame)
    graph = bpy.context.evaluated_depsgraph_get()
    objects = {}
    arrays = {}
    for i, name in enumerate(dict.fromkeys(args.mesh)):
        obj = mesh_in_layer(name)
        slot = f"points_{i}"
        arrays[slot] = evaluated_points(obj, graph)
        objects[name] = {"data": surface_data(obj), "array": slot}
    meta = {"scene": scene.name, "frame": scene.frame_current, "subframe": scene.frame_subframe,
            "layer": bpy.context.view_layer.name, "objects": objects}
    np.savez_compressed(args.record, metadata=json.dumps(meta), **arrays)
    print(f"Recorded {len(objects)} original meshes at frame {scene.frame_current} in {args.record}")


def compare(args):
    if args.mesh or args.frame is not None:
        raise ValueError("Compare uses the mesh names and frame from the recorded snapshot")
    with np.load(args.compare, allow_pickle=False) as archive:
        meta = json.loads(archive["metadata"].item())
        window = bpy.context.window
        scene = bpy.data.scenes[args.scene or meta["scene"]]
        if window.scene != scene:
            window.scene = scene
        layer = scene.view_layers[args.view_layer or meta["layer"]]
        if window.view_layer != layer:
            window.view_layer = layer
        window.scene.frame_set(meta["frame"], subframe=meta["subframe"])
        graph = bpy.context.evaluated_depsgraph_get()
        for name, saved in meta["objects"].items():
            obj = mesh_in_layer(name)
            current = surface_data(obj)
            changed = [k for k, v in saved["data"].items() if current[k] != v]
            if changed:
                raise ValueError(f"{name}: source mesh data changed in {', '.join(changed)}")
            before = archive[saved["array"]]
            after = evaluated_points(obj, graph)
            if before.shape != after.shape:
                raise ValueError(f"{name}: evaluated vertex count changed from {len(before)} to {len(after)}")
            span = np.linalg.norm(np.ptp(before, axis=0)) if len(before) else 0.0
            # Small parts away from the origin also accumulate Blender's world-transform roundoff.
            magnitude = np.max(np.abs(before)) if len(before) else 0.0
            world_roundoff = 3.0 * float(np.spacing(np.float32(magnitude)))
            tolerance = args.tolerance if args.tolerance is not None else max(1e-8, span * 1e-6, world_roundoff)
            delta = np.linalg.norm(after - before, axis=1)
            error = float(delta.max()) if len(delta) else 0.0
            if not math.isfinite(error) or error > tolerance:
                raise ValueError(f"{name}: max world vertex displacement {error:.7g} exceeds {tolerance:.7g}")
            print(f"{name}: {len(before)} evaluated vertices, source data match, max world displacement {error:.7g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", type=Path, help="write a scratch .npz baseline")
    mode.add_argument("--compare", type=Path, help="compare against a recorded .npz baseline")
    parser.add_argument("--mesh", action="append", help="original mesh object name, repeat when recording")
    parser.add_argument("--scene", help="scene containing the supplied meshes")
    parser.add_argument("--view-layer", help="view layer containing the supplied meshes")
    parser.add_argument("--frame", type=int, help="frame to record, default is the stored frame")
    parser.add_argument("--tolerance", type=float, help="absolute world-unit limit for evaluated vertex displacement")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if args.tolerance is not None and (not math.isfinite(args.tolerance) or args.tolerance < 0):
        parser.error("Use a finite, nonnegative tolerance")
    if args.record:
        if args.record.suffix.lower() != ".npz":
            parser.error("Use an .npz path for the scratch snapshot")
        window = bpy.context.window
        if args.scene:
            window.scene = bpy.data.scenes[args.scene]
        if args.view_layer:
            window.view_layer = window.scene.view_layers[args.view_layer]
        record(args)
    else:
        compare(args)


if __name__ == "__main__":
    main()
