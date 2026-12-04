"""Auction props built in Blender -> models/auction.glb (coin, coinTop, stand, gavel, block), used by the three.js Shorts.
usage: blender -b --python assets.py"""
import bpy, bmesh, math, os
H = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True)
def mat(name, rgb, metal, rough):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough; return m
GOLD = mat("gold", (1.0, .56, .12), 1, .24); GOLD2 = mat("goldDeep", (.86, .40, .06), 1, .38)
WOOD = mat("wood", (.20, .055, .02), 0, .28); BRASS = mat("brass", (.95, .62, .22), 1, .2); STAND = mat("stand", (.9, .9, .9), .1, .35)
def lathe(name, prof, seg, m, reed=0.0, smooth=True):
    """prof = [(radius, z)...] turned round the z axis; reed pushes every other segment in (a coin's milled edge)"""
    bm = bmesh.new(); rings = []
    for r, z in prof:
        k = [r - (reed if reed and i % 2 and r > 1.4 else 0) for i in range(seg)]
        rings.append([bm.verts.new((k[i] * math.cos(2 * math.pi * i / seg), k[i] * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for i in range(seg): bm.faces.new((a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i]))
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o); me.materials.append(m)
    for p in me.polygons: p.use_smooth = smooth and len(p.vertices) == 4
    if smooth:
        bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35)); o.select_set(False)
    return o
def join(name, objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join(); objs[0].name = name; return objs[0]
rim = [(1.44, 0), (1.5, .03), (1.5, .17), (1.44, .2)]
lathe("coin", rim, 72, GOLD, .035)
top = lathe("ct", rim + [(1.26, .2), (1.22, .165)], 72, GOLD, .035)
cu = bpy.data.curves.new("rs", "FONT"); cu.body = "₹"; cu.size = 2.1; cu.extrude = .035; cu.bevel_depth = .012; cu.align_x = "CENTER"; cu.align_y = "CENTER"
f = "/System/Library/Fonts/Helvetica.ttc"
t = bpy.data.objects.new("rs", cu); bpy.context.collection.objects.link(t); t.location = (0, 0, .18); cu.materials.append(GOLD2)
bpy.ops.object.select_all(action="DESELECT"); t.select_set(True); bpy.context.view_layer.objects.active = t; bpy.ops.object.convert(target="MESH")
t = bpy.context.view_layer.objects.active; print("RUPEE verts", len(t.data.vertices), "size", tuple(round(x, 2) for x in t.dimensions))
bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS"); t.location = (0, 0, .18)
join("coinTop", [top, t])
lathe("stand", [(1.95, 0), (2.0, .05), (2.0, .95), (1.93, 1.02), (1.8, 1.05)], 96, STAND)
head = lathe("gh", [(.62, -1.25), (.78, -1.2), (.82, -1.0), (.74, -.92), (.74, -.8), (.6, -.5), (.56, 0), (.6, .5), (.74, .8), (.74, .92), (.82, 1.0), (.78, 1.2), (.62, 1.25)], 64, WOOD)
ring = lathe("gr", [(.5, -.16), (.6, -.16), (.63, 0), (.6, .16), (.5, .16)], 64, BRASS)
hand = lathe("hd", [(.13, 0), (.15, .6), (.2, 1.6), (.16, 2.6), (.2, 3.6), (.27, 4.1), (.2, 4.4), (.05, 4.45)], 40, WOOD)
hand.rotation_euler = (0, math.radians(90), 0)
join("gavel", [head, ring, hand])
blk = lathe("bl", [(1.7, 0), (1.8, .06), (1.8, .2), (1.62, .3), (1.55, .52), (1.45, .58)], 96, WOOD); br = lathe("bb", [(1.6, .3), (1.66, .32), (1.66, .4), (1.58, .42)], 96, BRASS)
join("block", [blk, br])
bpy.ops.export_scene.gltf(filepath=H + "/models/auction.glb", export_format="GLB", export_yup=True, export_apply=True)
print("TRIS", {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH"})
