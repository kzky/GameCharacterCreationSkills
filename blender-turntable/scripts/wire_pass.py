"""Opaque, camera-relative wire inspection for a static pose in a disposable Blender scene.

Call prepare_wire after creating the orbit camera and resolving instances. The proxy
holds the visible pose in world space. Its material follows the active camera on
every render. The orbit can turn without re-evaluating cage connectivity.
"""
from contextlib import contextmanager
from typing import NamedTuple

import bpy
import numpy as np


SURFACES = {"MESH", "CURVE", "SURFACE", "FONT", "META"}
DEFORM = {
    "ARMATURE", "CAST", "CORRECTIVE_SMOOTH", "CURVE", "DISPLACE", "HOOK",
    "LAPLACIANDEFORM", "LAPLACIANSMOOTH", "LATTICE", "MESH_CACHE", "MESH_DEFORM",
    "SHRINKWRAP", "SIMPLE_DEFORM", "SMOOTH", "SURFACE_DEFORM", "WARP", "WAVE",
}
ATTRIBUTES = {
    "DATA_TRANSFER", "NORMAL_EDIT", "UV_PROJECT", "UV_WARP", "VERTEX_WEIGHT_EDIT",
    "VERTEX_WEIGHT_MIX", "VERTEX_WEIGHT_PROXIMITY", "WEIGHTED_NORMAL",
}
GENERATE = {
    "ARRAY", "BEVEL", "BOOLEAN", "BUILD", "DECIMATE", "EDGE_SPLIT", "MASK",
    "MIRROR", "MULTIRES", "REMESH", "SCREW", "SKIN", "SOLIDIFY", "SUBSURF",
    "TRIANGULATE", "WELD", "WIREFRAME",
}

class SurfaceArrays(NamedTuple):
    world_points: np.ndarray
    triangles: np.ndarray
    corner_normals: np.ndarray
    edge_coordinates: np.ndarray
    face_altitudes: np.ndarray
    edge_axes: np.ndarray
    hidden_diagonals: int


def _array(items, field, columns, dtype):
    values = np.empty(len(items) * columns, dtype=dtype)
    items.foreach_get(field, values)
    return values.reshape(-1, columns)


def _basis(obj):
    if obj.get("turntable_wire_basis") == "evaluated":
        return "evaluated", "Realized instance or procedural surface", []
    if obj.type != "MESH":
        return "evaluated", f"Tessellated {obj.type.lower()} surface", []
    if not obj.data.polygons:
        return "evaluated", "Source has no editable polygon faces", []
    active = [mod for mod in obj.modifiers if mod.show_render]
    unknown = [mod.type for mod in active if mod.type not in DEFORM | ATTRIBUTES | GENERATE]
    if unknown:
        return "evaluated", "Procedural or unsupported modifier: " + ", ".join(unknown), []
    omit = [mod.name for mod in active if mod.type in GENERATE]
    return "editable", "Authored polygon boundaries at the frozen pose", omit


def _evaluation_object(scene, source, omit):
    # Mirror render switches into the viewport dependency graph on a copy only.
    curve_axes = [axis for axis in ("u","v") if source.type in {"CURVE", "SURFACE", "FONT"}
                  and getattr(source.data, "render_resolution_"+axis, 0) > 0
                  and getattr(source.data, "render_resolution_"+axis) != getattr(source.data,"resolution_"+axis)]
    different_levels = any(mod.type in {"SUBSURF","MULTIRES"} and mod.levels != mod.render_levels
                           for mod in source.modifiers)
    if not (omit or curve_axes or different_levels
            or any(m.show_viewport != m.show_render for m in source.modifiers)):
        return source, None
    proxy = source.copy()
    scene.collection.objects.link(proxy)
    proxy.hide_viewport = False
    proxy.hide_render = True
    copied_data = None
    if curve_axes:
        copied_data = source.data.copy()
        for axis in curve_axes:
            setattr(copied_data, "resolution_"+axis, getattr(copied_data, "render_resolution_"+axis))
        proxy.data = copied_data
    for mod in proxy.modifiers:
        mod.show_viewport = mod.show_render and mod.name not in omit
        if mod.type in {"SUBSURF","MULTIRES"} and mod.show_viewport:
            mod.levels = mod.render_levels
    return proxy, copied_data


