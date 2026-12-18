"""Beat-synced Blender sequencer assembly using only the bundled Python runtime."""
import math
import struct
import textwrap
import zlib

import bpy
import numpy as np

FPS = 24
END = 1428   # zero-based, exclusive


def png(path, pixels):
    """Write transparent overlays as display-referred, straight-alpha PNGs."""
    h,w,_ = pixels.shape
    def chunk(tag, payload):
        return struct.pack(">I",len(payload))+tag+payload+struct.pack(">I",zlib.crc32(tag+payload))
    header = struct.pack(">2I5B",w,h,8,6,0,0,0)
    rows = b"".join(b"\0"+row.tobytes() for row in pixels)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+
                     chunk(b"IDAT",zlib.compress(rows,2))+chunk(b"IEND",b""))


def graphics(work, w, h):
    # Soft, cool vignette, a separate moving layer of brass glints, and a
    # geometric closing ornament that can accompany any model.
    y,x = np.ogrid[-1:1:complex(h),-1:1:complex(w)]
    a = np.zeros((h,w,4),dtype=np.uint8)
    a[:,:,:3] = (4,9,18)
    a[:,:,3] = np.clip(46*(x*x+y*y-.34),0,100)
    png(work/"falloff.png",a)
    a.fill(0)
    rng = np.random.default_rng(260)
    unit = min(w,h)/1080
    for _ in range(76):
        cx,cy = rng.integers([0,0],[w,h])
        radius = max(.5,unit*rng.uniform(.55,1.75))
        spread = int(8*radius)
        x0,y0 = max(0,cx-spread), max(0,cy-spread)
        patch = a[y0:cy+spread,x0:cx+spread]
        yy,xx = np.ogrid[:patch.shape[0],:patch.shape[1]]
        r = ((xx+x0-cx)**2+(.74*(yy+y0-cy))**2)/radius**2
        patch[:,:,:3] = (255,182,103)
        patch[:,:,3] = rng.uniform(.25,.81)*(172*np.exp(-r)+53*np.exp(-r/13))
    png(work/"dust.png",a)
    a.fill(0)
    a[:,:,:3] = (255,212,144)
    x,y = x*w*.5, y*h*.5
    u = max(.15,unit)
    # Diamond inlay and fine tapered rules above and below the title.
    for offset in (-.139*h,.139*h):
        dx,dy = abs(x),abs(y-offset)
        r = dx+dy
        lines = np.minimum(abs(r-11*u)*.7,np.where((dx>23*u)&(dx<.248*w),dy,1e5))
        alpha = np.clip(1.05*u+.56-lines,0,1)*np.clip(1-dx/(.25*w),0,1)
        alpha = np.maximum(alpha, np.clip(4*u-r,0,1))
        a[:,:,3] = np.maximum(a[:,:,3],alpha*233)
    png(work/"inlay.png",a)
    # Match the sequencer's 77 degree wipe. Use the same easing at both ends.
    delta = abs(x-y*math.tan(math.radians(13)))
    a[:,:,:3] = (255,202,133)
    a[:,:,3] = np.minimum(255,217*np.clip(1.+u-delta,0,1)+65*np.exp(-delta/(9*u)))
    png(work/"glint.png",a)
    # Subtle plate border around the drawings, with a warm wash over white paper.
    inset = min(w,h)*.048
    dx,dy = abs(x)-w/2+inset,abs(y)-h/2+inset
    rule = np.minimum(abs(dx),abs(dy))
    corners = abs(dx)+abs(dy)
    frame = np.where(np.maximum(dx,dy)<.28*inset,np.maximum(
        np.clip(.45*u+.5-rule,0,1),np.clip(.105*inset-corners+.5,0,1)),0.)
    a[:,:,:3] = (118,74,37)
    a[:,:,3] = frame*153
    png(work/"frame.png",a)


def key(item, prop, pairs):
    for frame, value in pairs:
        setattr(item, prop, value)
        item.keyframe_insert(data_path=prop, frame=frame+1)


def zoom(strip, pairs):
    for axis in ("scale_x","scale_y"):
        key(strip.transform,axis,pairs)


