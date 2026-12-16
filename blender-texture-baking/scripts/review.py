"""Render matched PBR views and a checker pass without saving scene edits."""
import argparse
import fnmatch
import sys
from pathlib import Path
import bpy
from mathutils import Vector

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('before',type=Path)
p.add_argument('after',type=Path)
p.add_argument('out',type=Path)
p.add_argument('--layer',default='BakeUV')
p.add_argument('--object',action='append',default=[])
p.add_argument('--camera',help='Use a saved camera and its scene lights, otherwise isolate subjects in a studio')
p.add_argument('--view',choices=['front','back','left','right','above','oblique'],default='front')
p.add_argument('--size',type=int,default=768)
p.add_argument('--samples',type=int,default=8)
p.add_argument('--checks',type=int,default=48)
p.add_argument('--small',type=int,default=192)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
out=a.out.resolve()
out.mkdir(parents=True,exist_ok=False)


def studio(scene,objects,frame):
    for obj in scene.objects:
        if obj not in objects:
            obj.hide_render=True
    scene.world=bpy.data.worlds.new('Studio')
    scene.world.color=(.85,.85,.85)
    if scene.world.node_tree:
        bg=next((n for n in scene.world.node_tree.nodes if n.type=='BACKGROUND'),None)
        if bg:
            bg.inputs['Color'].default_value=(.85,.85,.85,1)
    cam=bpy.data.objects.new('Studio camera',bpy.data.cameras.new('Review'))
    scene.collection.objects.link(cam)
    scene.camera=cam
    cam.data.type='ORTHO'
    direction=Vector(dict(front=(0,-1,0),back=(0,1,0),left=(-1,0,0),right=(1,0,0),
                     above=(0,0,1),oblique=(.55,-1,.38))[a.view]).normalized()
    q=(-direction).to_track_quat('-Z','Y')
    if frame is None:
        dg=bpy.context.evaluated_depsgraph_get()
        coords=[q.inverted() @ (o.matrix_world @ Vector(v)) for o in objects
                for v in o.evaluated_get(dg).bound_box]
        lo=Vector(map(min,zip(*coords)))
        hi=Vector(map(max,zip(*coords)))
        frame=(q @ ((lo+hi)*.5),max(hi-lo)*1.1)
    center,width=frame
    cam.location=center+direction*(width*2)
    cam.rotation_euler=q.to_euler()
    cam.data.ortho_scale=width
    cam.data.clip_start=width*.001
    cam.data.clip_end=width*6
    for vec,strength in [((.6,-.9,-1),3.),((-.6,.2,-.4),1.1)]:
        light=bpy.data.lights.new('Review sun','SUN')
        light.energy=strength
        light.angle=.3
        obj=bpy.data.objects.new('Studio',light)
        scene.collection.objects.link(obj)
        obj.rotation_euler=(q @ Vector(vec)).to_track_quat('-Z','Y').to_euler()
    return frame


def checker(scene,objects):
    mat=bpy.data.materials.new('Checker')
    if not mat.node_tree:
        mat.use_nodes=True
    tree=mat.node_tree
    uv=tree.nodes.new('ShaderNodeUVMap')
    uv.uv_map=a.layer
    tex=tree.nodes.new('ShaderNodeTexChecker')
    tex.inputs['Scale'].default_value=a.checks
    tex.inputs[1].default_value=(.85,.85,.85,1)
    tex.inputs[2].default_value=(.02,.08,.15,1)
    tree.links.new(uv.outputs[0],tex.inputs[0])
    emit=tree.nodes.new('ShaderNodeEmission')
    tree.links.new(tex.outputs[0],emit.inputs['Color'])
    tree.links.new(emit.outputs[0],tree.get_output_node('CYCLES').inputs['Surface'])
    count=0
    for o in objects:
        if a.layer in o.data.uv_layers:
            count+=1
            for slot in o.material_slots:
                slot.link='OBJECT'
                slot.material=mat
            if not o.material_slots:
                o.data.materials.append(mat)
    return count


def render(scene,label,size,ratio):
    scene.render.resolution_x=round(size*min(1,ratio))
    scene.render.resolution_y=round(size*min(1,1/ratio))
    scene.render.filepath=str(out/(label+'.png'))
    bpy.ops.render.render(write_still=True)


frame=None
for label,path in [('before',a.before),('after',a.after)]:
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve(strict=True)),load_ui=False,use_scripts=False)
    scene=bpy.context.scene
    objects=[o for o in scene.objects if o.type=='MESH' and not o.hide_render and
             (not a.object or any(fnmatch.fnmatchcase(o.name,pat) for pat in a.object))]
    if not objects:
        raise ValueError('No matching meshes')
    ratio=1
    if a.camera:
        scene.camera=scene.objects[a.camera]
        ratio=scene.render.resolution_x/scene.render.resolution_y
    else:
        frame=studio(scene,objects,frame)
    scene.render.engine='CYCLES'
    scene.cycles.device='CPU'
    scene.cycles.samples=a.samples
    scene.cycles.use_denoising=False
    scene.render.use_compositing=False
    scene.render.use_sequencer=False
    scene.render.use_border=False
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGBA'
    scene.render.image_settings.color_depth='8'
    scene.render.film_transparent=True
    render(scene,label,a.size,ratio)
    if a.small:
        render(scene,label+'-small',a.small,ratio)
    if label=='after' and a.checks and checker(scene,objects):
        render(scene,'checker',a.size,ratio)
