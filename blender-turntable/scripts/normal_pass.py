"""Camera-relative geometric and mapped surface normals for a disposable Cycles scene.

Normals are encoded as RGB = 0.5 * (unit camera-space normal + 1), right/up/toward
camera. Geometry is sampled at the active evaluated pose. Camera motion remains live.
"""
from pathlib import Path

import bpy
import numpy as np


def _socket(sockets, identifier):
    return next((s for s in sockets if s.identifier == identifier), None)


def _output(tree):
    return next((n for n in tree.nodes if n.type == 'GROUP_OUTPUT' and n.is_active_output), None)


def _source(socket):
    if socket is not None:
        return next((link.from_socket for link in socket.links if link.is_valid and not link.is_muted), None)
    return None


def _through(out, stack):
    """Follow only the active group result, instance argument, reroute, or mute link."""
    n = out.node
    if n.mute:
        internal = next((l for l in n.internal_links if l.to_socket == out), None)
        return (internal.from_socket if internal else None), stack
    if n.type == 'REROUTE':
        return n.inputs[0], stack
    if n.type == 'GROUP':
        active = _output(n.node_tree) if n.node_tree else None
        return _socket(active.inputs, out.identifier) if active else None, stack + (n,)
    if n.type == 'GROUP_INPUT' and stack:
        return _socket(stack[-1].inputs, out.identifier), stack[:-1]
    return None


def _constant(inp, stack):
    if inp is None:
        return None
    out = _source(inp)
    if out is None:
        return getattr(inp, 'default_value', None)
    step = _through(out, stack)
    if step is not None:
        return _constant(*step)
    if out.node.type in {'VALUE', 'RGB'}:
        return out.default_value
    return None


def _mix_inputs(node):
    return [s for s in node.inputs if s.enabled and s.name in {
        'Factor', 'Fac', 'A', 'B', 'Color1', 'Color2'}]


def _branches(fac, first, second, stack):
    f = _constant(fac, stack)
    if isinstance(f, (float, int)):
        if f <= 0:
            return [first]
        if f >= 1:
            return [second]
    return [first, second]


def _used_materials(objects):
    deps = bpy.context.evaluated_depsgraph_get()
    used = set()
    for ob in objects:
        ev = ob.evaluated_get(deps)
        mesh = ev.to_mesh()
        try:
            if mesh is None:
                continue
            indices = np.empty(len(mesh.polygons), 'i')
            mesh.polygons.foreach_get('material_index', indices)
            for i in np.unique(indices):
                mat = ev.material_slots[i].material if i < len(ev.material_slots) else None
                if mat:
                    used.add(mat.original)
        finally:
            ev.to_mesh_clear()
    return sorted(used, key=lambda m: m.name_full)


def _signal_inputs(out, stack):
    n = out.node
    if n.type == 'NORMAL_MAP' and _constant(n.inputs['Strength'], stack) == 0:
        return []
    if n.type == 'BUMP' and (_constant(n.inputs['Strength'], stack) == 0
                             or _constant(n.inputs['Distance'], stack) == 0
                             or not _source(n.inputs['Height'])):
        return [n.inputs['Normal']]
    if n.type in {'MIX_RGB', 'MIX'}:
        inputs = _mix_inputs(n)
        if len(inputs) == 3:
            fac, a, b = inputs
            if getattr(n, 'blend_type', 'MIX') == 'MIX':
                return _branches(fac, a, b, stack) + [fac]
            if _constant(fac, stack) == 0:
                return [a]
    return [s for s in n.inputs if s.enabled and s.is_linked]


def _walk_signal(inp, stack, visited, normal_chain=False):
    out = _source(inp)
    if out is None:
        return
    key = (out.as_pointer(), tuple(n.as_pointer() for n in stack))
    if key in visited:
        return
    visited.add(key)
    step = _through(out, stack)
    if step is not None:
        yield from _walk_signal(*step, visited, normal_chain)
        return
    n = out.node
    yield n, stack
    # A texture used only to warp a sampler's UVs is not the sampled normal payload.
    if n.type.startswith('TEX_') or (normal_chain and n.type == 'NORMAL_MAP'):
        return
    if normal_chain and n.type == 'BUMP':
        yield from _walk_signal(n.inputs['Normal'], stack, visited, True)
        return
    for child in _signal_inputs(out, stack):
        yield from _walk_signal(child, stack, visited, normal_chain)


