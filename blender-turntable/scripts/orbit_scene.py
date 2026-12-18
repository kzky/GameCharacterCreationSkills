"""Prepare one in-memory, static-model turntable pass in a freshly opened .blend.

Coordinates use world +Z up. The front argument names the axis *toward* the
front camera. Frame 1 is front. A quarter revolution from front -Y sees +X.
Run Blender's background process on the source .blend without saving over it.
"""
import math

import bpy
import numpy as np
from mathutils import Vector


MESH_TYPES = {"MESH", "CURVE", "SURFACE", "FONT", "META"}
OTHER_GEOMETRY = {"VOLUME", "POINTCLOUD", "CURVES", "GREASEPENCIL", "GPENCIL"}
AXES = {"-Y": (0, -1), "+X": (1, 0), "+Y": (0, 1), "-X": (-1, 0)}


def _subject_scope(scene, layer, name):
    """Resolve collection paths, respecting render exclusions and multiply linked objects."""
    scene_collections = [scene.collection, *scene.collection.children_recursive]
    if name is None:
        for key in ("Figure collection", "Subject collection"):
            declared = scene.get(key)
            if isinstance(declared, str) and any(c.name == declared for c in scene_collections):
                name = declared
                break
    if name is None:
        marked = [c.name for c in scene_collections if c.get("turntable_subject")]
        if len(marked) > 1:
            raise ValueError("Several collections are marked turntable_subject. Specify one collection.")
        name = marked[0] if marked else None
    if name and not any(c.name == name for c in scene_collections):
        raise ValueError(f"Collection {name!r} does not belong to scene {scene.name!r}.")
    owners = set()
    def walk(branch, inside):
        col = branch.collection
        if branch.exclude or col.hide_render:
            return
        # This graph is evaluated in viewport mode. Match render-visible paths
        # even when an artist disabled them only in the working viewport.
        branch.hide_viewport = False
        col.hide_viewport = False
        inside = inside or col.name == name
        if inside:
            owners.update(o for o in col.objects if not o.hide_render)
        for child in branch.children:
            walk(child, inside)
    walk(layer.layer_collection, name is None)
    if not owners:
        raise ValueError(f"No render-visible objects in {name or 'the active view layer'!r}.")
    return name or scene.collection.name, owners


def _render_settings_for_evaluation(layer):
    """Match render settings that Blender exposes on its viewport evaluation."""
    changes = []
    render_groups = {}
    def inspect_group(group):
        if group is None or group in render_groups:
            return render_groups.get(group, group)
        # A viewport depsgraph ordinarily takes the wrong branch of this
        # explicit render/preview LOD switch. Copy only the affected trees.
        render_groups[group] = group
        replacements = {}
        switches = []
        for node in group.nodes:
            if node.bl_idname == "GeometryNodeIsViewport" and any(o.is_linked for o in node.outputs):
                switches.append(node.name)
            child = getattr(node, "node_tree", None)
            if child is not None:
                replacement = inspect_group(child)
                if replacement != child:
                    replacements[node.name] = replacement
        if not switches and not replacements:
            return group
        alternate = group.copy()
        render_groups[group] = alternate
        for name, child in replacements.items():
            alternate.nodes[name].node_tree = child
        for name in switches:
            node = alternate.nodes[name]
            constant = alternate.nodes.new("FunctionNodeInputBool")
            constant.boolean = False
            for socket in node.outputs:
                for link in list(socket.links):
                    target = link.to_socket
                    alternate.links.remove(link)
                    alternate.links.new(constant.outputs[0], target)
        return alternate
    def match(owner, identifier, value, label):
        if getattr(owner, identifier) != value:
            changes.append(f"{label}.{identifier}: {getattr(owner, identifier)} -> {value}")
            setattr(owner, identifier, value)
    # Source mesh/curve objects can live only in an instanced collection, or
    # outside the subject as Geometry Nodes, Boolean or rig dependencies.
    for col in bpy.data.collections:
        if not col.hide_render and col.hide_viewport:
            match(col, "hide_viewport", False, col.name)
    for obj in bpy.data.objects:
        if obj.hide_render:
            continue
        match(obj, "hide_viewport", False, obj.name)
        if layer.objects.get(obj.name) == obj and obj.hide_get(view_layer=layer):
            obj.hide_set(False, view_layer=layer)
        if obj.instance_type != "NONE":
            match(obj, "show_instancer_for_viewport", obj.show_instancer_for_render, obj.name)
        for mod in obj.modifiers:
            label = f"{obj.name}/{mod.name}"
            match(mod, "show_viewport", mod.show_render, label)
            if mod.show_render and mod.type in {"SUBSURF", "MULTIRES"}:
                match(mod, "levels", mod.render_levels, label)
            if mod.show_render and mod.type == "NODES":
                alternate = inspect_group(mod.node_group)
                if alternate != mod.node_group:
                    changes.append(f"{label}: use the render branch of Geometry Nodes Is Viewport")
                    mod.node_group = alternate
        if obj.type in {"CURVE", "SURFACE", "FONT"}:
            cu = obj.data
            for ax in ("u", "v"):
                final = getattr(cu, "render_resolution_" + ax, 0)
                if final:
                    match(cu, "resolution_" + ax, final, cu.name)
    layer.update()
    return changes


