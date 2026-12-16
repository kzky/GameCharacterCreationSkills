"""Blender Cycles single-tile baking. See references/baking.md for supported graphs."""
import argparse
import fnmatch
import hashlib
import json
import sys
from pathlib import Path
import bpy
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from uv_check import inspect, triangles, read_uv
from mathutils import Vector

SOCKETS={'color':'Base Color', 'roughness':'Roughness', 'metallic':'Metallic',
         'normal':'Normal', 'emission':'Emission Color', 'alpha':'Alpha'}
CHANNELS=[*SOCKETS,'ao','height']


def args():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path,help='Target .blend or verified atlas.json')
    p.add_argument('out',type=Path)
    p.add_argument('--object',action='append',default=[],help='Repeatable target name glob')
    p.add_argument('--layer')
    p.add_argument('--size',type=int,choices=[256,512,1024,2048,4096,8192])
    p.add_argument('--margin',type=int)
    p.add_argument('--samples',type=int,default=4)
    p.add_argument('--maps',default='auto',help='auto or comma-separated '+','.join(CHANNELS))
    p.add_argument('--source',type=Path)
    p.add_argument('--pairs',type=Path,help='JSON mapping target name to source name list')
    p.add_argument('--extrusion',type=float,default=0)
    p.add_argument('--distance',type=float,default=0)
    p.add_argument('--maps-only',action='store_true')
    p.add_argument('--batch-world',action='store_true',help='Use one temporary bake mesh for world-space materials')
    p.add_argument('--prefix',default='',help='File prefix for this texture set, for example Body_')
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if a.source and (a.distance<=0 or a.extrusion<0):
        p.error('Projection needs a positive --distance and nonnegative --extrusion in scene units')
    if a.pairs and not a.source:
        p.error('--pairs requires --source')
    if a.samples<1:
        p.error('Expected positive --samples')
    if a.batch_world and a.source:
        p.error('World batching is for direct material baking only')
    if not all(ch.isalnum() or ch in '_-' for ch in a.prefix):
        p.error('Use letters, numbers, hyphens or underscores in the map prefix')
    return a


