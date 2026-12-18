"""Compose two registered orbits from the individual pass movies in Blender's VSE."""
import math
from tempfile import TemporaryDirectory
from pathlib import Path

import bpy


def compare_movies(directory, source, passes, labels, width, height, fps, frames):
    order = [k for k in ("pbr", "wireframe", "geometric", "normalmap")
             if passes.get(k, {}).get("status") == "rendered"]
    if len(order) < 2:
        return {"status": "skipped", "reason": "At least two rendered passes are needed."}
    total = 2 * frames
    footer = max(12, 2 * round(height / 30))
    scene = bpy.data.scenes.new("Turntable comparison")
    try:
        render = scene.render
        render.resolution_x, render.resolution_y = width, height + footer
        render.resolution_percentage = 100
        render.fps = fps
        scene.frame_start, scene.frame_end = 1, total
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.sequencer_colorspace_settings.name = "sRGB"
        editor = scene.sequence_editor_create()
        strips = editor.strips if hasattr(editor, "strips") else editor.sequences
        params = strips.bl_rna.functions["new_effect"].parameters
        input_names = ("input1", "input2") if "input1" in params else ("seq1", "seq2")
        for start in (1, frames + 1):
            movies = {}
            for channel, key in enumerate(order, 1):
                strip = strips.new_movie(name=labels[key], filepath=str(directory / passes[key]["file"]),
                                         channel=channel, frame_start=start, fit_method="ORIGINAL")
                strip.transform.offset_y = footer / 2
                movies[key] = strip
            current = movies[order[0]]
            for j in range(len(order)):
                incoming = movies[order[(j + 1) % len(order)]]
                wipe = strips.new_effect(name="Reveal " + incoming.name, type="WIPE",
                                         channel=len(order)+j+1, frame_start=start,
                                         **dict(zip(input_names, (current, incoming))))
                wipe.angle = math.radians(82)
                wipe.blur_width = .003
                wipe.use_default_fade = False
                for t in range(start, start + frames):
                    phase = (t-1) * len(order) / total - j
                    u = max(0., min(1., (phase-.17)/.69))
                    if u <= .43:
                        factor = .25 * (1-math.cos(math.pi*u/.43))
                    elif u < .57:
                        factor = .5
                    else:
                        factor = .75-.25*math.cos(math.pi*(u-.57)/.43)
                    wipe.effect_fader = factor
                    wipe.keyframe_insert(data_path="effect_fader", frame=t)
                current = wipe
        for j, key in enumerate(order):
            first = 1 + math.ceil(j*total/len(order))
            end = 1 + math.ceil((j+1)*total/len(order))
            span = {"length": end-first} if "length" in params else {"frame_end": end}
            caption = strips.new_effect(name="Pass legend", type="TEXT", channel=2*len(order)+1,
                                        frame_start=first, **span)
            caption.text = labels[key] + "   →   " + labels[order[(j+1)%len(order)]]
            caption.font_size = max(5, min(footer*.48, width/23))
            caption.location = (.5, footer / (2*(height+footer)))
            caption.color = (.94,.91,.82,1)
            caption.blend_type = "ALPHA_OVER"
        name = source.stem + " - Wipe comparison.mp4"
        with TemporaryDirectory(dir=directory) as tmp:
            render.filepath = str(Path(tmp) / "comparison.mp4")
            render.use_file_extension = False
            if hasattr(render.image_settings, "media_type"):
                render.image_settings.media_type = "VIDEO"
            render.image_settings.file_format = "FFMPEG"
            render.ffmpeg.format, render.ffmpeg.codec = "MPEG4", "H264"
            render.ffmpeg.audio_codec = "NONE"
            render.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"
            bpy.ops.render.render(animation=True, scene=scene.name)
            movie, = Path(tmp).glob("*.mp4")
            clip = bpy.data.movieclips.load(str(movie))
            try:
                if (tuple(clip.size), clip.frame_duration, round(clip.fps, 5)) != ((width,height+footer),total,fps):
                    raise RuntimeError("Wipe comparison stream failed its dimensions, duration or frame-rate check.")
            finally:
                bpy.data.movieclips.remove(clip)
            movie.replace(directory / name)
        return dict(status="rendered", file=name, order=order, frames=total, fps=fps, seconds=total/fps)
    finally:
        bpy.data.scenes.remove(scene)
