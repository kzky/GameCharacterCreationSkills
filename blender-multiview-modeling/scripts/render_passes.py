"""Render five registered passes from an opaque, lit Blender subject. Run in background."""

import argparse
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector


GEOMETRY = {'MESH', 'CURVE', 'SURFACE', 'FONT'}
UNSUPPORTED = {'META', 'CURVES', 'VOLUME', 'POINTCLOUD', 'GREASEPENCIL'}


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collection', required=True, help='Exact subject collection name, including its children')
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--camera', help='Exact camera name; defaults to the active scene camera')
    parser.add_argument('--width', type=int, help='Image width before percentage scaling')
    parser.add_argument('--height', type=int, help='Image height before percentage scaling')
    parser.add_argument('--scale', type=int, choices=range(1, 101), metavar='1..100')
    parser.add_argument('--samples', type=int, default=64)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    if (args.width is None) != (args.height is None):
        parser.error('Supply --width and --height together.')
    if args.samples < 1 or (args.width is not None and min(args.width, args.height) < 4):
        parser.error('Samples must be positive and each image dimension at least 4.')
    return args


def subject_geometry(layer, collection_name):
    """Follow enabled layer-collection paths. An object can be linked into multiple paths."""
    found = set()
    def visit(branch, inside=False):
        if branch.exclude or branch.collection.hide_render:
            return
        inside = inside or branch.collection.name == collection_name
        if inside:
            found.update(ob for ob in branch.collection.objects if not ob.hide_render)
        for child in branch.children:
            visit(child, inside)
    visit(layer.layer_collection)
    for ob in found:
        if ob.type in UNSUPPORTED or ob.instance_type != 'NONE' or ob.particle_systems:
            raise ValueError(f'{ob.name}: convert this render geometry or realize its instances on a working copy.')
    objects = [ob for ob in found if ob.type in GEOMETRY]
    if not objects:
        raise ValueError(f'No renderable mesh/curve surfaces in enabled collection {collection_name!r}.')
    return sorted(objects, key=lambda ob: ob.name)


def compatible_materials(objects, deps):
    """Check the materials and evaluation differences before writing any pass."""
    object_set = set(objects)
    for instance in deps.object_instances:
        if (instance.is_instance and instance.parent and instance.parent.original in object_set
                and instance.object.original != instance.parent.original):
            raise ValueError(f'{instance.parent.name}: realize instances on a working copy before rendering wire edges.')
    materials = set()
    for ob in objects:
        if ob.hide_viewport:
            raise ValueError(f'{ob.name}: enable viewport evaluation for visible-topology inspection.')
        for mod in ob.modifiers:
            if mod.show_viewport != mod.show_render or (mod.type in {'SUBSURF', 'MULTIRES'} and mod.show_render and mod.levels != mod.render_levels):
                raise ValueError(f'{ob.name} / {mod.name}: match viewport and render evaluation for the wireframe.')
        if ob.type in {'CURVE', 'SURFACE', 'FONT'} and ob.data.render_resolution_u not in {0, ob.data.resolution_u}:
            raise ValueError(f'{ob.name}: match curve viewport and render resolution for the wireframe.')
        ev = ob.evaluated_get(deps)
        mesh = ev.to_mesh()
        try:
            if mesh is None or not mesh.polygons:
                continue
            indices = np.empty(len(mesh.polygons), dtype=np.int32)
            mesh.polygons.foreach_get('material_index', indices)
            for idx in np.unique(indices):
                # Object-linked slots override the material attached to the geometry datablock.
                mat = ev.material_slots[idx].material if idx < len(ev.material_slots) else None
                if mat is None:
                    raise ValueError(f'{ob.name}: assign a material with an explicit base color to used slot {idx}.')
                materials.add(mat.original)
        finally:
            ev.to_mesh_clear()
    sources = {}
    for mat in sorted(materials, key=lambda item: item.name):
        tree = mat.node_tree
        output = tree.get_output_node('CYCLES') if tree else None
        link = output.inputs['Surface'].links if output else ()
        if not link or link[0].from_node.type != 'BSDF_PRINCIPLED':
            raise ValueError(f'{mat.name}: expose the intended pigment on a surface-connected Principled BSDF or adapt the base-color pass for this shader.')
        bsdf = link[0].from_node
        alpha = bsdf.inputs['Alpha']
        if alpha.is_linked or alpha.default_value < .999 or output.inputs['Volume'].is_linked or output.inputs['Displacement'].is_linked:
            raise ValueError(f'{mat.name}: adapt the diagnostic overrides for this opacity, volume, or shader-displacement network.')
        sources[mat] = (output, bsdf.inputs['Base Color'])
    return sources


