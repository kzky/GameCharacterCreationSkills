"""Encode numbered RGBA renders and reopen the resulting H.264 stream in Blender."""
from pathlib import Path

import bpy


def encode_movie(frames_dir, destination, width, height, fps, count):
    first = frames_dir / "000001.png"
    filenames = [f"{i:06d}.png" for i in range(1, count + 1)]
    for name in filenames:
        path = frames_dir / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing render {path}")

    scene = bpy.data.scenes.new("Turntable movie")
    try:
        render = scene.render
        render.resolution_x, render.resolution_y = width, height
        render.resolution_percentage = 100
        render.pixel_aspect_x = render.pixel_aspect_y = 1
        scene.frame_start, scene.frame_end = 1, count
        render.fps, render.fps_base = fps, 1
        render.use_sequencer = True
        render.use_compositing = False
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.sequencer_colorspace_settings.name = "sRGB"
        editor = scene.sequence_editor_create()
        strips = editor.strips if hasattr(editor, "strips") else editor.sequences
        effect_args = dict(name="Studio background", type="COLOR", channel=1, frame_start=1)
        parameters = strips.bl_rna.functions["new_effect"].parameters
        if "length" in parameters:
            effect_args["length"] = count
        else:
            effect_args["frame_end"] = count + 1
        bg = strips.new_effect(**effect_args)
        bg.color = (.08, .11, .14)
        image = strips.new_image(name="Rendered turntable", filepath=str(first), channel=2, frame_start=1)
        for name in filenames[1:]:
            image.elements.append(name)
        image.frame_final_duration = count
        image.alpha_mode = "STRAIGHT"
        image.blend_type = "ALPHA_OVER"
        image.colorspace_settings.name = "sRGB"
        if hasattr(render.image_settings, "media_type"):
            render.image_settings.media_type = "VIDEO"
        render.image_settings.file_format = "FFMPEG"
        render.ffmpeg.format = "MPEG4"
        render.ffmpeg.codec = "H264"
        render.ffmpeg.audio_codec = "NONE"
        render.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"
        render.ffmpeg.ffmpeg_preset = "GOOD"
        render.use_file_extension = False
        # Blender versions differ in how they append the animation frame range.
        # Use a pass-private directory and publish the one stream it creates.
        render.filepath = str(frames_dir / "orbit.mp4")
        bpy.ops.render.render(animation=True, scene=scene.name)
    finally:
        bpy.data.scenes.remove(scene)
    movies = list(frames_dir.glob("*.mp4"))
    if len(movies) != 1:
        raise RuntimeError(f"Expected a single H.264 stream, found {movies} in {frames_dir}")
    clip = bpy.data.movieclips.load(str(movies[0]), check_existing=False)
    try:
        actual = (tuple(clip.size), clip.frame_duration, round(clip.fps, 5))
        expected = ((width, height), count, fps)
        if actual != expected:
            raise RuntimeError(f"Encoded video {actual} differs from requested {expected}")
    finally:
        bpy.data.movieclips.remove(clip)
    movies[0].replace(destination)
    return {"file": Path(destination).name, "decoded_size": [width, height],
            "frames": count, "fps": fps, "seconds": count / fps}
