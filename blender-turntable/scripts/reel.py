"""Final showcase pass. Work in the reopened model, never save scene changes."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

import bpy

from reel_camera import Blocking, studio


def make_showcase(source, args, directory, passes, scene, orbit, device):
    order = [key for key in ("wireframe","geometric","normalmap","pbr")
             if passes.get(key, {}).get("status") == "rendered"]
    inspection = len(order) >= 2 if not args.reel_preview else any(
        k in args.passes for k in ("wireframe","geometric"))
    if args.reel_preview and not inspection and "normalmap" in args.passes:
        from normal_pass import normal_map_usage
        inspection = normal_map_usage(orbit["objects"], verified_custom_materials=args.custom_map_material)["present"]
    rig = Blocking(scene, orbit, args)
    shots = rig.plan(args, inspection)
    width, height = rig.width, rig.height
    if args.reel_preview:
        scale = min(1., 540/max(width,height))
        width, height = round(width*scale), round(height*scale)
    render = scene.render
    render.resolution_x, render.resolution_y = width, height
    render.image_settings.color_mode = "RGB"
    render.image_settings.compression = 8
    render.film_transparent = False
    if args.lighting == "studio":
        rig.rig = studio(scene, rig.size, rig.floor)
    scene.cycles.samples = min(args.samples, 4 if args.reel_preview else 16)
    title = (args.reel_title or "").strip() or source.stem.replace("_"," ").strip() or source.stem
    report = dict(device=device, lighting=args.lighting, title=title, passes=order,
                  references=[str(path) for path in args.reel_reference],
                  shots=[{k:v for k,v in shot.items() if k != "path"} for shot in shots])
    with TemporaryDirectory(dir=directory, prefix=".showcase-") as temp:
        work = Path(temp)
        for shot in shots:
            n = shot["count"]
            for j in ([0,n//2,n-1] if args.reel_preview else range(n)):
                rig.place(shot,j)
                frame = shot["start"]+j
                path = (directory if args.reel_preview else work) / f"camera-{frame:04d}.png"
                render.filepath = str(path)
                bpy.ops.render.render(write_still=True, scene=scene.name)
        if args.reel_preview:
            return dict(report, status="preview", size=[width,height], pattern="camera-*.png")
        # Free the persistent geometry and textures before compositing the film.
        render.use_persistent_data = False
        from reel_edit import compose
        movie = source.stem + " - Showcase reel.mp4"
        cover = source.stem + " - Reel cover.png"
        result = compose(work, directory, movie, width, height, shots, title, order, args)
        shutil.copyfile(work / "camera-0060.png", directory / cover)
        return dict(report, status="rendered", file=movie, cover=cover, **result)