def _normal_sockets(shader, stack, unknown):
    out = _source(shader)
    if out is None:
        return
    step = _through(out, stack)
    if step is not None:
        yield from _normal_sockets(*step, unknown)
        return
    n = out.node
    if n.type in {'MIX_SHADER', 'ADD_SHADER'}:
        inputs = (_branches(*n.inputs, stack) if n.type == 'MIX_SHADER' else n.inputs)
        for inp in inputs:
            yield from _normal_sockets(inp, stack, unknown)
        return
    if n.type == 'BSDF_PRINCIPLED' and _constant(n.inputs.get('Alpha'), stack) == 0:
        return
    regular = n.inputs.get('Normal')
    if regular is not None:
        yield regular, stack
    if not n.type.startswith('BSDF_') and n.type not in {'EMISSION', 'HOLDOUT', 'SUBSURFACE_SCATTERING'}:
        unknown.add(n.bl_idname)
    coat = n.inputs.get('Coat Normal')
    if coat is not None and _constant(n.inputs.get('Coat Weight'), stack) != 0:
        yield coat, stack


def _missing_payload(texture):
    """Check a decoder's live image source without treating an unused file as a map."""
    image = texture.image
    if image is None:
        return "no image assigned"
    if image.source == 'GENERATED' or image.packed_file or len(image.packed_files):
        return None
    filepath = image.filepath
    if not filepath:
        return "image has no packed data or filepath"
    if image.source == 'TILED':
        paths = []
        for tile in image.tiles:
            index = tile.number - 1001
            uv_name = f"u{index % 10 + 1}_v{index // 10 + 1}"
            paths.append(filepath.replace('<UDIM>', str(tile.number)).replace('<UVTILE>', uv_name))
    else:
        resolved = image.filepath_from_user(image_user=texture.image_user)
        paths = [resolved or filepath]
    missing = [p for p in paths if not Path(bpy.path.abspath(p, library=image.library)).is_file()]
    if missing:
        return "unavailable file: " + ", ".join(missing)
    return None


def _triple(value):
    if value is None:
        return None
    vector = np.asarray(value, dtype=float).ravel()
    if len(vector) == 1:
        return np.repeat(vector, 3)
    return vector[:3]


def _affine_step(node, index, stack):
    """Per-channel output = gain * this vector input + offset, with constant operands."""
    def get(i): return _triple(_constant(node.inputs[i], stack))
    operation = node.operation
    if operation in {'ADD', 'SUBTRACT', 'MULTIPLY'}:
        other = get(1 - index)
        if other is None:
            return None
        if operation == 'ADD':
            return 1, other
        if operation == 'SUBTRACT':
            return (1, -other) if index == 0 else (-1, other)
        return other, 0
    if operation == 'MULTIPLY_ADD' and index < 2:
        other, bias = get(1 - index), get(2)
        if other is not None and bias is not None:
            return other, bias
    if operation == 'SCALE' and index == 0:
        scale = _constant(node.inputs['Scale'], stack)
        if scale is not None:
            return scale, 0
    return None


def _signed_channels(steps):
    gain = np.ones(3)
    offset = np.zeros(3)
    for step in reversed(steps):
        if step is None:
            return False
        mul, add = step
        gain, offset = gain * mul, offset * mul + add
        # Also accept a flipped green axis (DirectX handedness).
        if (np.allclose(np.abs(gain), 2, atol=0.005)
                and np.allclose(np.minimum(offset, offset + gain), -1, atol=0.005)):
            return True
    return False


