"""Run inside Blender with --python-exit-code 1 -P atlas.py -- INPUT OUT [options]."""
import argparse
import fnmatch
import hashlib
import json
import re
import sys
from pathlib import Path

import bpy
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from uv_check import inspect, read_uv, triangles


def args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--audit', action='store_true')
    p.add_argument('--collection')
    p.add_argument('--object', action='append', default=[], help='Repeatable case-sensitive glob')
    p.add_argument('--preset', choices=['mobile','standard','hero','cinematic'], default='standard')
    p.add_argument('--size', type=int, choices=[256,512,1024,2048,4096,8192])
    p.add_argument('--gutter', type=int)
    p.add_argument('--layer', default='BakeUV')
    p.add_argument('--feature', action='append', default=[], help='Object glob=linear density')
    p.add_argument('--repack', action='store_true', help='Copy existing unique charts into new atlas')
    p.add_argument('--repair', action='store_true', help='Add fresh layout for invalid or repeating UVs')
    p.add_argument('--angle', type=float, default=60)
    p.add_argument('--smart', action='store_true', help='Ignore artist seams on new charts')
    p.add_argument('--smooth-new',action='store_true',help='Smooth subdivision UVs only on previously unmapped meshes')
    p.add_argument('--resolve-from',type=Path,help='Prior atlas.json listing individual evaluated conflicts on this model')
    p.add_argument('--protect-pixels',action='store_true',help='Enlarge automatic UV faces missed by raster sampling')
    p.add_argument('--shape', choices=['AABB','CONVEX','CONCAVE'], default='CONVEX')
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    a.size = a.size or dict(mobile=2048, standard=4096, hero=4096, cinematic=8192)[a.preset]
    if a.gutter is None:
        a.gutter = max(2, a.size//256)
    if not 0 < a.gutter < a.size/4 or not 1 <= a.angle <= 89:
        p.error('Invalid gutter or angle')
    return a


def density(name, overrides):
    for spec in reversed(overrides):
        glob, value = spec.rsplit('=', 1)
        if fnmatch.fnmatchcase(name, glob):
            if not 0 < float(value) <= 10:
                raise ValueError(spec)
            return float(value)
    for pattern, weight in [('iris|pupil|eye[ .•]|eyeball',2.5),
                            ('face|facial|eyelid|lip|cranial|muzzle|snout|cheek|brow|jaw|head\\b|bust\\b',2),
                            ('finger|thumb|hand|emblem|insignia|engraving|jewel|pendant',1.5),
                            ('sole|concealed|hidden',.5)]:
        if re.search(r'\b('+pattern+')',name,re.I):
            return weight
    return 1.


def fingerprint(obj):
    return {l.name: hashlib.sha256(read_uv(l).tobytes()).hexdigest() for l in obj.data.uv_layers}


def inventory(o, a):
    m = o.data
    render = next((l for l in m.uv_layers if l.active_render), m.uv_layers.active)
    mats = [s.material for s in o.material_slots if s.material]
    nodes = [n for mat in mats if mat.node_tree for n in mat.node_tree.nodes]
    images = sorted({n.image.name for n in nodes if n.type=='TEX_IMAGE' and n.image})
    status = inspect(triangles(m,render)) if render else None
    action = 'unwrap'
    if render:
        if status['valid']:
            action = 'repack' if a.repack else 'preserve'
        else:
            action = 'repair' if a.repair else 'preserve-review'
    if m.library or o.library or not len(m.polygons):
        action = 'skip'
    return dict(object=o.name, action=action, density=density(o.name,a.feature),
                layers=fingerprint(o), render=render.name if render else None,
                check=status, images=images, materials=[mat.name for mat in mats],
                nodes=sorted({n.type for n in nodes}), modifiers=[m.type for m in o.modifiers],
                faces=len(m.polygons))


def temp_mesh(group, method):
    verts, faces, seams, ranges = [], [], [], []
    offset = 0
    for o, row in group:
        m = o.data
        base = len(verts)
        # Scaling the disconnected components before averaging sets linear density.
        mat = o.matrix_world.to_3x3() * row['density']
        verts.extend(mat @ v.co for v in m.vertices)
        faces.extend([i+base for i in f.vertices] for f in m.polygons)
        seams.extend((e.vertices[0]+base, e.vertices[1]+base) for e in m.edges if e.use_seam)
        ranges.append((offset, offset+len(m.loops)))
        offset += len(m.loops)
    mesh = bpy.data.meshes.new('Temporary unwrap')
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if len(mesh.loops) != offset:
        raise RuntimeError('Loop correspondence failed')
    if method == 'seams':
        marked = {tuple(sorted(e)) for e in seams}
        for e in mesh.edges:
            e.use_seam = e.key in marked
    obj = bpy.data.objects.new('Temporary unwrap',mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    layer = mesh.uv_layers.new(name='Charts')
    return mesh, ranges, layer


def unwrap(group, method, a, layouts=None):
    mesh, ranges, layer = temp_mesh(group, method)
    if layouts is not None:
        xy = np.concatenate([layouts[o.name] for o, _ in group])
        layer.uv.foreach_set('vector', xy.astype('f').ravel())
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')
    if method == 'smart':
        bpy.ops.uv.smart_project(angle_limit=np.deg2rad(a.angle),correct_aspect=False)
    elif method == 'seams':
        bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=.001, correct_aspect=False)
    else:
        bpy.ops.uv.average_islands_scale()
        bpy.ops.uv.pack_islands(rotate=True, margin_method='FRACTION',
                                margin=a.gutter/(2*a.size), shape_method=a.shape)
    bpy.ops.object.mode_set(mode='OBJECT')
    xy = read_uv(mesh.uv_layers.active)
    data = {o.name:xy[i:j].copy() for (o,_),(i,j) in zip(group,ranges)}
    bpy.data.objects.remove(bpy.context.object,do_unlink=True)
    bpy.data.meshes.remove(mesh)
    return data


def cut_conflicts(o, row, xy):
    """Isolate only folded faces in automatic charts. Keep artist seams for review."""
    mesh = o.data
    tri = mesh.loop_triangles
    indices = np.empty(3*len(tri), dtype='i')
    tri.foreach_get('loops', indices)
    t = xy[indices.reshape((-1,3))].astype(float)
    pairs = []
    inspect(t, conflicts=pairs)
    cut = set()
    folded = set()
    for a,b in pairs:
        i, j = tri[a].polygon_index, tri[b].polygon_index
        if i==j:
            folded.add(i)
        if i not in cut and j not in cut:
            cut.add(min([i,j],key=lambda k:mesh.polygons[k].area))
    for idx in cut:
        f = mesh.polygons[idx]
        # New local projection, offset to separate UV edges before island packing.
        inv = f.normal.to_track_quat('Z','Y').inverted()
        points = np.array([tuple((inv @ mesh.vertices[i].co).xy) for i in f.vertices])
        sides = np.roll(points,-1,axis=0)-points
        turn = sides[:,0]*np.roll(sides[:,1],-1)-sides[:,1]*np.roll(sides[:,0],-1)
        if idx in folded or np.min(turn)<=0:
            folded.add(idx)
            angles = np.arange(len(points)) * (2*np.pi/len(points))
            points = np.column_stack((np.cos(angles), np.sin(angles)))
        points -= points.mean(0)
        xy[list(f.loop_indices)] = points/max(np.ptp(points),1e-12)*.05 + (.4+idx*1e-7,.4)
    row['isolated_faces'] = sorted(cut)
    row['folded_faces'] = sorted(folded)


def svg(path, arrays, size):
    with path.open('w',encoding='utf-8') as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}"><rect width="100%" height="100%" fill="#112233"/>')
        for i, t in enumerate(arrays):
            color = ['#6be2c1','#7cbdf4','#fbc289','#dc99ef'][i%4]
            f.write(f'<path fill="{color}" stroke="#152332" stroke-width=".4" d="')
            for p in t*size:
                f.write('M'+'L'.join(f'{x:.2f},{size-y:.2f}' for x,y in p)+'Z')
            f.write('"/>')
        f.write('</svg>')