def material(name, clear=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    if clear:
        mat.node_tree.nodes.clear()
    return mat


def normals_shader(camera):
    mat = material('Inspection / camera normals', clear=True)
    tree = mat.node_tree
    node, link = tree.nodes.new, tree.links.new
    normal = node('ShaderNodeNewGeometry').outputs['Normal']
    axes = node('ShaderNodeCombineXYZ')
    basis = camera.matrix_world.to_quaternion()
    for i, vector in enumerate(((1, 0, 0), (0, 1, 0), (0, 0, 1))):
        dot = node('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        dot.inputs[1].default_value = basis @ Vector(vector)
        link(normal, dot.inputs[0])
        encode = node('ShaderNodeMath')
        encode.operation = 'MULTIPLY_ADD'
        encode.inputs[1].default_value = .5
        encode.inputs[2].default_value = .5
        link(dot.outputs['Value'], encode.inputs[0])
        link(encode.outputs[0], axes.inputs[i])
    emit = node('ShaderNodeEmission')
    link(axes.outputs[0], emit.inputs['Color'])
    link(emit.outputs[0], node('ShaderNodeOutputMaterial').inputs['Surface'])
    return mat


def pigment_only(sources):
    for mat, (output, color) in sources.items():
        tree = mat.node_tree
        emit = tree.nodes.new('ShaderNodeEmission')
        if color.is_linked:
            tree.links.new(color.links[0].from_socket, emit.inputs['Color'])
        else:
            emit.inputs['Color'].default_value = color.default_value[:]
        tree.links.new(emit.outputs[0], output.inputs['Surface'])


def wire_shader():
    mat = material('Inspection / visible edges', clear=True)
    tree = mat.node_tree
    node, link = tree.nodes.new, tree.links.new
    attribute = node('ShaderNodeAttribute')
    attribute.attribute_name = 'EdgeMetric'
    split = node('ShaderNodeSeparateXYZ')
    link(attribute.outputs['Vector'], split.inputs[0])
    edge = split.outputs[0]
    for component in [split.outputs[1], split.outputs[2]]:
        minimum = node('ShaderNodeMath')
        minimum.operation = 'MINIMUM'
        link(edge, minimum.inputs[0])
        link(component, minimum.inputs[1])
        edge = minimum.outputs[0]
    mask = node('ShaderNodeMapRange')
    mask.interpolation_type = 'SMOOTHSTEP'
    mask.inputs['From Min'].default_value = .48
    mask.inputs['From Max'].default_value = 1.45
    link(edge, mask.inputs['Value'])
    colors = node('ShaderNodeMixRGB')
    colors.inputs[1].default_value = (.007, .010, .013, 1)
    colors.inputs[2].default_value = (.61, .64, .65, 1)
    link(mask.outputs[0], colors.inputs[0])
    diffuse = node('ShaderNodeBsdfDiffuse')
    link(colors.outputs[0], diffuse.inputs['Color'])
    link(diffuse.outputs[0], node('ShaderNodeOutputMaterial').inputs['Surface'])
    return mat


def array(items, field, size, dtype):
    result = np.empty(len(items) * size, dtype=dtype)
    items.foreach_get(field, result)
    return result.reshape(-1, size)


def draw_polygon_edges(source, matrix_world, collection, projection, pixel_scale, mat):
    """Interpolate screen-space edge distances. Suppress tessellation edges inside each polygon."""
    source.calc_loop_triangles()
    verts = array(source.vertices, 'co', 3, np.float32)
    tris = array(source.loop_triangles, 'vertices', 3, np.int32)
    loops = array(source.loop_triangles, 'loops', 3, np.int32)
    faces = array(source.loop_triangles, 'polygon_index', 1, np.int32).ravel()
    corners = array(source.polygons, 'loop_total', 1, np.int32).ravel()[faces]
    smooth = array(source.polygons, 'use_smooth', 1, np.bool_).ravel()[faces]
    transform = projection @ np.array(matrix_world)
    clip = verts @ transform[:, :3].T + transform[:, 3]
    w = clip[:, 3:4]
    safe_w = np.where(abs(w) < 1e-9, np.where(w < 0, -1e-9, 1e-9), w)
    projected = (clip[:, :2] / safe_w * pixel_scale)[tris]
    u = projected[:, 1] - projected[:, 0]
    v = projected[:, 2] - projected[:, 0]
    twice_area = abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0])
    values = np.zeros((len(tris), 3, 3), np.float32)
    for k in range(3):
        a, b = (k + 1) % 3, (k + 2) % 3
        side = np.linalg.norm(projected[:, b] - projected[:, a], axis=1)
        altitude = twice_area / np.maximum(side, 1e-10)
        width = np.clip(altitude * .185, .12, .54)
        values[:, k, k] = altitude / width
        difference = abs(loops[:, b] - loops[:, a])
        boundary = (difference == 1) | (difference == corners - 1)
        values[~boundary, :, k] = 1e4
    mesh = bpy.data.meshes.new('Inspection / topology')
    mesh.vertices.add(len(verts))
    mesh.vertices.foreach_set('co', verts.ravel())
    mesh.loops.add(tris.size)
    mesh.loops.foreach_set('vertex_index', tris.ravel())
    mesh.polygons.add(len(tris))
    mesh.polygons.foreach_set('loop_start', np.arange(0, tris.size, 3, dtype=np.int32))
    mesh.polygons.foreach_set('use_smooth', smooth)
    mesh.update(calc_edges=True)
    attr = mesh.attributes.new('EdgeMetric', 'FLOAT_VECTOR', 'CORNER')
    attr.data.foreach_set('vector', values.ravel())
    mesh.materials.append(mat)
    ob = bpy.data.objects.new('Inspection / topology', mesh)
    collection.objects.link(ob)
    ob.matrix_world = matrix_world


