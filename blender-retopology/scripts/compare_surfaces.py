"""Measure corresponding evaluated Blender surfaces in world space.

Choose direct mesh or legacy curve objects under a subject collection in each
file's active scene and view layer. Objects pair by exact name. A whole-subject
run requires identical part names. Restrict both sides with repeated --object
for local checks. Realize instances or supply equivalent named inspection
objects on disposable copies. Shader displacement is outside this evaluator.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


NON_SURFACE = {'ARMATURE', 'CAMERA', 'EMPTY', 'LIGHT', 'LIGHT_PROBE', 'LATTICE', 'SPEAKER'}
COUNT_KEYS = ('editable_mesh_faces', 'evaluated_faces', 'evaluated_triangles')


def open_subject(path, collection, selected, frame):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()))
    scene = bpy.context.scene
    if frame is not None:
        scene.frame_set(frame)
    layer = bpy.context.view_layer
    if not bpy.data.collections.get(collection) and scene.collection.name != collection:
        raise ValueError(f'{path.name}: no collection named {collection!r}')
    candidates = {}

    def visit(branch, inside=False, view_enabled=True):
        if branch.exclude or branch.collection.hide_render:
            return
        inside = inside or branch.collection.name == collection
        view_enabled = view_enabled and not (branch.hide_viewport or branch.collection.hide_viewport)
        if inside:
            for obj in branch.collection.objects:
                if not obj.hide_render and (not selected or obj.name in selected):
                    candidates[obj] = candidates.get(obj, False) or view_enabled
        for child in branch.children:
            visit(child, inside, view_enabled)

    visit(layer.layer_collection)
    objects = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for obj, visible in candidates.items():
        if obj.instance_type != 'NONE' or obj.particle_systems:
            raise ValueError(f'{obj.name}: realize instances on a disposable inspection copy.')
        if obj.type in NON_SURFACE:
            continue
        if obj.type not in {'MESH', 'CURVE'}:
            raise ValueError(f'{obj.name}: provide a named mesh equivalent for {obj.type}.')
        if not visible or obj.hide_viewport or obj.hide_get():
            raise ValueError(f'{obj.name}: enable matching viewport evaluation on an inspection copy.')
        for mod in obj.modifiers:
            levels_differ = mod.type in {'SUBSURF', 'MULTIRES'} and mod.levels != mod.render_levels
            if mod.show_render != mod.show_viewport or (mod.show_render and levels_differ):
                raise ValueError(f'{obj.name} / {mod.name}: match viewport and render evaluation.')
        if obj.type == 'CURVE' and obj.data.render_resolution_u not in {0, obj.data.resolution_u}:
            raise ValueError(f'{obj.name}: match render and viewport curve resolution.')
        objects[obj.name] = obj
    for occurrence in graph.object_instances:
        if not occurrence.is_instance or not occurrence.parent or occurrence.parent.original not in candidates:
            continue
        owner = occurrence.parent.original
        # Blender can emit a bevelled legacy curve's own mesh as a synthetic instance.
        if owner.type == 'CURVE' and occurrence.object.original == owner and occurrence.object.type == 'MESH':
            continue
        raise ValueError(f'{owner.name}: realize generated instances on a disposable inspection copy.')
    missing = set(selected) - objects.keys()
    if missing:
        raise ValueError(f'{path.name}: missing requested surfaces in enabled collection: {sorted(missing)}')
    if not objects:
        raise ValueError(f'{path.name}: no enabled surfaces under {collection!r} on layer {layer.name!r}')
    meta = dict(file=str(path.resolve()), collection=collection, scene=scene.name,
                view_layer=layer.name, frame=scene.frame_current, subframe=scene.frame_subframe)
    return graph, objects, meta


def surface(obj, graph):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        if mesh is None or not mesh.polygons:
            raise ValueError(f'{obj.name}: no evaluated polygon surface.')
        vertices = np.empty((len(mesh.vertices), 3), dtype=np.float32)
        mesh.vertices.foreach_get('co', vertices.ravel())
        matrix = np.asarray(evaluated.matrix_world)
        vertices = vertices @ matrix[:3, :3].T + matrix[:3, 3]
        mesh.calc_loop_triangles()
        faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
        mesh.loop_triangles.foreach_get('vertices', faces.ravel())
        triangles = vertices[faces]
        areas = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0],
                                        triangles[:, 2] - triangles[:, 0]), axis=1) / 2
        if not np.isfinite(areas).all() or areas.sum() <= 0:
            raise ValueError(f'{obj.name}: nonfinite or zero-area evaluated surface.')
        positive = areas > 0
        coords = triangles[positive].reshape(-1, 3)
        stats = dict(object_type=obj.type, area_BU2=float(areas.sum()),
                     bounds_BU=[coords.min(axis=0).tolist(), coords.max(axis=0).tolist()],
                     editable_mesh_faces=len(obj.data.polygons) if obj.type == 'MESH' else 0,
                     evaluated_faces=len(mesh.polygons), evaluated_triangles=len(faces))
        return (vertices, faces[positive], areas[positive]), stats
    finally:
        evaluated.to_mesh_clear()


def sample_distances(origin, target, samples, rng):
    vertices, faces, areas = origin
    indices = rng.choice(len(faces), samples, p=areas / areas.sum())
    triangles = vertices[faces[indices]]
    u, v = rng.random((2, samples, 1))
    root = np.sqrt(u)
    points = (1-root)*triangles[:, 0] + root*(1-v)*triangles[:, 1] + root*v*triangles[:, 2]
    tree = BVHTree.FromPolygons(target[0], target[1], all_triangles=True)
    distances = np.fromiter((tree.find_nearest(point)[3] for point in points), dtype=float, count=samples)
    worst = int(distances.argmax())
    report = dict(samples=samples, p95_BU=float(np.percentile(distances, 95)),
                  sampled_max_BU=float(distances[worst]), worst_sample_xyz_BU=points[worst].tolist())
    return distances, report


def area_weighted_summary(batches, reports):
    """Combine the stratified samples as an empirical CDF weighted by each surface's area."""
    distances = np.concatenate([values for values, area in batches])
    weights = np.concatenate([np.full(len(values), area / len(values)) for values, area in batches])
    order = np.argsort(distances)
    cumulative = np.cumsum(weights[order])
    index = order[np.searchsorted(cumulative, .95 * cumulative[-1])]
    worst_name = max(reports, key=lambda name: reports[name]['sampled_max_BU'])
    worst = reports[worst_name]
    return dict(samples=len(distances), p95_BU=float(distances[index]),
                sampled_max_BU=worst['sampled_max_BU'], worst_object=worst_name,
                worst_sample_xyz_BU=worst['worst_sample_xyz_BU'])