def _same_connectivity(a, b):
    if (len(a.vertices), len(a.polygons), len(a.loops)) != (len(b.vertices), len(b.polygons), len(b.loops)):
        return False
    return (np.array_equal(_array(a.loops, "vertex_index", 1, np.int32),
                           _array(b.loops, "vertex_index", 1, np.int32))
            and np.array_equal(_array(a.polygons, "loop_total", 1, np.int32),
                               _array(b.polygons, "loop_total", 1, np.int32)))

@contextmanager
def _inspection_plan(scene, objects, changed_cages_only=False):
    if scene != bpy.context.scene:
        raise ValueError("Activate the inspection scene before preparing wire surfaces.")
    plans, temporary = [], []
    try:
        for obj in objects:
            if obj.type not in SURFACES:
                raise ValueError(f"{obj.name}: expected a renderable surface or a realized instance mesh, got {obj.type}.")
            basis, reason, omit = _basis(obj)
            if changed_cages_only and not omit:
                continue
            proxy, copied_data = _evaluation_object(scene, obj, omit)
            if proxy != obj:
                temporary.append((proxy, copied_data))
            plans.append((obj, proxy, basis, reason, omit))
        bpy.context.view_layer.update()
        yield bpy.context.evaluated_depsgraph_get(), plans
    finally:
        for proxy, copied_data in temporary:
            bpy.data.objects.remove(proxy, do_unlink=True)
            if copied_data is not None and not copied_data.users:
                bpy.data.curves.remove(copied_data)


@contextmanager
def _posed_mesh(obj, proxy, basis, deps):
    evaluated = proxy.evaluated_get(deps)
    mesh = evaluated.to_mesh()
    try:
        if basis == "editable" and (mesh is None or not _same_connectivity(obj.data, mesh)):
            raise ValueError(f"{obj.name}: the proposed inspection cage changed authored connectivity.")
        yield mesh, evaluated.matrix_world.copy()
    finally:
        evaluated.to_mesh_clear()


def cage_fit_points(scene, objects):
    """Additional world-space polygon points for a shared orbit that includes wire.

    The outer evaluated surface may be smaller than its editable cage after Boolean,
    subdivision, masking, or other topology generators. Include these points in the
    shared fit before rendering any pass. All temporary evaluation objects are removed.
    """
    parts = []
    with _inspection_plan(scene, objects, changed_cages_only=True) as (deps, plans):
        for obj, proxy, basis, _, _ in plans:
            with _posed_mesh(obj, proxy, basis, deps) as (mesh, matrix):
                indices = np.unique(_array(mesh.loops, "vertex_index", 1, np.int32))
                coords = _array(mesh.vertices, "co", 3, np.float32)[indices]
                transform = np.asarray(matrix, dtype=np.float64)
                parts.append(coords @ transform[:3, :3].T + transform[:3, 3])
    return np.concatenate(parts) if parts else np.empty((0,3), dtype=np.float64)