def _custom_color_routes(inp, stack, steps=(), ancestors=frozenset()):
    """Trace full-color samples, excluding scalar strength, height, factor and UV inputs."""
    out = _source(inp)
    if out is None or out.type not in {'VECTOR', 'RGBA'}:
        return
    key = (out.as_pointer(), tuple(n.as_pointer() for n in stack))
    if key in ancestors:
        return
    ancestors = ancestors | {key}
    jump = _through(out, stack)
    if jump is not None:
        yield from _custom_color_routes(*jump, steps, ancestors)
        return
    node = out.node
    if node.type in {'TEX_IMAGE', 'TEX_ENVIRONMENT'}:
        yield node, _signed_channels(steps)
        return
    if node.type == 'BUMP':
        choices = [(node.inputs['Normal'], None)]
    elif node.type == 'VECT_MATH':
        choices = [(s, _affine_step(node, i, stack))
                   for i, s in enumerate(node.inputs) if s.enabled and s.type == 'VECTOR' and s.is_linked]
    elif node.type in {'MIX_RGB', 'MIX'}:
        enabled = _mix_inputs(node)
        if len(enabled) != 3:
            return
        fac, a, b = enabled
        if getattr(node, 'blend_type', 'MIX') == 'MIX':
            paths = _branches(fac, a, b, stack)
        elif _constant(fac, stack) == 0:
            paths = [a]
        else:
            paths = [a, b]
        choices = [(s, (1, 0)) for s in paths if s.type in {'VECTOR', 'RGBA'}]
    elif node.type in {'VECT_TRANSFORM', 'VECTOR_ROTATE', 'MAPPING', 'CURVE_VEC'}:
        choices = [(node.inputs['Vector'], None)]
    elif node.type in {'GAMMA', 'HUE_SAT', 'CURVE_RGB', 'BRIGHTCONTRAST', 'INVERT'}:
        choices = [(node.inputs['Color'], None)]
    else:
        return
    for socket, adjustment in choices:
        if adjustment is not None and np.all(np.asarray(adjustment[0]) == 0):
            continue
        yield from _custom_color_routes(socket, stack, steps + (adjustment,), ancestors)


def normal_map_usage(objects, verified_custom_materials=()):
    """Discover used normal decoders fed by sampled image or procedural textures.

    Height/bump-only materials and constant RGB plugged into a decoder are recorded
    separately. Signed image RGB decodes are also recognized. Verified material
    names can accept ambiguous custom image-color routes into Normal sockets.
    """
    details = []
    missing = set()
    unknown = set()
    confirmed = set(verified_custom_materials)
    for mat in _used_materials(objects):
        tree = mat.node_tree
        output = tree.get_output_node('CYCLES') if tree else None
        if not output:
            continue
        maps, bumps, fixed = set(), set(), set()
        broken = set()
        custom = set()
        unknown_here = set()
        candidates = []
        for inp, stack in _normal_sockets(output.inputs['Surface'], (), unknown_here):
            recognized = False
            normal_path = '/'.join([node.name for node in stack] + [inp.node.name, inp.name])
            for texture, signed in _custom_color_routes(inp, stack):
                reason = _missing_payload(texture)
                if reason:
                    broken.add(f"{normal_path} / {texture.name}: {reason}")
                    continue
                matched = bool(signed or mat.name_full in confirmed)
                candidates.append({'input': normal_path, 'image': texture.image.name,
                                   'signed_rgb_decode': bool(signed), 'accepted': matched})
                if matched:
                    maps.add(texture.image.name)
                    recognized = True
            for n, ctx in _walk_signal(inp, stack, set(), True):
                label = '/'.join([p.name for p in ctx] + [n.name])
                if (n.type == 'BUMP' and _source(n.inputs['Height']) and _constant(
                        n.inputs['Strength'], ctx) != 0 and _constant(n.inputs['Distance'], ctx) != 0):
                    bumps.add(label)
                    recognized = True
                if n.type != 'NORMAL_MAP' or _constant(n.inputs['Strength'], ctx) == 0:
                    continue
                recognized = True
                textures = set()
                image_input = False
                for tex, _ in _walk_signal(n.inputs['Color'], ctx, set()):
                    if tex.type in {'TEX_IMAGE', 'TEX_ENVIRONMENT'}:
                        image_input = True
                        reason = _missing_payload(tex)
                        if reason:
                            broken.add(f"{label} / {tex.name}: {reason}")
                        else:
                            textures.add(tex.image.name)
                    elif tex.type.startswith('TEX_') and tex.type != 'TEX_COORD':
                        textures.add('procedural / ' + tex.name)
                if textures:
                    maps.update(textures)
                elif not image_input:
                    fixed.add(label)
            if _source(inp) is not None and not recognized:
                custom.add('/'.join([n.name for n in stack] + [inp.node.name, inp.name]))
        missing.update(f"{mat.name_full} / {item}" for item in broken)
        unknown.update(f"{mat.name_full} / {kind}" for kind in unknown_here)
        if maps or bumps or fixed or broken or unknown_here or custom:
            details.append(dict(material=mat.name_full, normal_maps=sorted(maps),
                                bump_nodes=sorted(bumps), decoders_without_texture=sorted(fixed),
                                broken_image_inputs=sorted(broken), custom_normal_inputs=sorted(custom),
                                custom_image_routes=candidates,
                                unsupported_closures=sorted(unknown_here)))
    return {'present': any(d['normal_maps'] for d in details), 'materials': details,
            'missing_images': sorted(missing), 'unsupported_closures': sorted(unknown)}


