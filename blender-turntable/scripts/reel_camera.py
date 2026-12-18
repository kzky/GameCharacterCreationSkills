"""Camera blocking, surface targets and scale-independent studio for the showcase."""
from math import atan2, cos, degrees, radians, sin, tau
import bpy
import numpy as np
from mathutils import Vector, Quaternion
from orbit_scene import _points


def ray(yaw, pitch):
    a, e = radians(yaw), radians(pitch)
    return Vector((sin(a) * cos(e), -cos(a) * cos(e), sin(e)))


def basis(yaw, pitch, roll=0):
    quat = (-ray(yaw, pitch)).to_track_quat("-Z", "Y")
    return quat @ Quaternion((0, 0, 1), radians(roll))


def studio(scene, scale, origin):
    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    scene.world = bpy.data.worlds.new("Showcase sky")
    scene.world.color = (.058, .076, .106)
    scene.view_settings.use_curve_mapping = False
    if hasattr(scene.view_settings, "use_white_balance"):
        scene.view_settings.use_white_balance = False
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
    scene.view_settings.gamma = 1
    scene.view_settings.exposure = -.22

    # A curved, rotationally symmetric stage. Use local coordinates so relocating
    # or resizing the model does not change the backdrop gradient.
    count = 128
    profile = [(0., 0.), (.82, 0.)]
    profile += [(.82 + .86*sin(t*tau/96), .86*(1-cos(t*tau/96))) for t in range(1, 25)]
    profile += [(1.68, 1.8), (1.68, 6.)]
    vertices = [(r*sin(i*tau/count), r*cos(i*tau/count), z) for r,z in profile for i in range(count)]
    faces = [(k*count+i, k*count+(i+1)%count, (k+1)*count+(i+1)%count, (k+1)*count+i)
             for k in range(len(profile)-1) for i in range(count)]
    mesh = bpy.data.meshes.new("Showcase stage")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    stage = bpy.data.objects.new(mesh.name, mesh)
    stage.location = origin
    stage.scale = (scale,) * 3
    scene.collection.objects.link(stage)
    stage.visible_camera = True
    mat = bpy.data.materials.new("Midnight slate")
    mat.use_nodes = True
    mesh.materials.append(mat)
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    coordinates = nodes.new("ShaderNodeTexCoord")
    length = nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    link(coordinates.outputs["Object"], length.inputs[0])
    remap = nodes.new("ShaderNodeMapRange")
    link(length.outputs["Value"], remap.inputs[0])
    remap.inputs[2].default_value = 2.56
    gradient = nodes.new("ShaderNodeValToRGB")
    link(remap.outputs[0], gradient.inputs[0])
    ramp = gradient.color_ramp
    ramp.elements[0].color = (.021,.018,.019,1)
    ramp.elements[1].color = (.0022,.004,.010,1)
    ramp.elements.new(.33).color = (.008,.011,.018,1)
    ramp.elements.new(.657).color = (.075,.122,.195,1)
    ramp.elements.new(.76).color = (.021,.043,.078,1)
    ramp.interpolation = "EASE"
    link(gradient.outputs[0], shader.inputs["Base Color"])
    emission = "Emission Color" if "Emission Color" in shader.inputs else "Emission"
    link(gradient.outputs[0], shader.inputs[emission])
    shader.inputs["Emission Strength"].default_value = .3
    shader.inputs["Roughness"].default_value = .6
    spec = "Specular IOR Level" if "Specular IOR Level" in shader.inputs else "Specular"
    shader.inputs[spec].default_value = .12

    rig = []
    for name, width, height, color in [
        ("Softbox", .64, .52, (1.,.846,.73)), ("Amber rim", .72,.20,(1.,.49,.22)),
        ("Silver rim", .57,.18,(.47,.73,1.)), ("Fill", .63,.52,(.64,.76,1.))]:
        data = bpy.data.lights.new(name, "AREA")
        data.shape, data.size, data.size_y = "RECTANGLE", width*scale, height*scale
        data.color = color
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        rig.append(obj)
    return rig