def _geometry(mesh, matrix_world):
    mesh.calc_loop_triangles()
    transform = np.asarray(matrix_world, dtype=np.float64)
    linear = transform[:3, :3]
    world = _array(mesh.vertices, "co", 3, np.float32) @ linear.T + transform[:3, 3]
    tri = _array(mesh.loop_triangles, "vertices", 3, np.int32)
    loops = _array(mesh.loop_triangles, "loops", 3, np.int32)
    faces = _array(mesh.loop_triangles, "polygon_index", 1, np.int32).ravel()
    sides = _array(mesh.polygons, "loop_total", 1, np.int32).ravel()[faces]
    if np.linalg.det(linear) < 0:
        tri = tri[:, [0, 2, 1]]
        loops = loops[:, [0, 2, 1]]
    if hasattr(mesh, "corner_normals"):
        normals = _array(mesh.corner_normals, "vector", 3, np.float32)
    else:
        mesh.calc_normals_split()
        normals = _array(mesh.loops, "normal", 3, np.float32)
    normals = normals @ np.linalg.pinv(linear)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-15)
    corners = world[tri]
    e = np.roll(corners, -2, axis=1) - np.roll(corners, -1, axis=1)
    lengths = np.maximum(np.linalg.norm(e, axis=2), 1e-15)
    area = np.linalg.norm(np.cross(e[:, 0], e[:, 1]), axis=1)
    distances = np.abs(np.roll(loops, -2, axis=1) - np.roll(loops, -1, axis=1))
    boundary = (distances == 1) | (distances == sides[:, None]-1)
    # Each eligible side interpolates from zero on its edge to one at the opposite
    # corner. A diagonal interior to a source polygon receives a constant high value.
    bary = np.zeros((len(tri), 3, 3), np.float32)
    for k in range(3):
        bary[:, k, k] = 1
        bary[~boundary[:, k], :, k] = 1.e4
    return SurfaceArrays(world.astype(np.float32), tri, normals[loops].astype(np.float32), bary,
                         (area[:, None] / lengths).astype(np.float32),
                         (e / lengths[:, :, None]).astype(np.float32), int((~boundary).sum() // 2))


def _wire_material(scene, deps):
    camera = scene.camera
    if camera is None or camera.data.type not in {"ORTHO", "PERSP"}:
        raise ValueError("The wire pass requires an orthographic or perspective orbit camera.")
    scale = scene.render.resolution_percentage / 100
    width, height = max(1, round(scene.render.resolution_x*scale)), max(1, round(scene.render.resolution_y*scale))
    projection = camera.calc_matrix_camera(deps, x=width, y=height,
                                            scale_x=scene.render.pixel_aspect_x, scale_y=scene.render.pixel_aspect_y)
    pixel_scale = .5 * np.sqrt(abs(projection[0][0] * width * projection[1][1] * height))
    material = bpy.data.materials.new("Turntable / visible editable edges")
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    node, link = tree.nodes.new, tree.links.new

    def feed(value, socket):
        if isinstance(value, bpy.types.NodeSocket):
            link(value, socket)
        else:
            socket.default_value = value

    def scalar(operation, a, b=None):
        n = node("ShaderNodeMath")
        n.operation = operation
        feed(a, n.inputs[0])
        if b is not None:
            feed(b, n.inputs[1])
        return n.outputs[0]

    def dot(a, b):
        n = node("ShaderNodeVectorMath")
        n.operation = "DOT_PRODUCT"
        feed(a, n.inputs[0])
        feed(b, n.inputs[1])
        return n.outputs["Value"]

    def attribute(name):
        n = node("ShaderNodeAttribute")
        n.attribute_name = name
        return n.outputs["Vector"]

    def split(value):
        n = node("ShaderNodeSeparateXYZ")
        link(value, n.inputs[0])
        return n.outputs

    def smooth(value, lo, hi, dark, light):
        n = node("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        for key, val in (("From Min",lo),("From Max",hi),("To Min",dark),("To Max",light)):
            n.inputs[key].default_value = val
        link(value, n.inputs["Value"])
        return n.outputs["Result"]

    geo = node("ShaderNodeNewGeometry")
    incoming = geo.outputs["Incoming"]
    facing = scalar("ABSOLUTE", dot(geo.outputs["True Normal"], incoming))
    pixels = scalar("MULTIPLY", facing, float(pixel_scale))
    if camera.data.type == "PERSP":
        depth = node("ShaderNodeCameraData").outputs["View Z Depth"]
        pixels = scalar("DIVIDE", pixels, scalar("MAXIMUM", depth, 1.e-7))
    heights = split(attribute("TTFaceAltitudes"))
    bary = split(attribute("TTEdgeCoordinates"))
    nearest = None
    for i in range(3):
        alignment = dot(attribute(f"TTEdgeAxis{i}"), incoming)
        projected_axis = scalar("SQRT", scalar("MAXIMUM", .000001,
                              scalar("SUBTRACT", 1, scalar("MULTIPLY", alignment, alignment))))
        # Project each triangle altitude into screen pixels. Limit the line to
        # 16% of the altitude in a tiny cell and 0.72 px per side in larger cells.
        projected_height = scalar("DIVIDE", scalar("MULTIPLY", heights[i], pixels), projected_axis)
        distance = scalar("MULTIPLY", bary[i], scalar("MAXIMUM", 1/.16, scalar("DIVIDE", projected_height, .72)))
        nearest = distance if nearest is None else scalar("MINIMUM", nearest, distance)

    normal = node("ShaderNodeVectorMath")
    normal.operation = "NORMALIZE"
    link(attribute("TTSourceNormal"), normal.inputs[0])
    oriented = node("ShaderNodeVectorMath")
    oriented.operation = "SCALE"
    link(normal.outputs[0], oriented.inputs[0])
    feed(scalar("SUBTRACT", 1, scalar("MULTIPLY", geo.outputs["Backfacing"], 2)), oriented.inputs["Scale"])
    view_normal = node("ShaderNodeVectorTransform")
    view_normal.vector_type, view_normal.convert_from, view_normal.convert_to = "NORMAL", "WORLD", "CAMERA"
    link(oriented.outputs[0], view_normal.inputs[0])
    side_light = dot(view_normal.outputs[0], (-.48,.64,0))
    front_light = scalar("MULTIPLY", scalar("ABSOLUTE", dot(oriented.outputs[0], incoming)), .72)
    clay = smooth(scalar("ADD", side_light, front_light), -.69, .94, .16, .76)
    mix = node("ShaderNodeMixRGB")
    link(smooth(nearest, .38, 1.40, 0, 1), mix.inputs[0])
    mix.inputs[1].default_value = (.006,.011,.018,1)
    link(clay, mix.inputs[2])
    emit = node("ShaderNodeEmission")
    link(mix.outputs[0], emit.inputs["Color"])
    link(emit.outputs[0], node("ShaderNodeOutputMaterial").inputs["Surface"])
    return material


def prepare_wire(scene, objects):
    """Freeze input surfaces and return a JSON-serializable description of their topology.

    Use the active scene and view layer at the desired frame, after camera setup.
    Supply direct surfaces and meshes already realized for individual instances. A
    realized mesh can set turntable_wire_basis='evaluated' and turntable_source.
    Meshes retain shape keys and render-enabled deformers. Known generating modifiers
    are bypassed when the source owns a polygon cage. Curves, text, realized instances
    and procedural mesh stacks show their evaluated boundaries and are identified.
    """
    originals = list(dict.fromkeys(objects))
    chunks, parts = [], []
    with _inspection_plan(scene, originals) as (deps, plans):
        for obj, proxy, basis, reason, omit in plans:
            with _posed_mesh(obj, proxy, basis, deps) as (mesh, matrix):
                count = len(mesh.polygons) if mesh else 0
                part = dict(object=obj.name, source=str(obj.get("turntable_source", obj.name)), basis=basis,
                            reason=reason, faces=count, omitted_modifiers=omit)
                if count:
                    chunks.append(_geometry(mesh, matrix))
                else:
                    part["reason"] += "; no surface polygons at this frame"
                parts.append(part)
        if not chunks:
            raise ValueError("The wire selection contains no renderable polygon faces.")
        material = _wire_material(scene, deps)
    mesh = bpy.data.meshes.new("Turntable / inspection triangles")
    vertices = np.concatenate([c.world_points for c in chunks])
    offsets = np.cumsum([0] + [len(c.world_points) for c in chunks[:-1]])
    tris = np.concatenate([c.triangles + int(offset) for c,offset in zip(chunks,offsets)]).astype(np.int32)
    mesh.vertices.add(len(vertices))
    mesh.vertices.foreach_set("co", vertices.ravel())
    mesh.loops.add(tris.size)
    mesh.loops.foreach_set("vertex_index", tris.ravel())
    mesh.polygons.add(len(tris))
    mesh.polygons.foreach_set("loop_start", np.arange(0,tris.size,3,dtype=np.int32))
    mesh.update(calc_edges=True)
    attributes = [
        ("TTSourceNormal","CORNER",[c.corner_normals for c in chunks]),
        ("TTEdgeCoordinates","CORNER",[c.edge_coordinates for c in chunks]),
        ("TTFaceAltitudes","FACE",[c.face_altitudes for c in chunks]),
    ]
    for i in range(3):
        attributes.append((f"TTEdgeAxis{i}","FACE",[c.edge_axes[:,i] for c in chunks]))
    for name,domain,values in attributes:
        attr = mesh.attributes.new(name, "FLOAT_VECTOR", domain)
        attr.data.foreach_set("vector", np.concatenate(values).ravel())
    mesh.materials.append(material)
    proxy = bpy.data.objects.new("Turntable / visible polygon wire", mesh)
    scene.collection.objects.link(proxy)
    for obj in originals:
        obj.hide_render = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    bpy.context.view_layer.update()
    return dict(proxy_object=proxy.name, frame=int(scene.frame_current), parts=parts,
                editable_faces=sum(p["faces"] for p in parts if p["basis"]=="editable"),
                evaluated_faces=sum(p["faces"] for p in parts if p["basis"]=="evaluated"),
                display_triangles=len(tris), hidden_tessellation_diagonals=sum(c.hidden_diagonals for c in chunks))