class Edit:
    def __init__(self, scene, work, w, h):
        self.scene, self.work, self.w, self.h = scene, work, w, h
        render = scene.render
        render.resolution_x,render.resolution_y = w,h
        render.resolution_percentage = 100
        render.pixel_aspect_x = render.pixel_aspect_y = 1
        scene.frame_start,scene.frame_end = 1,END
        render.fps,render.fps_base = FPS,1
        render.use_sequencer = True
        render.use_compositing = False
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.sequencer_colorspace_settings.name = "sRGB"
        editor = scene.sequence_editor_create()
        self.strips = editor.strips if hasattr(editor,"strips") else editor.sequences
        self.params = self.strips.bl_rna.functions["new_effect"].parameters

    def effect(self, kind, name, channel, start, end):
        span = {"length":end-start} if "length" in self.params else {"frame_end":end+1}
        s = self.strips.new_effect(name=name,type=kind,channel=channel,frame_start=start+1,**span)
        s.blend_type = "ALPHA_OVER"
        return s

    def colour(self, channel, start, end, rgb):
        s = self.effect("COLOR","Wash",channel,start,end)
        s.color = rgb
        return s

    def still(self, path, channel, start, end, sequence=None):
        strip = self.strips.new_image(name=path.stem,filepath=str(path),channel=channel,
                                      frame_start=start+1,fit_method="ORIGINAL")
        if sequence:
            for name in sequence[1:]:
                strip.elements.append(name)
        strip.frame_final_duration = end-start
        strip.alpha_mode = "STRAIGHT"
        strip.blend_type = "ALPHA_OVER"
        strip.colorspace_settings.name = "sRGB"
        return strip

    def artwork(self, references):
        n = len(references)
        bounds = {1:[180,348],2:[180,255,348],3:[180,240,285,348],4:[180,240,270,300,348]}
        for path,start,end in zip(references,bounds[n],bounds[n][1:]):
            image = bpy.data.images.load(str(path), check_existing=False)
            try:
                iw,ih = image.size
                if not iw or not ih:
                    raise ValueError(f"Cannot read reference image {path}")
            finally:
                bpy.data.images.remove(image)
            self.colour(2,start,end,(1.,1.,1.))
            strip = self.still(path,3,start,end)
            fit = min(self.w/iw,self.h/ih)
            if start == 180 and n>1:
                zoom(strip,[(start,fit*1.15),(end-1,fit*.998)])
            else:
                zoom(strip,[(start,fit*.849),(end-1,fit*.911)])
                self.still(self.work/"frame.png",4,start,end)
                self.colour(5,start,end,(1.,.765,.411)).blend_alpha = .09

    def reveal(self, directory, order, args):
        # Resample every pass with the identical angle list. Very short tests
        # use a continuous push on a registered oblique rather than stuttering.
        start, end = 348,540
        count = end-start
        hold = args.frames < count//2
        indices = [args.frames//8 if hold else round(i*args.frames/count)%args.frames for i in range(count)]
        names = [f"{i+1:06d}.png" for i in indices]
        scale = min(self.w/args.width,self.h/args.height)
        strips = []
        for ch,model_pass in enumerate(order,2):
            path = directory/"frames"/model_pass/names[0]
            s = self.still(path,ch,start,end,names)
            scales = [(start,scale*(.86 if hold else .985)),(end-1,scale)]
            zoom(s,scales)
            strips.append(s)
        current = strips[0]
        inputs = ("input1","input2") if "input1" in self.params else ("seq1","seq2")
        for j,incoming in enumerate(strips[1:],1):
            current = self.strips.new_effect(name="Material reveal",type="WIPE",channel=6+j,
                        frame_start=start+1, **dict(zip(inputs,(current,incoming))))
            current.angle = math.radians(77)
            current.blur_width = .01
            current.use_default_fade = False
            middle = start+round(count*j/len(strips))
            keys = [(start,0.),(middle-18,0.),(middle+18,1.),(end-1,1.)]
            key(current,"effect_fader",keys)
            line = self.still(self.work/"glint.png",10,middle-18,middle+18)
            sweep = self.w+self.h*math.tan(math.radians(13))
            key(line.transform,"offset_x",[(t,sweep*(.5-f)) for t,f in keys])
            key(line,"blend_alpha",[(middle-18,0.),(middle-12,1.),(middle+12,1.),(middle+17,0.)])
        # Only the completed composite should appear over the background.
        current.blend_type = "ALPHA_OVER"
        for layer in strips:
            layer.blend_type = "REPLACE"

    def finish(self, title):
        self.still(self.work/"falloff.png",11,0,END)
        for i,(start,end) in enumerate(((0,180),(348,540),(540,780),(780,1020),(1020,1200),(1200,END))):
            dust = self.still(self.work/"dust.png",13,start,end)
            dust.transform.scale_x = dust.transform.scale_y = 1.36
            amplitude = self.w*.12*(-1)**i
            key(dust.transform,"offset_x",[(start,amplitude*.55),(end-1,amplitude)])
            key(dust.transform,"offset_y",[(start,-self.h*.16),(end-1,self.h*.16)])
            key(dust,"blend_alpha",[(start,0.),(start+22,.94),(end-32,.77),(end-1,0.)])
        for cut in (180,348,540,900,1200):
            flash = self.colour(14,cut-5,cut+10,(1.,.815,.635))
            key(flash,"blend_alpha",[(cut-5,0.),(cut,.32 if cut in (180,348) else .15),(cut+9,0.)])
        dark = self.colour(12,1340,END,(.013,.026,.047))
        key(dark,"blend_alpha",[(1340,0.),(1364,.80),(END-1,.9)])
        inlay = self.still(self.work/"inlay.png",15,1348,END)
        key(inlay,"blend_alpha",[(1348,0.),(1367,1.)])
        zoom(inlay,[(1348,.85),(END-1,1.06)])
        caption = self.effect("TEXT","Project name",16,1346,END)
        title = " ".join(title.upper().split())
        # Fit long project names as well as short titles. Compute conservative
        # width for full-width glyphs and generous tracking on short names.
        lines = textwrap.wrap(title,32) or [title]
        if len(title) <= 14:
            lines = [" ".join(title)]
        caption.text = "\n".join(lines)
        extent = max(sum(1.1 if ord(c)>0x2fff or c in "WM" else .32 if c.isspace() else .74
                         for c in line) for line in lines)
        caption.font_size = min(.106*self.h, .84*self.w/max(extent,1), .17*self.h/len(lines))
        caption.color = (1.,.877,.685,1.)
        caption.location = (.5,.5)
        key(caption,"blend_alpha",[(1346,0.),(1365,1.)])
        zoom(caption,[(1346,.91),(END-1,1.04)])
        opener = self.still(self.work/"camera-0000.png",17,1413,END)
        key(opener,"blend_alpha",[(1413,0.),(END-1,1.)])
        # Apply the same edge falloff on both sides of the loop.
        edge = self.still(self.work/"falloff.png",18,1413,END)
        key(edge,"blend_alpha",[(1413,0.),(END-1,1.)])


def compose(work, directory, movie, width, height, shots, title, order, args):
    scene = bpy.data.scenes.new("Showcase reel")
    try:
        edit = Edit(scene, work, width, height)
        graphics(work,width,height)
        edit.colour(1,0,END,(.055,.079,.116))
        for shot in shots:
            start = shot["start"]
            end = start+shot["count"]
            names = [f"camera-{i:04d}.png" for i in range(start,end)]
            edit.still(work/names[0],2,start,end,names)
        if args.reel_reference:
            edit.artwork(args.reel_reference)
        if len(order)>1:
            edit.reveal(directory,order,args)
        edit.finish(title)
        render = scene.render
        render.filepath = str(work/"film.mp4")
        render.use_file_extension = False
        if hasattr(render.image_settings,"media_type"):
            render.image_settings.media_type = "VIDEO"
        render.image_settings.file_format = "FFMPEG"
        ff = render.ffmpeg
        ff.format,ff.codec = "MPEG4","H264"
        ff.constant_rate_factor = "HIGH"
        ff.ffmpeg_preset = "GOOD"
        ff.gopsize = 48
        ff.use_autosplit = False
        ff.audio_codec = "NONE"
        if not args.silent_reel:
            from reel_score import write_score
            score = work/"score.wav"
            write_score(score)
            edit.strips.new_sound(name="Original score",filepath=str(score),channel=20,frame_start=1)
            ff.audio_codec = "AAC"
            ff.audio_mixrate,ff.audio_channels,ff.audio_bitrate = 48000,"STEREO",192
        bpy.ops.render.render(animation=True, scene=scene.name)
    finally:
        bpy.data.scenes.remove(scene)
    film, = work.glob("*.mp4")
    clip = bpy.data.movieclips.load(str(film),check_existing=False)
    try:
        actual = (tuple(clip.size),clip.frame_duration,round(clip.fps,5))
        if actual != ((width,height),END,FPS):
            raise RuntimeError(f"Showcase stream failed its size, length or frame-rate check: {actual}")
    finally:
        bpy.data.movieclips.remove(clip)
    film.replace(directory/movie)
    return dict(decoded_size=[width,height],frames=END,fps=FPS,seconds=END/FPS,
                audio="silent" if args.silent_reel else "Original score, AAC stereo 48 kHz",
                reveal=("registered orbit" if args.frames >= 96 else "registered still")
                       if len(order)>1 else "additional camera move")