def _evaluated_subject(scene, layer, owners):
    """Snapshot instanced surfaces while keeping ordinary editable meshes live."""
    graph = bpy.context.evaluated_depsgraph_get()
    solids = []
    snapshots = []
    materialized_meshes = {}
    nonpolygon = set()
    curve_occurrences = set()
    # A dependency graph iterator reuses its occurrence handles. Read transforms
    # and copy evaluated mesh datablocks here, before mutating scene membership.
    for occ in graph.object_instances:
        ev = occ.object
        original = ev.original
        owner = occ.parent.original if occ.is_instance and occ.parent else original
        # Geometry Nodes' Object Info can deliberately instance a template
        # which has its own render visibility turned off. A collection's
        # ordinary object instances, on the other hand, respect hide_render.
        from_nodes = occ.is_instance and any(m.type == "NODES" and m.show_render for m in owner.modifiers)
        if owner not in owners or (original.hide_render and not from_nodes) or not occ.show_self:
            continue
        if ev.type in OTHER_GEOMETRY:
            nonpolygon.add(f"{original.name}: {ev.type}")
            continue
        if ev.type not in MESH_TYPES:
            continue
        if original.type in {"CURVE", "FONT", "SURFACE", "META"}:
            curve_key = (owner.as_pointer(), original.as_pointer(), tuple(v for row in occ.matrix_world for v in row))
            if ev.type == "MESH" and curve_key in curve_occurrences:
                # The curve (including collections of instances) already
                # supplies the tessellated surface. Suppress its duplicate.
                continue
            if ev.type != "MESH":
                curve_occurrences.add(curve_key)
        for ps in ev.particle_systems:
            if ps.settings.render_type == "PATH":
                nonpolygon.add(f"{original.name}/{ps.name}: particle strands")
        generator = original.instance_type != "NONE" or bool(original.particle_systems)
        nodes = any(m.type == "NODES" and m.show_render for m in original.modifiers)
        # Direct mesh output of procedural generators and per-instance mesh
        # output may coexist on the same object. Keep each occurrence exactly once.
        if not (occ.is_instance or generator or nodes):
            if ev.type == "MESH" and not ev.data.polygons:
                continue
            if original not in solids:
                solids.append(original)
            continue
        if ev.type == "MESH" and not ev.data.polygons:
            continue
        # Evaluated runtime mesh identity distinguishes different procedural
        # prototypes which Blender may report under the same original object.
        key = (ev.data.as_pointer(), ev.type) if ev.type == "MESH" else (ev.as_pointer(), ev.type)
        if key not in materialized_meshes:
            # new_from_object() re-evaluates a Geometry Nodes host. An
            # instance-only host has an empty base mesh even though the
            # occurrence carries a fully evaluated, non-empty mesh.
            me = ev.data.copy() if ev.type == "MESH" else bpy.data.meshes.new_from_object(
                ev, preserve_all_data_layers=True, depsgraph=graph)
            if me is not None:
                for i, mat in enumerate(me.materials):
                    if mat is not None and mat.is_evaluated:
                        me.materials[i] = mat.original
            if me is None or not me.polygons:
                if me is not None:
                    bpy.data.meshes.remove(me)
                materialized_meshes[key] = None
            else:
                materialized_meshes[key] = me
        me = materialized_meshes[key]
        if me is None:
            continue
        slots = [s.material.original if s.link == "OBJECT" and s.material else None for s in ev.material_slots]
        snapshots.append((original.name, me, occ.matrix_world.copy(), slots, tuple(ev.color), ev.pass_index, bool(occ.is_instance)))
    if snapshots:
        inspection = bpy.data.collections.new("Turntable • evaluated occurrences")
        scene.collection.children.link(inspection)
        for name, me, transform, slots, color, index, is_instance in snapshots:
            ob = bpy.data.objects.new("Turntable • " + name, me)
            inspection.objects.link(ob)
            ob.matrix_world = transform
            ob.color = color
            ob.pass_index = index
            for slot, mat in zip(ob.material_slots, slots):
                if mat is not None:
                    slot.link = "OBJECT"
                    slot.material = mat
            ob["turntable_instance"] = is_instance
            ob["turntable_source"] = name
            ob["turntable_wire_basis"] = "evaluated"
            solids.append(ob)
    allowed = set(solids)
    for ob in scene.objects:
        if ob not in allowed and (ob.type in MESH_TYPES | OTHER_GEOMETRY or ob.instance_type != "NONE"):
            ob.hide_render = True
    layer.update()
    if not solids:
        extra = " Excluded non-polygon components: " + ", ".join(sorted(nonpolygon)) if nonpolygon else ""
        raise ValueError("The selected scope contains no render-visible polygon surfaces." + extra)
    return solids, sorted(nonpolygon)


