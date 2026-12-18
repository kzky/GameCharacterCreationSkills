"""Render synchronized inspection movies, a wipe comparison and a cinematic reel."""
import argparse
import json
import os
import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from movie import encode_movie
from comparison import compare_movies
from normal_pass import normal_map_usage, prepare_normals
from orbit_scene import prepare_scene, set_angle, setup_studio
from wire_pass import prepare_wire


LABEL = {
    "geometric": "Geometric normals",
    "normalmap": "Normal-mapped normals",
    "wireframe": "Wireframe",
    "pbr": "PBR",
}


def options(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, help="Directory for the movies and turntable.json")
    p.add_argument("--scene", help="Scene name (defaults to the saved active scene)")
    p.add_argument("--collection", help="Subject collection, including child collections")
    p.add_argument("--frame", type=int, help="Freeze this scene frame (defaults to the saved frame)")
    p.add_argument("--passes", nargs="+", choices=LABEL, default=list(LABEL))
    p.add_argument("--custom-map-material", action="append", default=[], metavar="NAME",
                   help="Confirm an image-backed custom normal decoder on this material (repeatable)")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1350)
    p.add_argument("--frames", type=int, default=192)
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--front", choices=["-Y", "+Y", "-X", "+X"], default="-Y", help="Camera side at the start")
    p.add_argument("--elevation", type=float, default=3, help="Camera elevation above horizontal, in degrees")
    p.add_argument("--margin", type=float, default=.045, help="Fraction of the image reserved on every side")
    p.add_argument("--lighting", choices=["studio", "source"], default="studio", help="PBR illumination")
    p.add_argument("--samples", type=int, default=24, help="Cycles samples for PBR (inspection passes use up to eight)")
    p.add_argument("--device", choices=["auto", "cpu"], default="auto")
    p.add_argument("--no-wipe", action="store_true", help="Skip the two-turn comparison")
    p.add_argument("--no-reel", action="store_true", help="Skip the 59.5-second showcase")
    p.add_argument("--reel-preview", action="store_true", help="Only render small framing checks for the showcase")
    p.add_argument("--reel-size", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"),
                   help="Override the showcase dimensions. Defaults to a model-dependent 4:3, square or 4:5 frame")
    p.add_argument("--reel-title", help="Closing title (defaults to the project stem)")
    p.add_argument("--reel-reference", action="append", type=Path, default=[], metavar="IMAGE",
                   help="Include a supplied artwork or reference view in order (repeat up to four times)")
    p.add_argument("--reel-focus", action="append", default=[], metavar="OBJECT",
                   help="Aim successive detail shots at named subject objects, in order (up to six)")
    p.add_argument("--reel-angle", type=float, default=40, help="Hero yaw in degrees relative to --front")
    p.add_argument("--silent-reel", action="store_true", help="Omit the synthesized score")
    p.add_argument("--keep-frames", action="store_true", help="Keep the numbered RGBA PNGs, including raw 16-bit normal frames")
    args = p.parse_args(argv)
    if min(args.width, args.height) < 16 or args.width % 2 or args.height % 2:
        p.error("H.264 requires even width and height of at least 16 pixels")
    if args.frames < 4 or args.fps < 1 or args.samples < 1:
        p.error("Use at least four angles, positive fps and positive samples")
    if not 0 <= args.margin < .45 or not -89 < args.elevation < 89:
        p.error("Use a margin in [0, .45) and an elevation between -89 and +89 degrees")
    args.passes = list(dict.fromkeys(args.passes))
    if args.reel_preview and (args.no_reel or "pbr" not in args.passes):
        p.error("--reel-preview requires PBR and an enabled reel")
    if args.reel_size and any(n < 16 or n % 2 for n in args.reel_size):
        p.error("Use two even --reel-size dimensions of at least 16")
    if len(args.reel_reference) > 4 or len(args.reel_focus) > 6:
        p.error("Use up to four reference images and six focus objects")
    if not args.no_reel and "pbr" in args.passes:
        args.reel_reference = [f.resolve() for f in args.reel_reference]
        for path in args.reel_reference:
            if not path.is_file() or path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                p.error(f"Expected an existing PNG or JPEG for --reel-reference, got {path}")
    return args