def illuminate(rig, center, size, yaw, u, start):
    direction = -1 if start in (780, 1140) else 1
    gain = (.68+.40*u) if start == 120 else (1-.39*u if start == 1320 else 1.)
    for ob, (angle, phi, distance, power) in zip(rig, [
            (-direction*(57-23*u), 35+8*u, 1.20, 16*gain),
            (direction*(142+13*u), 30, 1.12, 31),
            (-direction*(137-23*u), 22, 1.11, 22),
            (17, 14, 1.21, 6.1*gain)]):
        delta = ray(yaw+angle, phi) * (distance*size)
        ob.location = center + delta
        ob.rotation_euler = (-delta).to_track_quat("-Z", "Y").to_euler()
        ob.data.energy = power * size**2


def visible_target(scene, subject, points, center, size, yaw, pitch, x, y):
    """Aim at a visible surface near the requested screen position, even on a sparse mesh."""
    q = basis(yaw, pitch)
    right, up, toward = (q @ Vector(v) for v in ((1,0,0), (0,1,0), (0,0,1)))
    xy = np.einsum("ij,jk->ik", points, np.array([right,up]).T)
    lo, hi = xy.min(0), xy.max(0)
    goal = lo + (hi-lo) * (x,y)
    deps = bpy.context.evaluated_depsgraph_get()
    # Try the selected region first, then sample a spiral around gaps.
    for i in range(85):
        r = .05 * i**.5
        px, py = goal + (hi-lo)*r*(np.array((cos(2.4*i),sin(2.4*i))))
        origin = center + right*px + up*py + toward*(2*size)
        hit, loc, _, _, obj, _ = scene.ray_cast(deps, origin, -toward, distance=4*size)
        if hit and obj in subject:
            return loc
    offset = np.sum((xy-goal)**2, axis=1)
    depth = np.einsum("ij,j->i", points, np.asarray(toward))
    return center + Vector(points[np.argmin(offset-depth*size*.005)])


def fit(points, lens, aspect, start, end, margin, follow=False):
    """Fit the perspective frustum to projected vertices at knots along each move."""
    gate = (1-2*margin)*18/lens
    centers, distances = [], []
    for u in np.linspace(0, 1, 13):
        distance = 0.
        yaw, pitch = np.array(start)*(1-u)+np.array(end)*u
        matrix = np.asarray(basis(yaw, pitch).to_matrix())
        x,y,z = np.einsum("ij,jk->ki", points, matrix)
        offsets = []
        for axis,k in ((x,gate), (y,gate/aspect)):
            lo, hi = (axis-k*z).min(), (axis+k*z).max()
            offsets.append((lo+hi)*.5)
            distance = max(distance, (hi-lo)/2/k)
        centers.append(matrix @ np.array([*offsets, 0.]))
        distances.append(float(distance))
    # Smooth the tracking path at silhouette changes.
    smooth = np.array(centers)
    smooth[1:-1] = (smooth[:-2]+2*smooth[1:-1]+smooth[2:])*.25
    if follow:
        # Keep the silhouette large even when its projected width changes.
        return smooth, [d*1.012 for d in distances]
    return smooth, max(distances)*1.025


