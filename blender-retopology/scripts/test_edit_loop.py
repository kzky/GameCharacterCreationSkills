"""Test one named closed row on a disposable copy of an editable mesh in Blender."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys

import bmesh
import bpy


def single_cycle(edges):
    neighbors = {}
    for edge in edges:
        a, b = (vertex.index for vertex in edge.verts)
        neighbors.setdefault(a, set()).add(b)
        neighbors.setdefault(b, set()).add(a)
    if not neighbors or any(len(adjacent) != 2 for adjacent in neighbors.values()):
        return False
    pending = [next(iter(neighbors))]
    visited = set()
    while pending:
        vertex = pending.pop()
        if vertex not in visited:
            visited.add(vertex)
            pending.extend(neighbors[vertex] - visited)
    return len(visited) == len(neighbors)


def select_from_edge(mesh, edge_id, operator):
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    bm.edges.ensure_lookup_table()
    edge = bm.edges[edge_id]
    edge.select_set(True)
    bm.select_history.add(edge)
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    if operator() != {'FINISHED'}:
        raise RuntimeError(f"Blender could not select from edge {edge_id}.")
    return {edge for edge in bmesh.from_edit_mesh(mesh).edges if edge.select}


def inspect_row(mesh, members, report):
    # Inspect the complete raw cage even if its artist hid a patch in Edit Mode.
    bpy.ops.mesh.reveal(select=False)
    bm = bmesh.from_edit_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    members_edges = {edge for edge in bm.edges
                     if all(vertex.index in members for vertex in edge.verts)}
    if len(members_edges) != len(members) or not single_cycle(members_edges):
        raise ValueError("Positive-weight group members must form one closed edge cycle.")
    base = bm.verts[min(members)]
    loop_seed = min(edge.index for edge in base.link_edges if edge in members_edges)
    side_edges = sorted(edge.index for edge in base.link_edges if edge not in members_edges)
    loop = select_from_edge(mesh, loop_seed, bpy.ops.mesh.select_edge_loop_multi)
    report["loop_edges"] = len(loop)
    report["loop_matches_group"] = single_cycle(loop) and loop == members_edges
    if not report["loop_matches_group"]:
        raise ValueError("Blender loop selection did not follow the complete named row.")

    # Either adjacent quad strip can be cut. Test candidates in stable order so
    # a pole or an open boundary on the first side cannot conceal a usable strip.
    report["ring_attempts"] = []
    for edge_id in side_edges:
        ring = select_from_edge(mesh, edge_id, bpy.ops.mesh.select_edge_ring_multi)
        hits = [[v.index for v in e.verts if v.index in members] for e in ring]
        matches = (all(len(hit) == 1 for hit in hits)
                   and sorted(v for hit in hits for v in hit) == sorted(members))
        quad_strip = all(len(e.link_faces) == 2 and all(len(f.verts) == 4 for f in e.link_faces)
                         for e in ring)
        report["ring_attempts"].append(dict(seed_edge=edge_id, ring_edges=len(ring),
                                            crosses_each_member_once=matches, quad_strip=quad_strip))
        if matches and quad_strip:
            break
    else:
        raise ValueError("No adjacent closed quad strip crossed every named vertex once.")

    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    nverts, nfaces = len(bm.verts), len(bm.faces)
    result = bpy.ops.mesh.loopcut(number_cuts=1, smoothness=0, object_index=0,
                                  edge_index=edge_id, mesh_select_mode_init=(False, True, False))
    if result != {'FINISHED'}:
        raise ValueError("Blender could not cut the selected quad strip.")
    bm = bmesh.from_edit_mesh(mesh)
    bm.verts.index_update()
    inserted = {e for e in bm.edges if e.select}
    delta_vertices, delta_faces = len(bm.verts) - nverts, len(bm.faces) - nfaces
    report.update(cut_seed_edge=edge_id, cut_added_vertices=delta_vertices,
                  cut_added_faces=delta_faces, cut_selected_edges=len(inserted),
                  cut_is_single_cycle=single_cycle(inserted))
    if not (report["cut_is_single_cycle"]
            and len(inserted) == delta_vertices == delta_faces == len(members)):
        raise ValueError("The cut did not insert one complete row of the expected size.")


@contextmanager
def edit_viewport():
    window = bpy.context.window
    area = next((a for a in window.screen.areas if a.type == 'VIEW_3D'), None)
    if area is None:
        area = max(window.screen.areas, key=lambda item: item.width * item.height)
    original_type = area.type
    try:
        if original_type != 'VIEW_3D':
            area.type = 'VIEW_3D'
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with bpy.context.temp_override(window=window, area=area, region=region):
            yield
    finally:
        if original_type != 'VIEW_3D':
            area.type = original_type


def test_in_copy(obj, group, report):
    members = {v.index for v in obj.data.vertices
               if any(w.group == group.index and w.weight > 0 for w in v.groups)}
    report["named_vertices"] = len(members)
    if len(members) < 3:
        raise ValueError("A closed row needs at least three positive-weight vertices.")
    with edit_viewport():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        mesh = obj.data.copy()
        probe = bpy.data.objects.new("Temporary loop test", mesh)
        bpy.context.scene.collection.objects.link(probe)
        try:
            bpy.ops.object.select_all(action='DESELECT')
            probe.select_set(True)
            bpy.context.view_layer.objects.active = probe
            bpy.context.tool_settings.mesh_select_mode = (False, True, False)
            bpy.ops.object.mode_set(mode='EDIT')
            inspect_row(mesh, members, report)
        finally:
            if probe.mode == 'EDIT':
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(probe, do_unlink=True)
            bpy.data.meshes.remove(mesh)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--object", required=True, help="Mesh object in the active scene.")
    parser.add_argument("--group", required=True, help="Vertex group identifying exactly one closed row.")
    parser.add_argument("--out", type=Path, help="Write the result to this JSON file as well as stdout.")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    if args.out and args.out.suffix.lower() != ".json":
        parser.error("--out must name a JSON file.")
    report = dict(file=bpy.data.filepath, object=args.object, group=args.group, passed=False)
    try:
        obj = bpy.context.scene.objects.get(args.object)
        if obj is None or obj.type != 'MESH':
            raise ValueError("Object must name an editable mesh in the active scene.")
        group = obj.vertex_groups.get(args.group)
        if group is None:
            raise ValueError(f"Could not find vertex group {args.group!r}.")
        test_in_copy(obj, group, report)
        report["passed"] = True
    except (ValueError, RuntimeError) as error:
        report["reason"] = str(error)
    payload = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload + "\n", encoding="utf-8")
    print(payload, flush=True)
    if not report["passed"]:
        raise RuntimeError(report["reason"])


if __name__ == "__main__":
    main()