def choose_output(base):
    # An exclusive reservation also prevents two concurrent runs mixing their movies.
    base = base.resolve()
    for version in range(1, 10000):
        directory = base if version == 1 else base.with_name(f"{base.name} {version}")
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            continue
        lock = directory / ".rendering"
        try:
            with lock.open("x", encoding="utf8") as handle:
                handle.write(str(os.getpid()))
        except FileExistsError:
            continue
        return directory, lock
    raise RuntimeError(f"Could not reserve an output directory at {base}")


def configure_cycles(scene, args, kind):
    scene.render.engine = "CYCLES"
    cycles = scene.cycles
    cycles.device = "CPU"
    if args.device == "auto":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        available = {entry[0] for entry in prefs.get_device_types(bpy.context)}
        for backend in ("OPTIX", "METAL", "HIP", "ONEAPI", "CUDA"):
            if backend not in available:
                continue
            try:
                prefs.compute_device_type = backend
                prefs.refresh_devices()
                devices = [dev for dev in prefs.devices if dev.type == backend]
                if devices:
                    for dev in prefs.devices:
                        dev.use = dev.type == backend
                    cycles.device = "GPU"
                    break
            except (RuntimeError, TypeError):
                continue
    cycles.samples = args.samples if kind == "pbr" else min(8, args.samples)
    cycles.use_denoising = kind == "pbr"
    if hasattr(cycles, "denoising_use_gpu"):
        cycles.denoising_use_gpu = cycles.device == "GPU"
    cycles.use_animated_seed = False
    cycles.use_adaptive_sampling = False
    scene.render.use_persistent_data = True
    render = scene.render
    render.use_border = render.use_crop_to_border = False
    render.use_multiview = render.use_sequencer = render.use_compositing = False
    render.use_motion_blur = False
    render.use_stamp = False
    render.film_transparent = True
    render.resolution_x, render.resolution_y = args.width, args.height
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.use_file_extension = True
    fmt = render.image_settings
    if hasattr(fmt, "media_type"):
        fmt.media_type = "IMAGE"
    fmt.file_format, fmt.color_mode = "PNG", "RGBA"
    data_pass = kind in {"geometric", "normalmap"}
    fmt.color_depth = "16" if data_pass else "8"
    fmt.color_management = "FOLLOW_SCENE"
    fmt.compression = 15
    if data_pass or kind == "wireframe":
        scene.view_settings.view_transform = "Raw" if data_pass else "Standard"
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0
        scene.view_settings.gamma = 1
        scene.view_settings.use_curve_mapping = False
        render.dither_intensity = 0
    return cycles.device


def open_subject(source, kind, args):
    # Reopen even for the first pass. PBR sees the original materials and graph.
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    scene = bpy.data.scenes[args.scene] if args.scene else bpy.context.scene
    bpy.context.window.scene = scene
    if args.frame is not None:
        scene.frame_set(args.frame)
    device = configure_cycles(scene, args, kind)
    orbit = prepare_scene(scene, args.collection, args.width, args.height, args.frames,
                          args.elevation, args.front, args.margin, include_cage="wireframe" in args.passes)
    camera, objects = orbit["camera"], orbit["objects"]
    scene.camera = camera
    return scene, orbit, device