def load_targets(a):
    path=a.input.resolve(strict=True)
    doc={}
    if path.suffix.lower()=='.json':
        doc=json.loads(path.read_text(encoding='utf-8-sig'))
        if not doc.get('reopened') or not doc['atlas']['valid']:
            raise ValueError('Atlas has not passed verification')
        path=path.with_name('UV.blend')
    elif not a.object:
        raise ValueError('Specify --object for a .blend input')
    a.size=a.size or doc.get('size',4096)
    a.layer=a.layer or doc.get('layer')
    if a.margin is None:
        a.margin=max(1,int(doc.get('gutter',max(2,a.size//256))*a.size/doc.get('size',a.size)/2))
    if not 0<=a.margin<a.size/4:
        raise ValueError('Invalid padding')
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    ctx=bpy.context
    candidates=doc.get('targets',[o.name for o in ctx.scene.objects if o.type=='MESH'])
    for pat in a.object:
        if not any(fnmatch.fnmatchcase(n,pat) for n in candidates):
            raise ValueError('No target for '+pat)
    targets=[ctx.scene.objects[n] for n in candidates if not a.object or
             any(fnmatch.fnmatchcase(n,p) for p in a.object)]
    if not targets:
        raise ValueError('No targets selected')
    layers={next((l.name for l in o.data.uv_layers if l.active_render),None) for o in targets}
    if not a.layer and len(layers)==1:
        a.layer=layers.pop()
    geo=ctx.evaluated_depsgraph_get()
    charts=[]
    for o in targets:
        if o.library or o.data.library or o.name not in ctx.view_layer.objects or not o.visible_get() or o.hide_render:
            raise ValueError('Need a local visible target in the active layer: '+o.name)
        if not a.layer or a.layer not in o.data.uv_layers:
            raise ValueError('Specify a common --layer, missing on '+o.name)
        if any(m.show_render!=m.show_viewport or
               (m.type in {'SUBSURF','MULTIRES'} and m.show_render and m.levels!=m.render_levels)
               for m in o.modifiers):
            raise ValueError('Match render and viewport modifier levels on a bake copy: '+o.name)
        mesh=o.evaluated_get(geo).data
        charts.append(triangles(mesh,mesh.uv_layers[a.layer]))
    stats=inspect(np.concatenate(charts))
    if not stats['valid']:
        raise ValueError(f'Evaluated UVs require unique 0-1 coverage. Check modifiers and seams. {stats}')
    return path,targets,stats


def sources(a,targets):
    if not a.source:
        return {}
    pairs=json.loads(a.pairs.read_text(encoding='utf-8-sig')) if a.pairs else {o.name:[o.name] for o in targets}
    if set(pairs)!={o.name for o in targets} or not all(isinstance(v,list) and v for v in pairs.values()):
        raise ValueError('Supply one nonempty list per target')
    names=sorted({name for arr in pairs.values() for name in arr})
    with bpy.data.libraries.load(str(a.source.resolve(strict=True)),link=False) as (src,dst):
        missing=set(names)-set(src.objects)
        if missing:
            raise ValueError(f'Missing source meshes {missing}')
        dst.objects=names.copy()
    loaded=dict(zip(names,dst.objects))
    for o in loaded.values():
        if o.type!='MESH':
            raise ValueError('Convert source to evaluated mesh on a copy: '+o.name)
        bpy.context.scene.collection.objects.link(o)
        o.hide_viewport=o.hide_render=o.hide_select=False
        o.hide_set(False)
    bpy.context.view_layer.update()
    return {n:[loaded[k] for k in arr] for n,arr in pairs.items()}


def shader(m):
    if not m or not m.node_tree:
        raise ValueError('Expected node-based materials')
    output=m.node_tree.get_output_node('CYCLES')
    link=output.inputs['Surface'].links if output else []
    if not link or link[0].from_node.type!='BSDF_PRINCIPLED':
        raise ValueError('Inspect complex shader manually: '+m.name)
    return link[0].from_node,output


def materials(objects):
    result={}
    for o in objects:
        if not o.material_slots or any(not s.material for s in o.material_slots):
            raise ValueError('Assign materials to all slots on '+o.name)
        for slot in o.material_slots:
            result[slot.material]=shader(slot.material)
    return result


def choose(a,graphs):
    if a.maps=='auto':
        maps=['color']
        for key,socket in SOCKETS.items():
            if key=='color':
                continue
            if (a.source and key in ('normal','roughness','metallic')) or any(bs.inputs[socket].is_linked for bs,_ in graphs.values()):
                maps.append(key)
    else:
        maps=list(dict.fromkeys(a.maps.split(',')))
    if set(maps)-set(CHANNELS):
        raise ValueError('Invalid channels '+str(maps))
    return maps


def route(graphs,key):
    restore=[]
    if key in ('normal','ao'):
        return restore
    for m,(bs,out) in graphs.items():
        tree=m.node_tree
        socket=bs.inputs.get(SOCKETS.get(key,''))
        if key=='height':
            link=bs.inputs['Normal'].links
            if not link or link[0].from_node.type!='BUMP':
                raise ValueError('Height needs a direct Bump node on '+m.name)
            socket=link[0].from_node.inputs['Height']
        emit=tree.nodes.new('ShaderNodeEmission')
        if key=='coverage':
            emit.inputs['Color'].default_value=(1,1,1,1)
        elif socket.is_linked:
            tree.links.new(socket.links[0].from_socket,emit.inputs['Color'])
        else:
            v=socket.default_value
            emit.inputs['Color'].default_value=(v,v,v,1.) if isinstance(v,(int,float)) else v
        tree.links.new(emit.outputs[0],out.inputs['Surface'])
        restore.append((tree,bs,out,emit))
    return restore


def coverage(a,targets,src,graphs,receiver):
    """Compare direct target coverage against a white projected source, without padding."""
    restored=route(graphs,'coverage')+route(materials(targets),'coverage')
    masks=[]
    for project in (False,True):
        image=bpy.data.images.new('Coverage',a.size,a.size,alpha=False)
        image.colorspace_settings.name='Non-Color'
        for m,node in receiver.items():
            node.image=image
            m.node_tree.nodes.active=node
        for target in targets:
            bpy.ops.object.select_all(action='DESELECT')
            target.select_set(True)
            bpy.context.view_layer.objects.active=target
            if project:
                for obj in src[target.name]:
                    obj.select_set(True)
            bpy.ops.object.bake(type='EMIT',margin=0,use_clear=False,uv_layer=a.layer,
                use_selected_to_active=project,cage_extrusion=a.extrusion,max_ray_distance=a.distance)
        pixels=np.empty(len(image.pixels),dtype='f')
        image.pixels.foreach_get(pixels)
        masks.append(pixels[::4]>.5)
        del pixels
        for node in receiver.values():
            node.image=None
        bpy.data.images.remove(image)
    for tree,bs,out,emit in restored:
        tree.nodes.remove(emit)
        tree.links.new(bs.outputs[0],out.inputs['Surface'])
    total=int(masks[0].sum())
    missed=int((masks[0]&~masks[1]).sum())
    if not total or missed:
        raise RuntimeError(f'Projection missed {missed} of {total} target pixels. Check pair alignment, cage and ray distance.')
    return dict(pixels=total,missing=missed)


def world_batch(a,targets,graphs,maps):
    """Temporary triangulated receiver for static world-position signals and constants."""
    if 'ao' in maps:
        raise ValueError('Bake AO separately in the original scene')
    allowed={'BSDF_PRINCIPLED','OUTPUT_MATERIAL','NEW_GEOMETRY','TEX_NOISE','TEX_VORONOI',
             'BUMP','MIX_RGB','MIX','VALTORGB','VECT_MATH','MATH','MAP_RANGE','RGB','VALUE',
             'COMBXYZ','SEPXYZ','HUE_SAT','INVERT','GAMMA','BRIGHTCONTRAST','CLAMP','REROUTE','FRAME'}
    for m in graphs:
        for n in m.node_tree.nodes:
            if (n.type not in allowed or
                (n.type=='NEW_GEOMETRY' and any(s.is_linked and s.name!='Position' for s in n.outputs)) or
                (n.type in {'TEX_NOISE','TEX_VORONOI'} and not n.inputs['Vector'].is_linked)):
                raise ValueError('Use ordinary baking for object-dependent or complex shaders: '+m.name+' / '+n.name)
    dg=bpy.context.evaluated_depsgraph_get()
    materials_by_id={m:i for i,m in enumerate(graphs)}
    verts,faces,uvs,normals,slots=[],[],[],[],[]
    for o in targets:
        obj=o.evaluated_get(dg)
        m=obj.data
        mat=obj.matrix_world
        if mat.to_3x3().determinant()<=0:
            raise ValueError('Use ordinary baking for reversed transforms: '+o.name)
        inverse=mat.to_3x3().inverted().transposed()
        start=len(verts)
        verts.extend(mat @ v.co for v in m.vertices)
        uv=read_uv(m.uv_layers[a.layer])
        normal=[(inverse @ n.vector).normalized() for n in m.corner_normals]
        indices=[materials_by_id[s.material.original] for s in obj.material_slots]
        for tri in m.loop_triangles:
            faces.append(tuple(start+i for i in tri.vertices))
            slots.append(indices[tri.material_index])
            normals.extend(normal[i] for i in tri.loops)
            uvs.extend(uv[i] for i in tri.loops)
    mesh=bpy.data.meshes.new('World space bake copy')
    mesh.from_pydata(verts,[],faces,shade_flat=False)
    for m in graphs:
        mesh.materials.append(m)
    mesh.polygons.foreach_set('material_index',np.array(slots,dtype='i'))
    layer=mesh.uv_layers.new(name=a.layer,do_init=False)
    layer.uv.foreach_set('vector',np.array(uvs,dtype='f').ravel())
    mesh.normals_split_custom_set(normals)
    mesh.update()
    proxy=bpy.data.objects.new('Temporary bake surface',mesh)
    bpy.context.scene.collection.objects.link(proxy)
    bpy.context.view_layer.update()
    if len(mesh.loops)!=len(uvs) or not np.array_equal(read_uv(mesh.uv_layers[a.layer]),uvs):
        raise RuntimeError('Lost UV correspondence in temporary mesh')
    actual=np.empty(len(normals)*3,dtype='f')
    mesh.corner_normals.foreach_get('vector',actual)
    if np.min(np.sum(actual.reshape((-1,3))*np.asarray(normals),axis=1))<.9999:
        raise RuntimeError('Normals changed on temporary mesh. Use ordinary baking.')
    return proxy


def bake(a,targets,src,maps,graphs,report):
    ctx=bpy.context
    scene=ctx.scene
    scene.render.engine='CYCLES'
    scene.cycles.device='CPU'
    scene.cycles.samples=a.samples
    scene.cycles.use_denoising=False
    scene.render.bake.use_clear=False
    if a.batch_world:
        targets=[world_batch(a,targets,graphs,maps)]
    receiver={}
    for mat in materials(targets):
        receiver[mat]=mat.node_tree.nodes.new('ShaderNodeTexImage')
    for o in targets:
        o.hide_select=False
    if src:
        report['projection']=coverage(a,targets,src,graphs,receiver)
    # Batch self-baking. Project each pair separately to avoid neighboring hits.
    groups=[[o] for o in targets] if src else [targets]
    for key in maps:
        image=bpy.data.images.new('Bake_'+key,a.size,a.size,alpha=False,float_buffer=(key=='height'))
        if key not in ('color','emission'):
            image.colorspace_settings.name='Non-Color'
        if key=='normal':
            image.generated_color=(.5,.5,1.,1.)
        restore=route(graphs,key)
        for m,node in receiver.items():
            node.image=image
            m.node_tree.nodes.active=node
        for group in groups:
            active=group[0]
            bpy.ops.object.select_all(action='DESELECT')
            for obj in group+src.get(active.name,[]):
                obj.select_set(True)
            ctx.view_layer.objects.active=active
            op=bpy.ops.object.bake(type={'normal':'NORMAL','ao':'AO'}.get(key,'EMIT'),
                margin=a.margin,margin_type='EXTEND',use_clear=False,uv_layer=a.layer,
                use_selected_to_active=bool(src),use_cage=False,cage_extrusion=a.extrusion,
                max_ray_distance=a.distance,normal_space='TANGENT',normal_g='POS_Y')
            if 'FINISHED' not in op:
                raise RuntimeError('Bake failed: '+key)
        for tree,bs,out,emit in restore:
            tree.nodes.remove(emit)
            tree.links.new(bs.outputs[0],out.inputs['Surface'])
        if not image.is_dirty:
            raise RuntimeError('No pixels written for '+key)
        path=a.out/(a.prefix+key+('.exr' if key=='height' else '.png'))
        image.filepath_raw=str(path)
        image.file_format='OPEN_EXR' if key=='height' else 'PNG'
        image.save()
        for node in receiver.values():
            node.image=None
        bpy.data.images.remove(image)
        yield key,path


def bind(a,targets,paths):
    images={}
    for key,path in paths.items():
        img=bpy.data.images.load(str(path),check_existing=False)
        if key not in ('color','emission'):
            img.colorspace_settings.name='Non-Color'
        img.pack()
        images[key]=img
    copies={}
    for o in targets:
        if o.data.users>1:
            o.data=o.data.copy()
        for slot in o.material_slots:
            orig=slot.material
            if orig in copies:
                slot.material=copies[orig]
                continue
            mat=copies[orig]=orig.copy()
            slot.material=mat
            bs,_=shader(mat)
            tree=mat.node_tree
            uv=tree.nodes.new('ShaderNodeUVMap')
            uv.uv_map=a.layer
            uv.location=bs.location+Vector((-1150,0))
            for idx,(key,image) in enumerate(images.items()):
                tex=tree.nodes.new('ShaderNodeTexImage')
                tex.image=image
                tex.label='Baked '+key
                tex.location=(bs.location.x-870,bs.location.y-320*idx)
                tree.links.new(uv.outputs[0],tex.inputs['Vector'])
                value=tex.outputs['Color']
                if key=='normal':
                    normal=tree.nodes.new('ShaderNodeNormalMap')
                    normal.uv_map=a.layer
                    normal.location=(bs.location.x-450,tex.location.y)
                    tree.links.new(value,normal.inputs['Color'])
                    value=normal.outputs[0]
                if key in SOCKETS:
                    tree.links.new(value,bs.inputs[SOCKETS[key]])
                elif key=='height' and 'normal' not in paths:
                    link=bs.inputs['Normal'].links
                    if link and link[0].from_node.type=='BUMP':
                        tree.links.new(value,link[0].from_node.inputs['Height'])
    return {k:v.name for k,v in images.items()}


def main(a):
    path,targets,stats=load_targets(a)
    def originals():
        return {i.name:hashlib.sha256(i.packed_file.data).hexdigest() for i in bpy.data.images
                if i.packed_file and i.source=='FILE'}
    saved_images=originals()
    names=[o.name for o in targets]
    a.out=a.out.resolve()
    a.out.mkdir(parents=True,exist_ok=False)
    src=sources(a,targets)
    graphs=materials({o for group in src.values() for o in group} if src else targets)
    maps=choose(a,graphs)
    report=dict(target=str(path),objects=names,layer=a.layer,uv=stats,size=a.size,margin=a.margin,
        source=str(a.source) if a.source else None,channels=maps,files={},reopened=False)
    def log():
        (a.out/'bake.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    log()
    paths={}
    report.update(samples=a.samples,distance=a.distance,extrusion=a.extrusion,batch_world=a.batch_world,
                  pairs=json.loads(a.pairs.read_text(encoding='utf-8-sig')) if a.pairs else None)
    for key,file in bake(a,targets,src,maps,graphs,report):
        paths[key]=file
        report['files'][key]=dict(file=file.name,sha256=hashlib.sha256(file.read_bytes()).hexdigest())
        log()
    if a.maps_only:
        return
    # Reopen the pristine file to discard all temporary changes and projection objects.
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    targets=[bpy.data.objects[n] for n in names]
    packed=bind(a,targets,paths)
    dst=a.out/'Textured.blend'
    bpy.context.preferences.filepaths.file_preview_type='NONE'
    bpy.ops.wm.save_as_mainfile(filepath=str(dst),compress=True,relative_remap=True)
    bpy.ops.wm.open_mainfile(filepath=str(dst),load_ui=False,use_scripts=False)
    if not saved_images.items()<=originals().items():
        raise RuntimeError('A pre-existing packed texture changed or disappeared')
    report['preserved_images']=len(saved_images)
    for key,name in packed.items():
        im=bpy.data.images[name]
        if not im.packed_file or tuple(im.size)!=(a.size,a.size) or hashlib.sha256(im.packed_file.data).hexdigest()!=report['files'][key]['sha256']:
            raise RuntimeError('Packed image verification failed: '+name)
    for n in names:
        for slot in bpy.data.objects[n].material_slots:
            bs,_=shader(slot.material)
            for key in set(packed)&set(SOCKETS):
                node=bs.inputs[SOCKETS[key]].links[0].from_node
                if key=='normal':
                    node=node.inputs['Color'].links[0].from_node
                if node.image.name!=packed[key] or node.inputs['Vector'].links[0].from_node.uv_map!=a.layer:
                    raise RuntimeError('Material connection mismatch: '+n)
    report['reopened']=True
    log()
    print('Verified packed maps',maps,'for',len(names),'objects')


if __name__=='__main__':
    main(args())