def _feed(tree, value, input_socket):
    if isinstance(value, bpy.types.NodeSocket):
        tree.links.new(value, input_socket)
    else:
        input_socket.default_value = value


def _input(socket):
    out = _source(socket)
    return out if out is not None else socket.default_value


def _math(tree, op, a, b):
    n = tree.nodes.new('ShaderNodeMath')
    n.operation = op
    _feed(tree, a, n.inputs[0])
    _feed(tree, b, n.inputs[1])
    return n.outputs[0]


def _mix(tree, op, fac, a, b):
    n = tree.nodes.new('ShaderNodeMix')
    n.data_type = op
    inputs = _mix_inputs(n)
    for value, socket in zip((fac, a, b), inputs):
        _feed(tree, value, socket)
    return next(s for s in n.outputs if s.enabled)


def _vec(tree, op, a, b=None):
    n = tree.nodes.new('ShaderNodeVectorMath')
    n.operation = op
    _feed(tree, a, n.inputs[0])
    if b is not None:
        _feed(tree, b, n.inputs['Scale'] if op == 'SCALE' else n.inputs[1])
    return n.outputs['Vector']


def _smooth(tree):
    return tree.nodes.new('ShaderNodeNewGeometry').outputs['Normal']


def _inspected_over_group(tree, params, sockets, direction):
    """Send a computed normal and coverage across a private shader-group interface."""
    pair = []
    for typ, label in [('NodeSocketVector', 'Surface normal'), ('NodeSocketFloat', 'Coverage')]:
        port = tree.interface.new_socket(name='Inspection / ' + label, in_out=direction, socket_type=typ)
        pair.append(port.identifier)
    targets, outputs = params
    host = targets[0].id_data
    for src, ident in zip(sockets, pair):
        _feed(host, src, _socket(targets, ident))
    return tuple(_socket(outputs, ident) for ident in pair)


