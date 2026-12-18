"""Render five registered passes using blender-multiview-modeling, drawing editable mesh edges for wire.

Uses the parent renderer's command-line arguments and output filenames. Run in background
Blender. The four shaded passes use full evaluation. The wire pass keeps shape keys and
supported leading deformations, followed by the cage before topology-generating modifiers.
For a Mirror or Array this shows the authored side or original element. Render mixed curve
sources with the parent's renderer and label that wire as evaluated.
"""

import importlib.util
import os
from pathlib import Path
import sys

import bpy


DEFORM = {
    'ARMATURE', 'CAST', 'CORRECTIVE_SMOOTH', 'CURVE', 'DISPLACE', 'HOOK',
    'LAPLACIANDEFORM', 'LAPLACIANSMOOTH', 'LATTICE', 'MESH_CACHE', 'MESH_DEFORM',
    'SHRINKWRAP', 'SIMPLE_DEFORM', 'SMOOTH', 'SURFACE_DEFORM', 'WARP', 'WAVE',
}
GENERATE = {
    'ARRAY', 'BEVEL', 'BOOLEAN', 'BUILD', 'DECIMATE', 'EDGE_SPLIT', 'MASK',
    'MIRROR', 'MULTIRES', 'REMESH', 'SCREW', 'SKIN', 'SOLIDIFY',
    'SUBSURF', 'TRIANGULATE', 'WELD', 'WIREFRAME',
}
ATTRIBUTES = {
    'DATA_TRANSFER', 'NORMAL_EDIT', 'UV_PROJECT', 'UV_WARP', 'VERTEX_WEIGHT_EDIT',
    'VERTEX_WEIGHT_MIX', 'VERTEX_WEIGHT_PROXIMITY', 'WEIGHTED_NORMAL',
}


def parent_renderer():
    resource = Path('blender-multiview-modeling/scripts/render_passes.py')
    skills_home = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'skills'
    roots = (Path(__file__).resolve().parents[2], skills_home)
    candidates = (resource, Path('blender-multiview-sculpting/scripts/render_passes.py'))
    path = next((root / item for item in candidates for root in roots if (root / item).is_file()), None)
    if path is None:
        raise FileNotFoundError(f'Install blender-multiview-modeling to load {resource}.')
    spec = importlib.util.spec_from_file_location('multiview_render_passes', path)
    module = importlib.util.module_from_spec(spec)
    # The dependency can be installed in a read-only skill directory.
    original_setting = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = original_setting
    return module


def cage_modifiers(obj):
    if obj.type != 'MESH':
        raise ValueError(f'{obj.name} is a {obj.type}. Select a mesh cage collection for this pass.')
    generators = []
    for mod in obj.modifiers:
        if not mod.show_viewport and not mod.show_render:
            continue
        if mod.type in GENERATE:
            generators.append(mod.name)
        elif mod.type in DEFORM and generators:
            raise ValueError(f'{obj.name}: {mod.name} deforms generated topology after {generators[0]}. '
                             'Prepare a pose-equivalent inspection cage for this stack.')
        elif mod.type not in DEFORM | ATTRIBUTES:
            raise ValueError(f'{obj.name}: inspect {mod.name} ({mod.type}) and supply a posed '
                             'inspection cage with the editable polygon connectivity.')
    return generators


def main():
    renderer = parent_renderer()
    find_subject = renderer.subject_geometry
    draw_wires = renderer.make_wire_geometry

    def find_cages(layer, collection):
        objects = find_subject(layer, collection)
        for obj in objects:
            cage_modifiers(obj)
        return objects

    def draw_cages(scene, objects, deps):
        # Use copies so deformers and constraints can still reference the fully evaluated originals.
        proxies = []
        cages = []
        for obj in objects:
            omit = cage_modifiers(obj)
            if omit:
                cage = obj.copy()
                scene.collection.objects.link(cage)
                for name in omit:
                    cage.modifiers[name].show_viewport = False
                    cage.modifiers[name].show_render = False
                proxies.append(cage)
                cages.append(cage)
            else:
                cages.append(obj)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        for obj, cage in zip(objects, cages):
            actual = cage.evaluated_get(deps).data
            if len(actual.vertices) != len(obj.data.vertices) or len(actual.polygons) != len(obj.data.polygons):
                raise ValueError(f'{obj.name}: evaluated cage population differs from the editable mesh.')
        draw_wires(scene, cages, deps)
        for obj in objects:
            obj.hide_render = True
        for proxy in proxies:
            bpy.data.objects.remove(proxy, do_unlink=True)

    renderer.subject_geometry = find_cages
    renderer.make_wire_geometry = draw_cages
    renderer.main()


if __name__ == '__main__':
    main()