def totals(objects):
    stats = {key: sum(obj[key] for obj in objects) for key in COUNT_KEYS}
    lower, upper = np.asarray([obj['bounds_BU'] for obj in objects]).transpose(1, 0, 2)
    stats.update(objects=len(objects), extent_xyz_BU=(upper.max(axis=0) - lower.min(axis=0)).tolist())
    return stats


def compare(args):
    graph, objects, source_meta = open_subject(args.source, args.collection, args.object, args.frame)
    sources = {name: surface(obj, graph) for name, obj in objects.items()}
    graph, objects, cage_meta = open_subject(args.cage, args.cage_collection or args.collection, args.object, args.frame)
    if (source_meta['frame'], source_meta['subframe']) != (cage_meta['frame'], cage_meta['subframe']):
        raise ValueError('Saved frames differ. Pass --frame to compare both at the same frame.')
    if sources.keys() != objects.keys():
        raise ValueError(f'Object correspondence differs. Source only: {sorted(sources.keys() - objects.keys())}; '
                         f'cage only: {sorted(objects.keys() - sources.keys())}.')
    parts = {}
    forward = 'source_to_cage'
    reverse = 'cage_to_source'
    batches = {forward: [], reverse: []}
    for name in sorted(objects):
        source, source_stats = sources.pop(name)
        cage, cage_stats = surface(objects[name], graph)
        part = dict(source=source_stats, cage=cage_stats)
        for direction, origin, target in ((forward, source, cage), (reverse, cage, source)):
            key = f'{args.seed}/{direction}/{name}'.encode('utf-8')
            rng = np.random.default_rng(int.from_bytes(hashlib.sha256(key).digest()[:8], 'little'))
            distances, part[direction] = sample_distances(origin, target, args.samples, rng)
            batches[direction].append((distances, float(origin[2].sum())))
        parts[name] = part
    summary = {d: area_weighted_summary(batches[d], {n: p[d] for n, p in parts.items()}) for d in batches}
    for label, meta in [('source', source_meta), ('cage', cage_meta)]:
        meta.update(totals([p[label] for p in parts.values()]))
    return dict(source=source_meta, cage=cage_meta, seed=args.seed, samples_per_object_per_direction=args.samples,
                method='World-space corresponding-object distances. Global percentiles weight each object by its area in the sampling direction.',
                global_summary=summary, parts=parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('cage', type=Path)
    parser.add_argument('--collection', required=True, help='Exact source subject collection name, including descendants.')
    parser.add_argument('--cage-collection', help='Exact cage collection name; defaults to --collection.')
    parser.add_argument('--object', action='append', default=[], help='Restrict both files to this exact object name. Repeat for multiple parts.')
    parser.add_argument('--frame', type=int, help='Frame to evaluate in both files; defaults to their matching saved frame.')
    parser.add_argument('--samples', type=int, default=4000, help='Area-weighted samples per object, per direction.')
    parser.add_argument('--seed', type=int, default=413)
    parser.add_argument('--out', type=Path, help='Write full JSON to this path. Without it, print full JSON.')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if args.samples < 1:
        parser.error('--samples must be positive.')
    if args.out and args.out.resolve() in (args.source.resolve(), args.cage.resolve()):
        parser.error('--out must be distinct from both input Blender files.')
    report = compare(args)
    encoded = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
    if args.out:
        args.out.write_text(encoded + '\n', encoding='utf-8')
        print(json.dumps(report['global_summary'], ensure_ascii=False))
    else:
        print(encoded)


if __name__ == '__main__':
    main()