def mesh_signature(mesh):
    """Check the entire evaluated surface, material indices and named weights after reopening."""
    h=hashlib.sha256()
    for data,field,count,dtype in [(mesh.vertices,'co',3,'f'),(mesh.loops,'vertex_index',1,'i'),
            (mesh.polygons,'loop_start',1,'i'),(mesh.polygons,'material_index',1,'i'),
            (mesh.polygons,'use_smooth',1,'?')]:
        values=np.empty(len(data)*count,dtype=dtype)
        data.foreach_get(field,values)
        h.update(values.tobytes())
    for v in mesh.vertices:
        if v.groups:
            h.update(repr((v.index,sorted((w.group,w.weight) for w in v.groups))).encode())
    return h.hexdigest()


def realize(group, prior, ctx):
    """Realize only conflicting static generators on a previously unmapped copy."""
    old=json.loads(prior.read_text(encoding='utf-8-sig'))
    failed={r['object']:r for r in old['objects'] if r.get('evaluated',{}).get('valid') is False}
    if not failed:
        raise ValueError('No individual evaluated UV conflicts in report')
    dg=ctx.evaluated_depsgraph_get()
    changes=[]
    for o,r in group:
        previous=failed.get(o.name)
        if not previous or r['layers']:
            continue
        mods=r['modifiers']
        if not set(mods)&{'MIRROR','SOLIDIFY','BEVEL'}:
            continue
        if (previous['faces']!=r['faces'] or previous['modifiers']!=mods or
                previous['materials']!=r['materials']):
            raise ValueError('Stale conflict report for '+o.name)
        if (set(mods)-{'MIRROR','SOLIDIFY','BEVEL','WEIGHTED_NORMAL'} or o.data.shape_keys
                or o.animation_data or o.data.animation_data or o.data.users!=1
                or any(not m.show_render or not m.show_viewport for m in o.modifiers)):
            raise ValueError('Review animated, linked or mixed modifier stack manually: '+o.name)
        evaluated=o.evaluated_get(dg)
        snapshot=bpy.data.meshes.new_from_object(evaluated,preserve_all_data_layers=True,depsgraph=dg)
        if mesh_signature(snapshot)!=mesh_signature(evaluated.data):
            raise RuntimeError('Evaluation changed during snapshot: '+o.name)
        changes.append((o,r,snapshot))
    for o,r,snapshot in changes:
        r['original_faces']=r['faces']
        r['faces']=len(snapshot.polygons)
        r['realized']=r['modifiers']
        r['surface_sha256']=mesh_signature(snapshot)
        r['vertex_groups']=[g.name for g in o.vertex_groups]
        o.modifiers.clear()
        o.data=snapshot
    ctx.view_layer.update()
    return [o.name for o,r,snapshot in changes]