class _Surface:
    """Compute a coverage-weighted normal from the active shader graph."""

    def __init__(self):
        self.cache = {}
        self.private = set()
        self.unsupported = set()

    def read(self, inp, stack=()):
        tree = inp.id_data
        out = _source(inp)
        if out is None:
            return (0., 0., 0.), 0.
        key = (out.as_pointer(), tuple(n.as_pointer() for n in stack))
        if key not in self.cache:
            self.cache[key] = self.node(tree, out, stack)
        return self.cache[key]

    def node(self, tree, out, stack):
        n = out.node
        if n.mute or n.type == 'REROUTE':
            inp, ctx = _through(out, stack)
            return self.read(inp, ctx) if inp is not None else (_smooth(tree), 1.)
        if n.type == 'GROUP':
            if not n.node_tree:
                return _smooth(tree), 1.
            identifier = out.identifier
            if n.as_pointer() not in self.private:
                n.node_tree = n.node_tree.copy()
                self.private.add(n.as_pointer())
            inner = n.node_tree
            result = _output(inner)
            if not result:
                return _smooth(tree), 1.
            state = self.read(_socket(result.inputs, identifier), stack + (n,))
            return _inspected_over_group(inner, (result.inputs, n.outputs), state, 'OUTPUT')
        if n.type == 'GROUP_INPUT' and stack:
            argument = stack[-1]
            state = self.read(_socket(argument.inputs, out.identifier), stack[:-1])
            return _inspected_over_group(tree, (argument.inputs, n.outputs), state, 'INPUT')
        if n.type == 'MIX_SHADER':
            active = _branches(*n.inputs, stack)
            if len(active) == 1:
                return self.read(active[0], stack)
            va, ca = self.read(n.inputs[1], stack)
            vb, cb = self.read(n.inputs[2], stack)
            f = _input(n.inputs[0])
            return _mix(tree, 'VECTOR', f, va, vb), _mix(tree, 'FLOAT', f, ca, cb)
        if n.type == 'ADD_SHADER':
            a, ca = self.read(n.inputs[0], stack)
            b, cb = self.read(n.inputs[1], stack)
            return _vec(tree, 'ADD', a, b), _math(tree, 'MAXIMUM', ca, cb)
        if n.type in {'BSDF_TRANSPARENT', 'HOLDOUT'}:
            return (0., 0., 0.), 0.
        surface = _source(n.inputs.get('Normal'))
        if surface is None:
            surface = _smooth(tree)
        if n.type == 'BSDF_PRINCIPLED':
            coat = _source(n.inputs.get('Coat Normal'))
            if coat is not None and _constant(n.inputs['Coat Weight'], stack) != 0:
                surface = _mix(tree, 'VECTOR', _input(n.inputs['Coat Weight']), surface, coat)
            cover = _input(n.inputs['Alpha'])
            if isinstance(cover, float) and cover == 1:
                return surface, 1.
            return _vec(tree, 'SCALE', surface, cover), cover
        if not n.type.startswith('BSDF_') and n.type not in {'EMISSION', 'SUBSURFACE_SCATTERING'}:
            self.unsupported.add(n.bl_idname)
        return surface, 1.


def _emit(tree, normal, coverage, output):
    cam = tree.nodes.new('ShaderNodeVectorTransform')
    cam.vector_type = 'NORMAL'
    cam.convert_from = 'WORLD'
    cam.convert_to = 'CAMERA'
    _feed(tree, normal, cam.inputs[0])
    v = _vec(tree, 'NORMALIZE', cam.outputs[0])
    # Cycles camera space points +Z into the scene. Our data convention points
    # +Z towards the lens, while camera X is right and Y is up.
    v = _vec(tree, 'MULTIPLY', v, (.5, .5, -.5))
    rgb = _vec(tree, 'ADD', v, (.5, .5, .5))
    emit = tree.nodes.new('ShaderNodeEmission')
    _feed(tree, rgb, emit.inputs['Color'])
    surface = emit.outputs[0]
    if not isinstance(coverage, (int, float)) or coverage != 1:
        mix = tree.nodes.new('ShaderNodeMixShader')
        _feed(tree, coverage, mix.inputs[0])
        tree.links.new(tree.nodes.new('ShaderNodeBsdfTransparent').outputs[0], mix.inputs[1])
        tree.links.new(surface, mix.inputs[2])
        surface = mix.outputs[0]
    tree.links.new(surface, output.inputs['Surface'])