def make_wire_geometry(scene, objects, deps):
    display = bpy.data.collections.new('Inspection / topology')
    scene.collection.children.link(display)
    render = scene.render
    width = max(1, render.resolution_x * render.resolution_percentage // 100)
    height = max(1, render.resolution_y * render.resolution_percentage // 100)
    cam = scene.camera.evaluated_get(deps)
    projection = np.array(cam.calc_matrix_camera(deps, x=width, y=height, scale_x=render.pixel_aspect_x, scale_y=render.pixel_aspect_y)) @ np.array(cam.matrix_world.inverted())
    pixel_scale = np.array([width / 2, height / 2])
    mat = wire_shader()
    for original in objects:
        evaluated = original.evaluated_get(deps)
        mesh = evaluated.to_mesh()
        try:
            if mesh and mesh.polygons:
                draw_polygon_edges(mesh, evaluated.matrix_world.copy(), display, projection, pixel_scale, mat)
        finally:
            evaluated.to_mesh_clear()
    for original in objects:
        original.hide_render = True


def main():
    args = arguments()
    scene = bpy.context.scene
    layer = bpy.context.view_layer
    camera = scene.objects.get(args.camera) if args.camera else scene.camera
    if not camera or camera.type != 'CAMERA' or camera.data.type not in {'PERSP', 'ORTHO'}:
        raise ValueError('Choose an active perspective or orthographic camera in the current scene.')
    scene.camera = camera
    objects = subject_geometry(layer, args.collection)
    deps = bpy.context.evaluated_depsgraph_get()
    sources = compatible_materials(objects, deps)
    for other in scene.objects:
        if other not in objects and other.type in GEOMETRY | UNSUPPORTED:
            other.hide_render = True
        if other not in objects and other.instance_type != 'NONE':
            other.hide_render = True
    for other_layer in scene.view_layers:
        other_layer.use = other_layer == layer
    layer.material_override = None
    camera.data.dof.use_dof = False
    render = scene.render
    render.engine = 'CYCLES'
    render.use_motion_blur = False
    render.film_transparent = True
    render.use_border = False
    render.use_sequencer = False
    render.use_compositing = False
    if args.width:
        render.resolution_x, render.resolution_y = args.width, args.height
    if args.scale:
        render.resolution_percentage = args.scale
    render.image_settings.file_format = 'PNG'
    render.image_settings.color_mode = 'RGBA'
    render.image_settings.color_depth = '8'
    scene.cycles.samples = args.samples
    args.output_dir.mkdir(exist_ok=True, parents=True)
    def save(name):
        render.filepath = str((args.output_dir / name).resolve())
        bpy.ops.render.render(write_still=True)
    save('05 - PBR.png')

    # Neutral illumination for clay and wire makes relief easy to compare across materials.
    for lamp in {ob.data for ob in scene.objects if ob.type == 'LIGHT'}:
        value = sum(c*k for c, k in zip(lamp.color, (.2126, .7152, .0722)))
        lamp.color = (value,) * 3
        if hasattr(lamp, 'use_temperature'):
            lamp.use_temperature = False
    world = bpy.data.worlds.new('Inspection / neutral fill')
    world.use_nodes = True
    world.node_tree.nodes.get('Background').inputs['Color'].default_value = (.22, .22, .22, 1)
    scene.world = world
    clay = material('Inspection / clay')
    bsdf = clay.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (.32, .32, .32, 1)
    bsdf.inputs['Roughness'].default_value = .65
    layer.material_override = clay
    view = scene.view_settings
    view.view_transform = 'AgX'
    view.look = 'None'
    view.exposure = 0
    view.gamma = 1
    save('01 - Gray clay.png')

    layer.material_override = normals_shader(camera.evaluated_get(deps))
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    render.dither_intensity = 0
    render.image_settings.color_depth = '16'
    view.view_transform = 'Raw'
    save('02 - Camera normals.png')
    layer.material_override = None
    render.image_settings.color_depth = '8'
    view.view_transform = 'Standard'
    pigment_only(sources)
    save('04 - Base color.png')
    view.view_transform = 'AgX'
    make_wire_geometry(scene, objects, bpy.context.evaluated_depsgraph_get())
    save('03 - Wireframe.png')


if __name__ == '__main__':
    main()