class Blocking:
    def __init__(self, scene, orbit, args):
        self.scene, self.camera = scene, orbit["camera"]
        self.subject = set(orbit["objects"])
        cloud = _points(orbit["objects"])
        lo, hi = cloud.min(0), cloud.max(0)
        self.center = Vector(.5*(lo+hi))
        self.points = cloud - np.array(self.center)
        self.size = max(float(np.linalg.norm(hi-lo))*.69, 1e-5)
        x, y = self.camera["turntable_front_xy"]
        self.front = degrees(atan2(x, -y))
        ratio = float(np.linalg.norm((hi-lo)[:2])) / max(hi[2]-lo[2], 1e-8)
        auto = (1440,1080) if ratio > 1.22 else (960,1200) if ratio < .89 else (1080,1080)
        self.width,self.height = args.reel_size or auto
        self.aspect = self.width/self.height
        self.margin = max(.065, min(.2, args.margin))
        self.floor = Vector((self.center.x,self.center.y,lo[2]-.00055*self.size))
        self.rig = []
        data = self.camera.data
        data.type, data.sensor_fit, data.sensor_width = "PERSP", "HORIZONTAL", 36
        data.clip_start = max(.000001, .00025*self.size)
        data.clip_end = 30*self.size
        data.dof.aperture_blades = 8
        self.camera.rotation_mode = "QUATERNION"

    def plan(self, args, inspection):
        # Starts are zero-based, cuts follow the 96 BPM score. The interludes
        # become fresh camera moves when art or alternate passes are unavailable.
        h = args.reel_angle
        wide = [(0,120,(h,8),(h+16,14),58,1.0,1.018),
                (900,120,(h+17,68),(h-43,37),55,1.05,1.0),
                (1200,120,(-42,17),(19,5),58,1.08,1.0),
                (1320,108,(h+12,14),(h-5,6),62,1.04,1.0)]
        if not args.reel_reference:
            wide.append((180,168,(118,12),(200,27),56,1.0,1.09))
        if not inspection:
            wide.append((348,192,(-126,28),(-28,7),51,1.11,1.0))
        shots = []
        for k,n,a,b,lens,push,pull in wide:
            a,b = (self.front+a[0],a[1]), (self.front+b[0],b[1])
            margin = max(.04, args.margin) if k == 0 else self.margin
            path,dist = fit(self.points, lens, self.aspect, a, b, margin, follow=k == 0)
            shots.append(dict(start=k, count=n, kind="wide", angles=(a,b), lens=lens,
                              path=path, distance=dist, zoom=(push,pull)))
        for i,(k,n,a,b,x,y,w0,w1,roll) in enumerate([
            (120,60,(h-8,5),(h+6,10),.48,.75,.158,.355,-5),
            (540,120,(22,7),(58,17),.62,.18,.391,.49,3),
            (660,120,(154,14),(109,8),.75,.54,.495,.355,-4),
            (780,120,(-207,24),(-162,38),.47,.66,.49,.63,4),
            (1020,120,(-30,11),(9,5),.47,.77,.66,.429,-2),
            (1140,60,(-58,9),(-78,12),.29,.74,.426,.30,4)]):
            a,b = (a[0]+self.front,a[1]),(b[0]+self.front,b[1])
            name = args.reel_focus[i] if i < len(args.reel_focus) else None
            if name:
                parts = [ob for ob in self.subject if name in (ob.name,ob.get("turntable_source"))]
                if not parts:
                    raise ValueError(f"Reel focus object {name!r} is outside the selected surfaces")
                vertices = _points(parts)
                target = Vector((vertices.min(0)+vertices.max(0))*.5)
            else:
                if k == 120:
                    # A surface sample has no semantic size. Leave context around it.
                    w0, w1 = .266, .477
                target = visible_target(self.scene, self.subject, self.points, self.center, self.size,
                                        (a[0]+b[0])/2, (a[1]+b[1])/2, x, y)
            shots.append(dict(start=k, count=n, kind="detail", angles=(a,b), lens=78,
                              target=list(target), focus=name, zoom=(w0,w1), roll=roll))
        return sorted(shots, key=lambda shot:shot["start"])

    def place(self, shot, index):
        v = index/(shot["count"]-1)
        u = .44*v+.56*v*v*(3-2*v)
        az,el = (1-u)*np.array(shot["angles"][0])+u*np.array(shot["angles"][1])
        zoom = (1-u)*shot["zoom"][0]+u*shot["zoom"][1]
        lens = shot["lens"]
        wide = shot["kind"] == "wide"
        if wide:
            p = u*12
            idx = min(11,int(p))
            path = shot["path"]
            target = self.center + Vector(path[idx]*(1-(p-idx))+path[idx+1]*(p-idx))
            distance = shot["distance"]
            if isinstance(distance, list):
                distance = distance[idx]*(1-(p-idx))+distance[idx+1]*(p-idx)
            dist = distance*zoom
        else:
            target = Vector(shot["target"])
            target.z = max(target.z, self.floor.z + .21*zoom*self.size/self.aspect)
            dist = self.size*zoom*lens/36 * min(1.,self.aspect**.6)
        camera = self.camera
        camera.location = target + ray(az,el)*dist
        # Long lenses can place the camera behind the near wall of the cove.
        camera.data.clip_start = max(self.size*.00025, dist-self.size*(1.02 if wide else .88))
        camera.rotation_quaternion = basis(az, el, shot.get("roll",0)*(1-1.45*u))
        camera.data.lens = lens
        camera.data.dof.use_dof = not wide
        camera.data.dof.focus_distance = dist
        # The same blur circle in projected pixels across different scene units.
        camera.data.dof.aperture_fstop = max(.1, (16 if not shot.get("focus") else 11)/self.size)
        illuminate(self.rig, self.center if wide else target, self.size, az, u, shot["start"])
