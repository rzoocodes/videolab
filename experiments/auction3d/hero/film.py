"""The auction film, one shot at a time (the look of hero.py, animated).
usage: blender -b --factory-startup --python film.py -- <outdir> <percent> <samples> <shot> [every nth frame | list like 5,30]"""
import json, os
import bpy, bmesh, math, random, sys, time
from mathutils import Vector
out, pct, spp, shot, *only = sys.argv[sys.argv.index("--") + 1:]
SH = {s["k"]: s for s in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots.json")))}
if shot == "LSG": SH["LSG"]["n"] += SH["end"]["n"]      # the last question plays over the same camera move
N = SH[shot]["n"]; F0 = SH[shot]["f0"]
TEAM = {"hook": (0, (.02, .55, .8)), "GT": (8.75, (.05, .22, 1)), "MI": (30.25, (.02, .3, 1)), "KKR": (41.65, (.32, .08, 1)), "LSG": (47.45, (.02, .55, .8))}
V, ACC = TEAM[shot]; io = lambda x: (lambda x: x * x * (3 - 2 * x))(min(1, max(0, x)))
random.seed(4); bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; COL = bpy.context.collection
def mat(name, rgb, metal=0, rough=.4, emit=0, scratch=False):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    if emit: b.inputs["Emission Color"].default_value = (*rgb, 1); b.inputs["Emission Strength"].default_value = emit
    if scratch:  # worn metal: uneven shine and faint dents
        tc = nt.nodes.new("ShaderNodeTexCoord"); n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 5; n.inputs["Detail"].default_value = 8
        r = nt.nodes.new("ShaderNodeMapRange"); r.inputs["To Min"].default_value = rough - .08; r.inputs["To Max"].default_value = rough + .16
        bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .06; bp.inputs["Distance"].default_value = .05
        nt.links.new(tc.outputs["Object"], n.inputs["Vector"]); f = n.outputs[0]
        nt.links.new(f, r.inputs["Value"]); nt.links.new(r.outputs[0], b.inputs["Roughness"]); nt.links.new(f, bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    return m
GOLD = mat("gold", (1, .62, .20), 1, .22, scratch=True); DARK = mat("plinth", (.012, .015, .02), .6, .28); FLOOR = mat("floor", (.008, .011, .016), .0, .13, scratch=True)
WALL = mat("wall", (.012, .018, .026), 0, .6); TEAL = mat("teal", ACC, 0, .5, 4); WARM = mat("warm", (1, .55, .2), 0, .5, 3.5)
def lathe(prof, seg, m, reed=0):
    bm = bmesh.new(); R = []
    for r, z in prof:
        R.append([bm.verts.new(((r - (reed if reed and (i // 2) % 2 and r > 1.485 else 0)) * math.cos(2 * math.pi * i / seg), (r - (reed if reed and (i // 2) % 2 and r > 1.485 else 0)) * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)])
    for a, b in zip(R, R[1:]):
        for i in range(seg): bm.faces.new((a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i]))
    bm.faces.new(list(reversed(R[0]))); bm.faces.new(R[-1]); me = bpy.data.meshes.new("m"); bm.to_mesh(me); bm.free(); me.materials.append(m)
    o = bpy.data.objects.new("o", me); COL.objects.link(o); bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.shade_smooth_by_angle(angle=math.radians(32)); o.select_set(False); return o
def text(body, size, ext, m, font=None):
    c = bpy.data.curves.new("t", "FONT"); c.body = body; c.size = size; c.extrude = ext; c.bevel_depth = ext * .35; c.bevel_resolution = 3; c.align_x = c.align_y = "CENTER"; c.materials.append(m)
    if font: c.font = bpy.data.fonts.load(font)
    o = bpy.data.objects.new("t", c); COL.objects.link(o); return o
# the coin: fine milled edge, raised rim, ring of beads, raised rupee sign
E = [(1.43, 0), (1.47, .008), (1.49, .03), (1.49, .17), (1.47, .192), (1.43, .2), (1.33, .2), (1.30, .172)]
coin = lathe([(1.30, .028), (1.33, 0)] + E, 480, GOLD, .014)
parts = [coin]
for i in range(60):
    a = 2 * math.pi * i / 60; bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=.032, location=(1.21 * math.cos(a), 1.21 * math.sin(a), .175)); s = bpy.context.object; s.data.materials.append(GOLD); parts.append(s)
t = text("₹", 1.9, .03, GOLD); bpy.ops.object.select_all(action="DESELECT"); t.select_set(True); bpy.context.view_layer.objects.active = t; bpy.ops.object.convert(target="MESH"); t = bpy.context.object
bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS"); t.location = (0, 0, .19); parts.append(t)
bpy.ops.object.select_all(action="DESELECT"); [p.select_set(True) for p in parts]; bpy.context.view_layer.objects.active = coin; bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); bpy.ops.object.join()
CM = coin.data; coin.hide_render = True
def put(loc, rot=(0, 0, 0), k=1):
    o = bpy.data.objects.new("c", CM); COL.objects.link(o); o.location = loc; o.rotation_euler = rot; o.scale = (1, 1, k); return o
PL = lathe([(2.08, 0), (2.12, .04), (2.12, .74), (2.08, .8), (1.9, .8)], 200, DARK); PL.hide_render = True
def tower(x, y, v):
    p = bpy.data.objects.new("p", PL.data); COL.objects.link(p); p.location = (x, y, 0); n = int(v)
    for j in range(n): put((x + random.gauss(0, .022), y + random.gauss(0, .022), .8 + j * .2), (0, 0, random.uniform(0, 6.28)))
    put((x, y, .8 + n * .2), (0, 0, .2), v - n)
def lean(ang, deg=76):  # a coin resting against the plinth, face to the camera
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg)); b = 2.12 + .8 * c / s + .02; y = -b + 1.5 * c
    o = put((-y * math.sin(ang), y * math.cos(ang), 1.5 * s), (math.radians(deg), 0, ang))
def key(o, f): o.keyframe_insert("location", frame=f); o.keyframe_insert("rotation_euler", frame=f)
if shot == "hook":      # a coin spinning on its edge, others lying round it
    hero = put((0, 0, 1.5), (math.pi / 2, 0, 0)); bk = put((0, 0, .197), (0, math.pi, 0)); bk.scale = (.998, .998, 1); bk.parent = hero   # a rupee sign on both sides
    for f in range(-1, N + 2):   # starts face on (the cover), then spins; a slight wobble
        t = f / 24; a = -.5 + 2 * math.pi * 1.15 * max(0, t - .12) ** 1.05; hero.rotation_euler = (math.pi / 2 - .05 * math.sin(a * .5), 0, a); hero.location = (0, 0, 1.5); key(hero, f)
    for x, y, v in ((-5.2, 9, 14.15), (5.4, 11, 18.6), (.4, 15, 8.75), (-11, 18, 27.05), (11, 20, 28.05)): tower(x, y, v)
    for x, y in ((-3.4, .8), (3.5, 1.4), (-2.2, 4.2), (2.4, 4.6), (3.0, -3.2), (-3.6, -3.4)): put((x, y, 0), (0, 0, x * 3))
    K = .5
else:
    K = {"GT": .5, "MI": .76, "KKR": .93, "LSG": 1}[shot]
    tower(0, 0, V); tops = sorted([o for o in COL.objects if o.data == CM and o is not coin and abs(o.location.x) < .5 and abs(o.location.y) < .5], key=lambda o: o.location.z)
    nf = {"GT": 6, "MI": 9, "KKR": 10, "LSG": 14}[shot]; span = (.95 if shot == "LSG" else .6)
    for j, o in enumerate(tops[-nf:]):      # the last coins drop onto the tower
        end = o.location.copy(); r = o.rotation_euler.copy(); tl = .28 + span * j / nf; tilt = random.uniform(-.5, .5), random.uniform(-.5, .5)
        for f in range(-1, N + 2):
            g = min(1, max(0, (tl - f / 24) / .42)); o.location = end + Vector((0, 0, 15 * K * g * g)); o.rotation_euler = (tilt[0] * g, tilt[1] * g, r.z + g * 2); key(o, f)
    if shot != "GT": lean(-1.02); lean(1.08)
    others = {"GT": [(-5, 8, 14.15), (5, 9, 18.6)], "MI": [(-4.6, 7, 28.05), (4.8, 9, 27.05)], "KKR": [(-4.6, 7, 40.15), (4.7, 9, 39.5)], "LSG": [(-4.6, 7, 41.65), (4.7, 9, 40.15)]}[shot]
    for x, y, v in others + [(-9.5, 17, 39.5), (9.6, 19, 30.25), (1.6, 22, 28.05)]: tower(x, y, v)
    for x, y, z, r in ((3.5, -4, 0, .4), (-3.3, -4.6, 0, 2), (-3, -4.3, .2, 1), (1, -6.2, 0, -.3), (-6, -2, 0, 0), (5.6, -1, 0, 0)):
        if shot != "GT" or abs(x) > 2.9 and y > -5: put((x, y, z), (0, 0, r))
bpy.ops.mesh.primitive_plane_add(size=300); bpy.context.object.data.materials.append(FLOOR)
bpy.ops.mesh.primitive_torus_add(major_radius=5.2, minor_radius=.05, major_segments=200, location=(0, -.5, .02)); bpy.context.object.data.materials.append(TEAL)
def box(loc, dim, m): bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.scale = dim; o.data.materials.append(m)
box((0, 46, 20), (120, 1, 60), WALL)
for i in range(-9, 10): box((i * 3.4, 44, 4.5), (.12, .2, 12), TEAL if i % 3 else WARM)
if shot != "hook":
  tx = text(shot, .74, .025, GOLD, "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"); tx.location = (0, -2.15, .36); tx.rotation_euler = (math.pi / 2, 0, 0)
def area(loc, to, size, w, rgb, sy=None):
    l = bpy.data.lights.new("a", "AREA"); l.energy = w; l.color = rgb; l.size = size
    if sy: l.shape = "RECTANGLE"; l.size_y = sy
    o = bpy.data.objects.new("a", l); COL.objects.link(o); o.location = loc; o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
area((-13, -13, 12), (0, 0, 5), 4, 4200, (1, .86, .68), 15); area((13, 3, 9), (0, 0, 5), 2.5, 3600, tuple(.35 + .65 * c for c in ACC), 16); area((3, -9, 22), (0, 0, 2), 8, 2600, (1, .93, .84)); area((0, 14, 20), (0, 10, 4), 12, 3000, (.5, .8, 1)); area((4, -26, 4), (0, 0, 2), 6, 2000, (1, .9, .8), 5)
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.01, .016, .026, 1)
cd = bpy.data.cameras.new("c"); cam = bpy.data.objects.new("c", cd); COL.objects.link(cam); sc.camera = cam;
cd.dof.use_dof = True; cd.sensor_fit = "VERTICAL"; cd.sensor_height = 240; cd.lens = 452; cd.clip_end = 400; cd.dof.aperture_fstop = .42 if K > .6 else .3
for f in range(-1, N + 2):
    p = f / N
    if shot == "hook": pos, look = Vector((-1.6 + 2.2 * p, -21.5 + 2.2 * p, 3.0)), Vector((0, 0, 2.35))
    elif shot == "LSG":      # starts low and close, rises and pulls back to the approved frame
        q = io(f / 24 / 1.9); k = .84 + .16 * q - .03 * max(0, p - .5); pos = Vector((-3 + 4.2 * q + .8 * p, -40 * k, 3.2 + 5.2 * q)); look = Vector((0, 0, 5.0 + 1.0 * q))
    else: k = K * (1.07 - .09 * p); pos = Vector(((-2.2 + 3.6 * p) * K, -40 * k, 8.4 * K)); look = Vector((0, 0, 6.0 * k))
    cam.location = pos; cam.rotation_euler = (look - pos).to_track_quat("-Z", "Y").to_euler(); key(cam, f)
    cd.dof.focus_distance = (Vector((0, -1.2 if shot != "hook" else 0, look.z)) - pos).length; cd.dof.keyframe_insert("focus_distance", frame=f)
sc.render.engine = "CYCLES"; cp = bpy.context.preferences.addons["cycles"].preferences; cp.compute_device_type = "METAL"; cp.get_devices(); [setattr(d, "use", True) for d in cp.devices]
sc.cycles.device = "GPU"; sc.cycles.samples = int(spp); sc.cycles.use_denoising = True; sc.cycles.sample_clamp_indirect = 8
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, int(pct); sc.view_settings.view_transform = "AgX"
try: sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError as e: print("look:", e)
sc.render.fps = 24; sc.render.use_persistent_data = True; sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = .4
sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 96
fr = [int(x) for x in only[0].split(",")] if only and "," in only[0] else range(0, N, int(only[0]) if only else 1)
for f in fr:
    dst = os.path.join(out, f"{F0 + f:04d}.jpg")
    if os.path.exists(dst): continue              # a stopped render carries on where it was
    t0 = time.time(); sc.frame_set(f); sc.cycles.seed = f; sc.render.filepath = dst; bpy.ops.render.render(write_still=True); print(f"FRAME {shot} {f} {time.time() - t0:.1f}s", flush=True)