def _points(objects):
    """Read actual evaluated vertices; object bounding boxes can exaggerate an oblique view."""
    graph = bpy.context.evaluated_depsgraph_get()
    clouds = []
    for ob in objects:
        ev = ob.evaluated_get(graph)
        mesh = ev.to_mesh()
        try:
            if mesh is None or not mesh.polygons:
                continue
            xyz = np.empty((len(mesh.vertices), 3), np.float32)
            mesh.vertices.foreach_get("co", xyz.ravel())
            # Ignore loose vertices and edges, which have no rendered surface.
            if len(mesh.loops):
                used = np.empty(len(mesh.loops), np.int32)
                mesh.loops.foreach_get("vertex_index", used)
                visible = np.zeros(len(xyz), dtype=bool)
                visible[used] = True
                xyz = xyz[visible]
            mat = np.asarray(ev.matrix_world)
            clouds.append(xyz @ mat[:3, :3].T + mat[:3, 3])
        finally:
            ev.to_mesh_clear()
    if not clouds:
        raise ValueError("No polygon vertices remain for camera framing.")
    points = np.concatenate(clouds)
    if not np.isfinite(points).all():
        raise ValueError("Cannot frame a mesh with non-finite vertex coordinates.")
    return points


def _radial_fit(points, elevation):
    """Center an enclosing horizontal disk, then bound projected height for every yaw."""
    xy = points[:, :2]
    # Ritter's disk starts on the farthest of two opposing points. Updating it
    # toward the farthest outlier keeps long tails and off-axis attachments in
    # frame. An exact final radial scan supplies the continuous sweep bound.
    def farthest(origin):
        delta = xy - origin
        sq = np.einsum("ij,ij->i", delta, delta)
        k = int(sq.argmax())
        return xy[k], math.sqrt(float(sq[k]))
    a, _ = farthest((xy.min(0) + xy.max(0)) / 2)
    b, diameter = farthest(a)
    center = (a + b) / 2
    radius = diameter / 2
    for _ in range(24):
        p, r = farthest(center)
        if r <= radius * 1.0001 or r == 0:
            break
        new_radius = (radius + r) / 2
        center += (p - center) * ((new_radius - radius) / r)
        radius = new_radius
    dr = np.linalg.norm(xy - center, axis=1)
    cs, sn = math.cos(elevation), abs(math.sin(elevation))
    lo = float((cs * points[:, 2] - sn * dr).min())
    hi = float((cs * points[:, 2] + sn * dr).max())
    pivot = (float(center[0]), float(center[1]), (hi + lo) / (2 * cs))
    return pivot, float(dr.max()) * 2, hi - lo


