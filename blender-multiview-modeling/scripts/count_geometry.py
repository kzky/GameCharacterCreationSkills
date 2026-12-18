"""Count subject geometry on the active Blender dependency graph.

blender -b model.blend --python-exit-code 1 -P count_geometry.py -- --collection Subject --out counts.json

Editable faces are counted per directly scoped mesh object before modifiers.
Evaluated counts include visible geometry occurrences emitted by scoped objects.
Each linked object placement counts once. Multiple collection links to the
same direct object count once. Legacy curve, text, surface and metaball
geometry is converted to mesh for evaluated totals. Other nonpolygonal
primitives, render-time microdisplacement and shader bump have no entries.
The active frame and view layer control evaluation. Set preview subdivision,
curve resolutions and procedural switches to the delivery render settings
in a working copy when using these counts on a render sheet.
Occlusion, culling and image resolution do not reduce either polygon count.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import bpy


CONVERTIBLE = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}


def scoped_objects(layer, target, inside=False):
    """Use visible paths through the active view layer and subject collection."""
    if layer.exclude or layer.hide_viewport or layer.collection.hide_viewport or layer.collection.hide_render:
        return
    inside = inside or layer.collection == target
    if inside:
        for obj in layer.collection.objects:
            if not obj.hide_render and not obj.hide_viewport and not obj.hide_get():
                yield obj
    for child in layer.children:
        yield from scoped_objects(child, target, inside)


def polygon_totals(obj):
    mesh = obj.to_mesh()
    if mesh is None:
        return (0, 0)
    try:
        mesh.calc_loop_triangles()
        return len(mesh.polygons), len(mesh.loop_triangles)
    finally:
        obj.to_mesh_clear()


def count_geometry(collection):
    layer = bpy.context.view_layer
    graph = bpy.context.evaluated_depsgraph_get()
    direct = set(scoped_objects(layer.layer_collection, collection))
    by_type = defaultdict(Counter)
    mismatches = set()
    for obj in direct:
        if obj.type == 'MESH':
            by_type['MESH']['editable_objects'] += 1
            by_type['MESH']['editable_faces'] += len(obj.data.polygons)

    for occurrence in graph.object_instances:
        evaluated = occurrence.object
        original = evaluated.original
        owner = occurrence.parent.original if occurrence.is_instance else original
        if owner not in direct or not occurrence.show_self or original.hide_render:
            continue
        if evaluated.type not in CONVERTIBLE:
            continue
        # Blender 5 may also yield a synthetic mesh occurrence for a legacy
        # curve's own bevel surface. Its curve occurrence already includes it.
        if evaluated.type == 'MESH' and original.type in {'CURVE', 'SURFACE', 'FONT', 'META'} and occurrence.is_instance:
            continue
        for mod in original.modifiers:
            levels_differ = mod.type in {'SUBSURF', 'MULTIRES'} and mod.levels != mod.render_levels
            if mod.show_render != mod.show_viewport or levels_differ:
                mismatches.add(f'{original.name} / {mod.name}')
        faces, tris = polygon_totals(evaluated)
        counts = by_type[original.type]
        counts['evaluated_occurrences'] += 1
        counts['generated_instances'] += int(occurrence.is_instance)
        counts['evaluated_faces'] += faces
        counts['evaluated_triangles'] += tris

    total = Counter()
    for values in by_type.values():
        total.update(values)
    if not total['evaluated_faces']:
        raise ValueError(f'No polygon surfaces found for {collection.name!r} in view layer {layer.name!r}.')
    return {
        'collection': collection.name,
        'view_layer': layer.name,
        'frame': bpy.context.scene.frame_current,
        'dependency_graph_mode': graph.mode,
        'totals': dict(total),
        'by_source_type': {k: dict(v) for k, v in sorted(by_type.items())},
        'modifiers_with_different_viewport_render_settings': sorted(mismatches),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collection', required=True, help='Exact subject collection name')
    parser.add_argument('--out', type=Path, help='Optional output JSON file')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    collection = bpy.data.collections.get(args.collection)
    if collection is None:
        parser.error(f'Collection {args.collection!r} is absent from this file.')
    result = json.dumps(count_geometry(collection), indent=2, ensure_ascii=False)
    if args.out:
        args.out.write_text(result + '\n', encoding='utf-8')
    print(result)


if __name__ == '__main__':
    main()