def main(a):
    src, out = a.input.resolve(strict=True), a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(src),load_ui=False,use_scripts=False)
    ctx = bpy.context
    pool = bpy.data.collections[a.collection].all_objects if a.collection else ctx.scene.objects
    objects = sorted((o for o in pool if o.type=='MESH' and (not a.object or
        any(fnmatch.fnmatchcase(o.name,pat) for pat in a.object))),key=lambda o:o.name)
    if not objects:
        raise ValueError('No matching mesh objects')
    for pattern in a.object + [s.rsplit('=',1)[0] for s in a.feature]:
        if not any(fnmatch.fnmatchcase(o.name,pattern) for o in objects):
            raise ValueError('Unmatched pattern '+pattern)
    rows = [inventory(o,a) for o in objects]
    group = [(o,r) for o,r in zip(objects,rows) if r['action'] in ('unwrap','repack','repair')]
    report = dict(source=str(src),size=a.size,gutter=a.gutter,layer=a.layer,objects=rows,
                  targets=[o.name for o,_ in group],other_types=sorted({o.type for o in pool if o.type!='MESH'}))
    def packed_hashes():
        return {im.name:hashlib.sha256(im.packed_file.data).hexdigest()
                for im in bpy.data.images if im.packed_file and im.source=='FILE'}
    report['packed_images'] = packed_hashes()
    report['missing_files'] = sorted(im.name for im in bpy.data.images if not im.packed_file
        and im.source=='FILE' and im.filepath and not Path(bpy.path.abspath(im.filepath,library=im.library)).is_file())
    def log():
        (out/'atlas.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    log()
    if a.audit or not group:
        print('Inventory only',len(rows),'meshes',len(group),'candidate targets')
        return
    if any(a.layer in o.data.attributes for o,_ in group):
        raise ValueError('Choose an unused --layer name')
    if ctx.mode!='OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    if a.resolve_from:
        report['realized']=realize(group,a.resolve_from,ctx)
        log()
    selected, active = list(ctx.selected_objects), ctx.view_layer.objects.active
    bpy.ops.object.select_all(action='DESELECT')
    sync = ctx.tool_settings.use_uv_select_sync
    ctx.tool_settings.use_uv_select_sync = False
    charts = {}
    for o,r in group:
        if r['action']=='repack':
            charts[o.name] = read_uv(o.data.uv_layers[r['render']])
            r['method']='reuse'
        else:
            r['method']='seams' if not a.smart and any(e.use_seam for e in o.data.edges) else 'smart'
    for method in ('smart','seams'):
        subset = [(o,r) for o,r in group if r['method']==method]
        if subset:
            charts.update(unwrap(subset,method,a))
    for o,r in group:
        if r['method']=='smart':
            cut_conflicts(o,r,charts[o.name])
    xy = unwrap(group,'pack',a,charts)
    if a.protect_pixels:
        from pixel_guard import protect
        report['sampling']=protect(group,xy,a.size,a.gutter)
    ctx.tool_settings.use_uv_select_sync = sync
    ctx.view_layer.objects.active = active
    for o in selected:
        o.select_set(True)
    arrays = []
    for o,r in group:
        if o.data.users>1:
            o.data = o.data.copy()
        m = o.data
        old = m.uv_layers.active
        name = old.name if old else None
        layer = m.uv_layers.new(name=a.layer,do_init=False)
        if not layer or layer.name != a.layer:
            raise RuntimeError('Cannot add requested UV layer to '+o.name)
        layer.uv.foreach_set('vector',xy[o.name].ravel())
        if name:
            m.uv_layers.active = m.uv_layers[name]
            m.uv_layers[r['render']].active_render = True
        elif a.smooth_new:
            for mod in o.modifiers:
                if mod.type in {'SUBSURF','MULTIRES'}:
                    r.setdefault('uv_smoothing_changes',{})[mod.name]=[mod.uv_smooth,'SMOOTH_ALL']
                    mod.uv_smooth='SMOOTH_ALL'
        m.update()
        arrays.append(triangles(m,layer))
        r['result'] = inspect(arrays[-1],False)
    report['atlas'] = inspect(np.concatenate(arrays))
    svg(out/'layout.svg',arrays,a.size)
    log()
    if not report['atlas']['valid']:
        raise RuntimeError('Atlas requires correction. Inspect atlas.json and layout.svg before baking')
    dst = out/'UV.blend'
    ctx.preferences.filepaths.file_preview_type='NONE'
    bpy.ops.wm.save_as_mainfile(filepath=str(dst),compress=True,relative_remap=True)
    bpy.ops.wm.open_mainfile(filepath=str(dst),load_ui=False,use_scripts=False)
    for row in rows:
        o = bpy.data.objects[row['object']]
        current = fingerprint(o)
        if 'realized' in row and (mesh_signature(o.data)!=row['surface_sha256'] or
                [g.name for g in o.vertex_groups]!=row['vertex_groups'] or
                [s.material.name for s in o.material_slots if s.material]!=row['materials']):
            raise RuntimeError('Realized geometry, groups or materials changed on '+o.name)
        if len(o.data.polygons)!=row['faces'] or any(current.get(k)!=v for k,v in row['layers'].items()):
            raise RuntimeError('Original UVs or face count changed on '+o.name)
        if row['render'] and not o.data.uv_layers[row['render']].active_render:
            raise RuntimeError('Render UV changed on '+o.name)
        if o.name in xy and not np.array_equal(read_uv(o.data.uv_layers[a.layer]),xy[o.name]):
            raise RuntimeError('Reopened UV mismatch '+o.name)
    if report['packed_images']!=packed_hashes():
        raise RuntimeError('Packed image inventory changed')
    dg=bpy.context.evaluated_depsgraph_get()
    evaluated=[]
    for row in rows:
        if row['object'] not in xy:
            continue
        o=bpy.data.objects[row['object']]
        mesh=o.evaluated_get(dg).data
        if a.layer not in mesh.uv_layers:
            row['evaluated']={'valid':False,'reason':'No UVs after modifiers'}
            continue
        t=triangles(mesh,mesh.uv_layers[a.layer])
        evaluated.append(t)
        row['evaluated']=inspect(t) if o.modifiers else row['result']
    report['evaluated']=inspect(np.concatenate(evaluated)) if len(evaluated)==len(group) else {'valid':False}
    if not report['evaluated']['valid']:
        print('Base atlas saved. Resolve evaluated UVs before a unique bake.',
              [row['object'] for row in rows if not row.get('evaluated',{}).get('valid',True)])
    report['reopened']=True
    log()
    print('Verified',len(group),'new mappings',report['atlas'])


if __name__=='__main__':
    main(args())