def set_angle(camera, frame, frames):
    """Set an absolute, 1-based angle; frame frames+1 repeats frame 1."""
    if frames < 1:
        raise ValueError("The orbit requires a positive frame count.")
    a = math.tau * ((frame - 1) % frames) / frames
    x, y = camera["turntable_front_xy"]
    dx, dy = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
    pivot = Vector(camera["turntable_pivot"])
    theta = camera["turntable_elevation_rad"]
    direction = Vector((dx * math.cos(theta), dy * math.cos(theta), math.sin(theta)))
    camera.location = pivot + direction * camera["turntable_distance"]
    camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()


def prepare_scene(scene, collection_name=None, width=1080, height=1350,
                  frames=192, elevation=3.0, front="-Y", margin=.045, include_cage=False):
    """Select the active scene's rendered subject and fit its complete Z-axis orbit.

    Returns camera, objects and JSON-safe metadata. Elevation is in degrees;
    margin is the minimum fraction of each *full image dimension* per side.
    The caller controls scene-frame selection, render engine and output settings.
    """
    if scene != bpy.context.scene:
        raise ValueError("Activate the requested scene and view layer before preparing its orbit.")
    if width <= 0 or height <= 0 or frames < 1 or not 0 <= margin < .5 or not -89 < elevation < 89:
        raise ValueError("Use positive image dimensions/frame count, a margin in [0, .5), and elevation between -89 and 89 degrees.")
    if front not in AXES:
        raise ValueError(f"front must be one of {', '.join(AXES)}")
    layer = bpy.context.view_layer
    name, owners = _subject_scope(scene, layer, collection_name)
    adjustments = _render_settings_for_evaluation(layer)
    objects, nonpolygon = _evaluated_subject(scene, layer, owners)
    points = _points(objects)
    evaluated_count = len(points)
    cage_count = 0
    if include_cage:
        from wire_pass import cage_fit_points
        additional = cage_fit_points(scene, objects)
        if len(additional):
            if not np.isfinite(additional).all():
                raise ValueError("The editable cage contains non-finite vertex coordinates.")
            cage_count = len(additional)
            points = np.concatenate((points, additional))
    angle = math.radians(elevation)
    pivot, swept_width, swept_height = _radial_fit(points, angle)
    scale = max(swept_width, swept_height, 1e-5)

    for other in scene.view_layers:
        other.use = other == layer
    layer.material_override = None
    render = scene.render
    render.resolution_x, render.resolution_y = width, height
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.use_border = False
    render.use_motion_blur = False
    render.use_sequencer = render.use_compositing = False
    render.film_transparent = True
    data = bpy.data.cameras.new("Turntable • orbit")
    data.type = "ORTHO"
    data.sensor_fit = "VERTICAL"
    data.ortho_scale = 1.
    data.dof.use_dof = False
    camera = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera["turntable_pivot"] = pivot
    camera["turntable_distance"] = scale * 3.
    camera["turntable_front_xy"] = AXES[front]
    camera["turntable_elevation_rad"] = angle
    camera["turntable_size"] = scale
    data.clip_start = max(1e-6, scale * .0001)
    data.clip_end = max(.001, scale * 10.)
    set_angle(camera, 1, frames)
    gate = np.asarray([tuple(v) for v in data.view_frame(scene=scene)])
    gate_width, gate_height = np.ptp(gate[:, :2], axis=0)
    data.ortho_scale = float(max(swept_width / gate_width, swept_height / gate_height) / (1 - 2 * margin)) * 1.00001
    meta = dict(scene=scene.name, view_layer=layer.name, source_frame=scene.frame_current,
                collection=name, objects=len(objects), evaluated_vertices=evaluated_count,
                additional_cage_vertices=cage_count,
                instance_occurrences=sum(bool(o.get("turntable_instance")) for o in objects),
                evaluated_proxies=sum(o.get("turntable_wire_basis") == "evaluated" for o in objects),
                dimensions=[width, height], frames=frames, front_to_camera=front, up="+Z",
                elevation_degrees=elevation, center=list(pivot), ortho_scale=data.ortho_scale,
                requested_margin=margin, bounds_xyz=[points.min(0).tolist(), points.max(0).tolist()],
                minimum_horizontal_margin=float((1 - swept_width / (data.ortho_scale * gate_width)) / 2),
                minimum_vertical_margin=float((1 - swept_height / (data.ortho_scale * gate_height)) / 2),
                frame_fit="Continuous yaw bound over evaluated surface vertices.",
                view_to_render_adjustments=adjustments, excluded_nonpolygon_components=nonpolygon)
    return {"camera": camera, "objects": objects, "metadata": meta}