def _material(mat, attr, unsupported):
    local = mat.copy() if mat and mat.node_tree and not attr else bpy.data.materials.new('Turntable / normals')
    local.use_nodes = True
    tree = local.node_tree
    output = tree.get_output_node('CYCLES')
    if not output:
        output = tree.nodes.new('ShaderNodeOutputMaterial')
    if attr:
        node = tree.nodes.new('ShaderNodeAttribute')
        node.attribute_name = attr
        normal, coverage = node.outputs['Vector'], 1.
    elif mat and mat.node_tree:
        resolver = _Surface()
        normal, coverage = resolver.read(output.inputs['Surface'])
        unsupported.update(resolver.unsupported)
    else:
        normal, coverage = _smooth(tree), 1.
    # The snapshot already includes evaluated modifiers. Isolate the diagnostic
    # signal from separate volume and render-time displacement closures.
    for socket in ('Volume', 'Displacement'):
        if output.inputs.get(socket):
            for link in list(output.inputs[socket].links):
                tree.links.remove(link)
    _emit(tree, normal, coverage, output)
    return local


def _facets(mesh, matrix, attr):
    coords = np.empty((len(mesh.vertices), 3), 'f')
    mesh.vertices.foreach_get('co', coords.ravel())
    world = coords @ np.asarray(matrix)[:3, :3].T
    ids = np.empty(len(mesh.loops), 'i')
    mesh.loops.foreach_get('vertex_index', ids)
    starts = np.empty(len(mesh.polygons), 'i')
    mesh.polygons.foreach_get('loop_start', starts)
    ends = np.r_[starts[1:], len(ids)] - 1
    after = np.arange(1, len(ids) + 1)
    after[ends] = starts
    corners = world[ids]
    origins = np.repeat(corners[starts], ends - starts + 1, axis=0)
    area = np.add.reduceat(np.cross(corners - origins, corners[after] - origins), starts, axis=0)
    area /= np.maximum(np.linalg.norm(area, axis=1, keepdims=True), 1e-30)
    old = mesh.attributes.get(attr)
    if old:
        mesh.attributes.remove(old)
    a = mesh.attributes.new(attr, 'FLOAT_VECTOR', 'FACE')
    a.data.foreach_set('vector', area.astype('f').ravel())


def prepare_normals(scene, objects, mode):
    """Prepare one pass in a fresh disposable render scene; leave the source file intact."""
    if mode not in {'geometric', 'normalmap'}:
        raise ValueError('Expected geometric or normalmap.')
    if bpy.context.scene != scene:
        raise ValueError('Activate the specified scene before preparing normal passes.')
    objects = list(objects)
    deps = bpy.context.evaluated_depsgraph_get()
    private = bpy.data.collections.new('Turntable / ' + mode + ' surfaces')
    scene.collection.children.link(private)
    cache = {}
    unsupported = set()
    copied = 0
    attr = '__turntable_world_polygon_normal'
    # Collect evaluated meshes before hiding any dependencies or replacing shared materials.
    snapshot = []
    for original in objects:
        ev = original.evaluated_get(deps)
        mesh = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=deps)
        if not mesh.polygons:
            bpy.data.meshes.remove(mesh)
            continue
        mats = [s.material.original if s.material else None for s in ev.material_slots]
        snapshot.append((original, mesh, ev.matrix_world.copy(), mats))
    for original, mesh, matrix, mats in snapshot:
        ob = bpy.data.objects.new('Inspection / ' + original.name, mesh)
        private.objects.link(ob)
        ob.matrix_world = matrix
        ob.color = original.color
        ob.pass_index = original.pass_index
        if mode == 'geometric':
            _facets(mesh, matrix, attr)
            if attr not in cache:
                cache[attr] = _material(None, attr, unsupported)
            mesh.materials.clear()
            mesh.materials.append(cache[attr])
        else:
            if not mesh.materials:
                if None not in cache:
                    cache[None] = _material(None, None, unsupported)
                mesh.materials.append(cache[None])
            used = {p.material_index for p in mesh.polygons}
            for i in used:
                mat = mats[i] if i < len(mats) else None
                if mat not in cache:
                    cache[mat] = _material(mat, None, unsupported)
                mesh.materials[i] = cache[mat]
        copied += 1
    for ob in objects:
        ob.hide_render = True
    bpy.context.view_layer.material_override = None
    scene.render.engine = 'CYCLES'
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.dither_intensity = 0
    scene.view_settings.view_transform = 'Raw'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    return {'mode': mode, 'objects': copied, 'unsupported_closure_fallbacks': sorted(unsupported)}