def render_pass(source, kind, args, directory, scratch):
    scene, orbit, device = open_subject(source, kind, args)
    camera, objects = orbit["camera"], orbit["objects"]
    result = {"frame": scene.frame_current, "orbit": orbit["metadata"]}
    if kind == "normalmap":
        detection = normal_map_usage(objects, verified_custom_materials=args.custom_map_material)
        result["detection"] = detection
        if not detection["present"]:
            reason = "No active texture-backed normal map was detected on the subject."
            if detection.get("missing_images"):
                reason = "An active normal-map input has missing image data. See detection.missing_images."
            elif any(mat.get("custom_image_routes") for mat in detection.get("materials", [])):
                reason = "An image feeds a custom Normal input. Inspect the detected route and confirm its material with --custom-map-material if it decodes normals."
            return dict(result, status="skipped", reason=reason)
    if kind in {"normalmap", "geometric"}:
        result["shading"] = prepare_normals(scene, objects, kind)
    elif kind == "wireframe":
        result["topology"] = prepare_wire(scene, objects)
    else:
        result["lighting"] = setup_studio(scene, camera, mode=args.lighting)
    frames_dir = scratch / kind
    frames_dir.mkdir()
    for i in range(1, args.frames + 1):
        set_angle(camera, i, args.frames)
        scene.render.filepath = str(frames_dir / f"{i:06d}.png")
        bpy.ops.render.render(write_still=True, scene=scene.name)
    movie_name = f"{source.stem} - {LABEL[kind]}.mp4"
    result.update(encode_movie(frames_dir, directory / movie_name, args.width, args.height, args.fps, args.frames))
    result.update(status="rendered", device=device)
    return result


def discard_frames(folder, count):
    # Only remove numbered frames created by this run in its own directory.
    for i in range(1, count + 1):
        (folder / f"{i:06d}.png").unlink()
    folder.rmdir()


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = options(argv)
    if not bpy.data.filepath:
        raise ValueError("Pass the source .blend to Blender before --python")
    if not args.reel_preview and not bpy.app.build_options.codec_ffmpeg:
        raise RuntimeError("This Blender build needs FFmpeg video support to write H.264 MP4s")
    source = Path(bpy.data.filepath).resolve()
    directory, lock = choose_output(args.output or source.with_name(source.stem + " - turntables"))
    scratch = directory / "frames"
    report = {"source": str(source), "blender": bpy.app.version_string, "collection": args.collection,
              "front": args.front, "elevation_degrees": args.elevation, "angle_step_degrees": 360 / args.frames,
              "frames": args.frames, "fps": args.fps, "width": args.width, "height": args.height, "passes": {}}
    manifest = directory / "turntable.json"
    make_reel = not args.no_reel and "pbr" in args.passes
    report["reel"] = ({"status": "pending"} if make_reel else
                      {"status": "skipped", "reason": "Disabled by --no-reel." if args.no_reel
                       else "The requested inspection subset excludes PBR."})
    try:
        if args.reel_preview:
            from reel import make_showcase
            report["comparison"] = {"status": "skipped", "reason": "Framing preview only."}
            report["reel"] = make_showcase(source, args, directory, {}, *open_subject(source, "pbr", args))
            manifest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
            print("Reel framing preview", directory, flush=True)
            return
        scratch.mkdir()
        for kind in args.passes:
            print(f"Turntable pass {kind}", flush=True)
            report["passes"][kind] = render_pass(source, kind, args, directory, scratch)
            if not (args.keep_frames or make_reel) and report["passes"][kind]["status"] == "rendered":
                discard_frames(scratch / kind, args.frames)
            manifest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
        report["comparison"] = ({"status": "skipped", "reason": "Disabled by --no-wipe."}
                                if args.no_wipe else compare_movies(directory, source, report["passes"], LABEL,
                                                                    args.width, args.height, args.fps, args.frames))
        manifest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
        if make_reel:
            from reel import make_showcase
            print("Cinematic reel", flush=True)
            report["reel"] = {"status": "rendering"}
            manifest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
            report["reel"] = make_showcase(source, args, directory, report["passes"],
                                             *open_subject(source, "pbr", args))
        if make_reel and not args.keep_frames:
            # The reel uses the same lossless registered angles for its material reveal.
            for kind, result in report["passes"].items():
                if result["status"] == "rendered":
                    discard_frames(scratch / kind, args.frames)
        if not any(scratch.iterdir()):
            scratch.rmdir()
        manifest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    except Exception as exc:
        if report["reel"]["status"] == "rendering" or args.reel_preview:
            report["reel"] = {"status": "failed", "reason": str(exc)}
        report["error"] = str(exc)
        manifest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
        raise
    finally:
        lock.unlink(missing_ok=True)
    print("Turntable delivery", directory, flush=True)


if __name__ == "__main__":
    main()