def setup_studio(scene, camera, mode="studio"):
    """Provide a scale-relative light rig attached to the camera, or retain source lighting."""
    if mode == "source":
        return {"lighting": "source"}
    if mode != "studio":
        raise ValueError("lighting must be 'studio' or 'source'")
    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    world = bpy.data.worlds.new("Turntable • neutral environment")
    world.use_nodes = True
    world.node_tree.nodes.get("Background").inputs["Color"].default_value = (.66, .68, .72, 1.)
    world.node_tree.nodes.get("Background").inputs["Strength"].default_value = .22
    scene.world = world
    # Studio lamps have calibrated power. Drop artistic adjustments made for
    # a different rig. Source mode returns before changing color management.
    view = scene.view_settings
    try:
        view.view_transform = "AgX"
    except TypeError:
        view.view_transform = "Standard"
    view.look = "None"
    view.exposure = 0
    view.gamma = 1
    if hasattr(view, "use_curve_mapping"):
        view.use_curve_mapping = False
    if hasattr(view, "use_white_balance"):
        view.use_white_balance = False
    size = camera["turntable_size"]
    target = Vector((0, 0, -camera["turntable_distance"]))
    configs = [
        ("Key", (-.72, .82, .91), 23., .75, (1., .94, .87)),
        ("Fill", (.80, .25, .66), 12., .83, (.85, .92, 1.)),
        ("Rim", (.48, .70, -.74), 22., .58, (.9, .96, 1.)),
        ("Bounce", (-.35, -.59, .62), 4., .76, (1., .95, .88)),
    ]
    for label, position, power, breadth, color in configs:
        data = bpy.data.lights.new("Turntable • " + label, "AREA")
        data.shape = "DISK"
        data.energy = power * size * size
        data.size = breadth * size
        data.color = color
        lamp = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(lamp)
        lamp.parent = camera
        lamp.location = target + Vector(position) * size
        lamp.rotation_euler = (target - lamp.location).to_track_quat("-Z", "Y").to_euler()
    return {"lighting": "camera-relative studio", "area_lights": len(configs),
            "view_transform": view.view_transform, "look": view.look,
            "exposure": view.exposure, "gamma": view.gamma}
