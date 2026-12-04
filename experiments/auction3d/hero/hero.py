"""One finished frame (Cycles): Lucknow's purse as a tower of real-looking coins on a lit auction stage.
usage: blender -b --factory-startup --python hero.py -- <out.png> <percent> <samples>"""
import bpy, bmesh, math, random, sys, time
from mathutils import Vector
out, pct, spp = sys.argv[sys.argv.index("--") + 1:][:3]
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
WALL = mat("wall", (.012, .018, .026), 0, .6); TEAL = mat("teal", (.02, .55, .8), 0, .5, 4); WARM = mat("warm", (1, .55, .2), 0, .5, 3.5)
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
for x, y, v in ((0, 0, 47.45), (-4.6, 7, 41.65), (4.7, 9, 40.15), (-9.5, 17, 39.5), (9.6, 19, 30.25), (1.6, 22, 28.05)): tower(x, y, v)
def lean(ang, deg=76):  # a coin resting against the plinth, face to the camera
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg)); b = 2.12 + .8 * c / s + .02; y = -b + 1.5 * c
    o = put((-y * math.sin(ang), y * math.cos(ang), 1.5 * s), (math.radians(deg), 0, ang))
lean(-1.02); lean(1.08)
put((3.5, -4.0, 0), (0, 0, .4)); put((-3.3, -4.6, 0), (0, 0, 2)); put((-3.0, -4.3, .2), (0, 0, 1)); put((1.0, -6.2, 0), (0, 0, -.3)); put((-6.0, -2.0, 0)); put((5.6, -1.0, 0))
bpy.ops.mesh.primitive_plane_add(size=300); bpy.context.object.data.materials.append(FLOOR)
bpy.ops.mesh.primitive_torus_add(major_radius=5.2, minor_radius=.05, major_segments=200, location=(0, -.5, .02)); bpy.context.object.data.materials.append(TEAL)
def box(loc, dim, m): bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.scale = dim; o.data.materials.append(m)
box((0, 46, 20), (120, 1, 60), WALL)
for i in range(-9, 10): box((i * 3.4, 44, 4.5), (.12, .2, 12), TEAL if i % 3 else WARM)
tx = text("LSG", .74, .025, GOLD, "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"); tx.location = (0, -2.15, .36); tx.rotation_euler = (math.pi / 2, 0, 0)
def area(loc, to, size, w, rgb, sy=None):
    l = bpy.data.lights.new("a", "AREA"); l.energy = w; l.color = rgb; l.size = size
    if sy: l.shape = "RECTANGLE"; l.size_y = sy
    o = bpy.data.objects.new("a", l); COL.objects.link(o); o.location = loc; o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
area((-13, -13, 12), (0, 0, 5), 4, 4200, (1, .86, .68), 15); area((13, 3, 9), (0, 0, 5), 2.5, 3600, (.35, .8, 1), 16); area((3, -9, 22), (0, 0, 2), 8, 2600, (1, .93, .84)); area((0, 14, 20), (0, 10, 4), 12, 3000, (.5, .8, 1)); area((4, -26, 4), (0, 0, 2), 6, 2000, (1, .9, .8), 5)
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.01, .016, .026, 1)
cd = bpy.data.cameras.new("c"); cam = bpy.data.objects.new("c", cd); COL.objects.link(cam); sc.camera = cam; cam.location = (1.2, -40, 8.4); cam.rotation_euler = (Vector((0, 0, 6.0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
cd.sensor_fit = "VERTICAL"; cd.sensor_height = 240; cd.lens = 452; cd.clip_end = 400; cd.dof.use_dof = True; cd.dof.focus_distance = 38.7; cd.dof.aperture_fstop = .42
sc.render.engine = "CYCLES"; cp = bpy.context.preferences.addons["cycles"].preferences; cp.compute_device_type = "METAL"; cp.get_devices(); [setattr(d, "use", True) for d in cp.devices]
sc.cycles.device = "GPU"; sc.cycles.samples = int(spp); sc.cycles.use_denoising = True; sc.cycles.sample_clamp_indirect = 8
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, int(pct); sc.view_settings.view_transform = "AgX"
try: sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError as e: print("look:", e)
sc.render.filepath = out; t0 = time.time(); bpy.ops.render.render(write_still=True); print(f"RENDERED {time.time() - t0:.1f}s")
