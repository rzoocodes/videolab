"""EXPERIMENT: illustrated (toon-shaded) pitch view in Blender, using free MPFB/MakeHuman characters (CC0 assets).

Run inside Blender (no render happens here, it only builds and saves the scene):
  Blender -b --python videolab/pitch3d/build_scene.py -- <outcome> <out.blend>
outcome: dot | four | six | bowled
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

from bl_ext.blender_org.mpfb.services.humanservice import HumanService as HS

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUTCOME = ARGS[0] if ARGS else "four"
OUT = ARGS[1] if len(ARGS) > 1 else f"/tmp/pitch_{OUTCOME}.blend"
DATA = os.path.expanduser("~/Library/Application Support/Blender/5.2/extensions/.user/blender_org/mpfb/data")
FPS, FAR = 30, 20.12
LIBRARY = ("dot", "four_drive", "four_pull", "six_loft", "six_pull", "bowled", "lbw")
LIB = OUTCOME in LIBRARY
SECONDS = {"dot": 3.6, "four_drive": 3.9, "four_pull": 3.9, "six_loft": 4.2, "six_pull": 4.2, "bowled": 4.0, "lbw": 4.8}.get(OUTCOME, 5.2 if OUTCOME == "six" else 4.8)
SHOT = {"four_drive": "four", "six_loft": "six", "four_pull": "pull", "six_pull": "pull", "lbw": "bowled"}.get(OUTCOME, OUTCOME)
NFRAMES = int(SECONDS * FPS)

FLAT = LIB or OUTCOME == "pull"   # flat traced-illustration look: no shading, thin lines, TV push-in
KEYED = LIB   # kits drawn in marker colours (batter magenta, bowler cyan); the live page swaps in team colours
BOWL_COL, BOWL_TRIM, BAT_COL, BAT_TRIM, HELMET = ("#1f4d2b" if FLAT else "#15803d"), "#facc15", ("#2f7fe0" if FLAT else "#1d4ed8"), "#f97316", "#1e3a8a"
SKIN, HAIR, GRASS, PITCH = "#a0694a", "#1c1410", ("#0b7a24" if FLAT else "#5d8a2b"), ("#e39a64" if FLAT else "#d6cc98")
UMP_SHIRT = "#f0457f" if FLAT else "#f1f5f9"
if KEYED: BAT_COL, BOWL_COL = "#ff00ff", "#00ffff"
INK = 0.55 if FLAT else 1.0

# ----------------------------------------------------------------------------- helpers
lerp = lambda a, b, t: a + (b - a) * t
clamp = lambda v, a=0.0, b=1.0: max(a, min(b, v))
ease = lambda t: t * t * (3 - 2 * t)
ease_out = lambda t: 1 - (1 - t) ** 3


def lin(hexcol):
    h = hexcol.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c) + (1.0,)


def toon_core(nt, base_socket_or_color, shade=0.6):
    """diffuse lighting -> 2-step ramp -> multiply base colour -> emission"""
    if FLAT: shade = 0.88
    n = nt.nodes
    dif = n.new("ShaderNodeBsdfDiffuse"); s2r = n.new("ShaderNodeShaderToRGB"); nt.links.new(dif.outputs[0], s2r.inputs[0])
    ramp = n.new("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (shade, shade, shade, 1); ramp.color_ramp.elements[1].position = 0.32; ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(s2r.outputs[0], ramp.inputs[0])
    mul = n.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs[0].default_value = 1.0
    if isinstance(base_socket_or_color, tuple): mul.inputs[6].default_value = base_socket_or_color
    else: nt.links.new(base_socket_or_color, mul.inputs[6])
    nt.links.new(ramp.outputs[0], mul.inputs[7])
    em = n.new("ShaderNodeEmission"); nt.links.new(mul.outputs[2], em.inputs[0])
    out = n.new("ShaderNodeOutputMaterial"); nt.links.new(em.outputs[0], out.inputs[0])


def toon(name, hexcol, shade=0.6):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    toon_core(nt, lin(hexcol), shade); return m


def toon_kit(name, tex_path, shirt, pants):
    """casual suit texture: white shirt / blue jeans -> recolour by saturation into kit colours"""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); n = nt.nodes
    # shirt above the hem, trousers below: rest-pose height (Generated coords), so prints/logos never show
    tc = n.new("ShaderNodeTexCoord"); sep = n.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    thr = n.new("ShaderNodeMath"); thr.operation = "LESS_THAN"; thr.inputs[1].default_value = 0.56; nt.links.new(sep.outputs[2], thr.inputs[0])
    mix = n.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs[6].default_value = lin(shirt); mix.inputs[7].default_value = lin(pants)
    nt.links.new(thr.outputs[0], mix.inputs[0])
    toon_core(nt, mix.outputs[2]); return m


def outline_mat():
    m = bpy.data.materials.get("ink")
    if m: return m
    m = bpy.data.materials.new("ink"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = lin("#141414")
    out = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(em.outputs[0], out.inputs[0])
    m.use_backface_culling = True; return m


def add_outline(obj, thick=0.012, inward=False):
    thick *= INK
    obj.data.materials.append(outline_mat())
    mod = obj.modifiers.new("ink", "SOLIDIFY"); mod.thickness = thick; mod.offset = -1.0 if inward else 1.0; mod.use_flip_normals = True
    mod.use_rim = False; mod.material_offset = len(obj.data.materials) - 1


def set_mats(obj, mat):
    obj.data.materials.clear(); obj.data.materials.append(mat)


def prim(kind, name, mat, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), ink=0.01, **kw):
    getattr(bpy.ops.mesh, f"primitive_{kind}_add")(location=loc, rotation=rot, **kw)
    o = bpy.context.active_object; o.name = name; o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.shade_smooth()
    set_mats(o, mat)
    if ink: add_outline(o, ink)
    return o


def bone_parent(obj, rig, bone):
    bpy.context.view_layer.update()
    pb = rig.pose.bones[bone]
    tail_mat = rig.matrix_world @ pb.matrix @ Matrix.Translation((0, pb.bone.length, 0))
    mw = obj.matrix_world.copy()
    obj.parent = rig; obj.parent_type = "BONE"; obj.parent_bone = bone
    obj.matrix_parent_inverse = tail_mat.inverted(); obj.matrix_world = mw


def bone_frame(rig, bone):
    bpy.context.view_layer.update()
    pb = rig.pose.bones[bone]; m = rig.matrix_world @ pb.matrix
    return m, (rig.matrix_world @ pb.head), (rig.matrix_world @ pb.tail)


# ----------------------------------------------------------------------------- poses (same joint data as the canvas experiments; metres, x screen-right, y up)
BAT = {
    "stance":   dict(hip=[0.02,0.9], nk=[-0.06,1.42], hd=[-0.13,1.64], eL=[-0.14,1.14], hL=[0.0,0.98], eR=[0.13,1.15], hR=[0.03,1.02], kL=[-0.24,0.47], fL=[-0.25,0], kR=[0.2,0.47], fR=[0.22,0], a=-0.1),
    "back":     dict(hip=[0.03,0.9], nk=[-0.04,1.43], hd=[-0.12,1.65], eL=[-0.06,1.18], hL=[0.14,1.24], eR=[0.24,1.12], hR=[0.19,1.28], kL=[-0.26,0.47], fL=[-0.27,0], kR=[0.2,0.47], fR=[0.22,0], a=2.5),
    "drive":    dict(hip=[-0.12,0.85], nk=[-0.28,1.38], hd=[-0.36,1.58], eL=[-0.36,1.1], hL=[-0.3,0.84], eR=[-0.1,1.05], hR=[-0.25,0.88], kL=[-0.5,0.5], fL=[-0.56,0], kR=[0.12,0.42], fR=[0.22,0], a=-0.35),
    "driveEnd": dict(hip=[-0.14,0.86], nk=[-0.26,1.4], hd=[-0.34,1.6], eL=[-0.46,1.34], hL=[-0.3,1.56], eR=[-0.12,1.3], hR=[-0.25,1.52], kL=[-0.5,0.5], fL=[-0.56,0], kR=[0.1,0.4], fR=[0.2,0.06], a=-2.9),
    "defend":   dict(hip=[-0.08,0.86], nk=[-0.26,1.38], hd=[-0.34,1.58], eL=[-0.32,1.18], hL=[-0.3,0.96], eR=[-0.06,1.08], hR=[-0.24,0.9], kL=[-0.44,0.5], fL=[-0.48,0], kR=[0.12,0.44], fR=[0.22,0], a=0.12),
    "loft":     dict(hip=[-0.05,0.9], nk=[-0.12,1.42], hd=[-0.2,1.62], eL=[-0.25,1.16], hL=[-0.18,0.96], eR=[0.02,1.12], hR=[-0.12,0.99], kL=[-0.4,0.48], fL=[-0.42,0], kR=[0.18,0.45], fR=[0.25,0], a=-0.9),
    "pull":     dict(hip=[0.06,0.92], nk=[0.0,1.45], hd=[-0.06,1.66], eL=[-0.2,1.3], hL=[-0.1,1.22], eR=[0.12,1.25], hR=[-0.05,1.24], kL=[-0.2,0.48], fL=[-0.22,0.05], kR=[0.22,0.46], fR=[0.28,0], a=-1.5),
    "pullEnd":  dict(hip=[0.06,0.93], nk=[0.04,1.46], hd=[-0.02,1.67], eL=[-0.05,1.5], hL=[0.12,1.6], eR=[0.25,1.45], hR=[0.15,1.58], kL=[-0.18,0.48], fL=[-0.2,0.08], kR=[0.22,0.46], fR=[0.28,0], a=-3.9),
    "loftEnd":  dict(hip=[-0.02,0.92], nk=[-0.04,1.45], hd=[-0.1,1.66], eL=[-0.16,1.6], hL=[0.05,1.76], eR=[0.22,1.55], hR=[0.1,1.72], kL=[-0.4,0.48], fL=[-0.42,0], kR=[0.16,0.44], fR=[0.25,0.04], a=-4.0),
}
BOWL = {
    "runA":    dict(hip=[0,0.98], nk=[0,1.5], hd=[0,1.72], eL=[-0.26,1.22], hL=[-0.22,1.42], eR=[0.27,1.18], hR=[0.3,0.95], kL=[-0.1,0.5], fL=[-0.1,0.02], kR=[0.1,0.62], fR=[0.12,0.32]),
    "runB":    dict(hip=[0,0.98], nk=[0,1.5], hd=[0,1.72], eL=[-0.27,1.18], hL=[-0.3,0.95], eR=[0.26,1.22], hR=[0.22,1.42], kL=[-0.1,0.62], fL=[-0.12,0.32], kR=[0.1,0.5], fR=[0.1,0.02]),
    "bound":   dict(hip=[0,1.15], nk=[0.02,1.68], hd=[0.02,1.9], eL=[-0.25,1.85], hL=[-0.18,2.12], eR=[0.25,1.36], hR=[0.14,1.26], kL=[-0.12,0.76], fL=[-0.12,0.45], kR=[0.12,0.7], fR=[0.15,0.36]),
    "coil":    dict(hip=[0.03,0.95], nk=[0.05,1.48], hd=[0.05,1.7], eL=[-0.3,1.75], hL=[-0.35,2.02], eR=[0.36,1.25], hR=[0.46,1.0], kL=[-0.15,0.55], fL=[-0.2,0.25], kR=[0.1,0.48], fR=[0.12,0]),
    "release": dict(hip=[-0.03,0.92], nk=[-0.03,1.48], hd=[-0.06,1.68], eL=[-0.35,1.15], hL=[-0.3,0.9], eR=[0.12,1.86], hR=[0.06,2.2], kL=[-0.18,0.48], fL=[-0.2,0], kR=[0.15,0.5], fR=[0.25,0.15]),
    "follow":  dict(hip=[-0.05,0.85], nk=[-0.1,1.3], hd=[-0.14,1.5], eL=[-0.38,1.0], hL=[-0.35,0.75], eR=[-0.15,1.0], hR=[-0.35,0.7], kL=[-0.15,0.45], fL=[-0.18,0], kR=[0.05,0.35], fR=[0.05,0.1]),
}
UMP_OUT = dict(hip=[0,0.95], nk=[0,1.5], hd=[0,1.72], eL=[-0.24,1.2], hL=[-0.24,0.93], eR=[0.3,1.78], hR=[0.3,2.1], kL=[-0.1,0.5], fL=[-0.12,0], kR=[0.1,0.5], fR=[0.12,0])
APPEAL = dict(hip=[-0.2,0.95], nk=[-0.22,1.5], hd=[-0.22,1.72], eL=[-0.5,1.7], hL=[-0.45,2.05], eR=[0.06,1.72], hR=[0.0,2.08], kL=[-0.3,0.48], fL=[-0.32,0], kR=[-0.08,0.5], fR=[-0.05,0])
UMP = dict(hip=[0,0.95], nk=[0,1.5], hd=[0,1.72], eL=[-0.24,1.2], hL=[-0.24,0.93], eR=[0.24,1.2], hR=[0.24,0.93], kL=[-0.1,0.5], fL=[-0.12,0], kR=[0.1,0.5], fR=[0.12,0])
KEYS = ["hip", "nk", "hd", "eL", "hL", "eR", "hR", "kL", "fL", "kR", "fR"]


def mix(a, b, t):
    r = {k: [lerp(a[k][0], b[k][0], t), lerp(a[k][1], b[k][1], t)] for k in KEYS}; r["a"] = lerp(a.get("a", 0), b.get("a", 0), t); return r


def track(keys, t):
    if t <= keys[0][0]: return keys[0][1]
    for i in range(1, len(keys)):
        if t <= keys[i][0]: return mix(keys[i - 1][1], keys[i][1], ease((t - keys[i - 1][0]) / (keys[i][0] - keys[i - 1][0])))
    return keys[-1][1]


T_BOUND, T_LAND, T_REL, T_PITCH, T_BAT = 1300, 1600, 1900, 2250, 2450


def bowler_at(t):
    x = -0.55
    if t < T_BOUND:
        z = lerp(-7.5, 0.2, t / T_BOUND); ph = (math.sin(t / 75) + 1) / 2; p = mix(BOWL["runA"], BOWL["runB"], ph)
    else:
        z = lerp(0.2, 1.0, (t - T_BOUND) / (T_REL - T_BOUND)) if t < T_REL else 1.0 + 1.6 * ease_out(clamp((t - T_REL) / 900))
        if t > T_REL: x = lerp(-0.55, -1.2, ease_out(clamp((t - T_REL) / 900)))
        keys = [(T_BOUND, BOWL["runA"]), (T_BOUND + 180, BOWL["bound"]), (T_LAND, BOWL["coil"]), (T_REL, BOWL["release"]), (T_REL + 380, BOWL["follow"])]
        if OUTCOME in ("lbw", "bowled"): keys.append((T_BAT + 420, APPEAL))     # arms up: appeal / celebration
        p = track(keys, t)
    return x, z, p


def batter_at(t):
    OUTCOME = SHOT
    if OUTCOME == "dot": return track([(1700, BAT["stance"]), (2150, mix(BAT["stance"], BAT["back"], 0.55)), (T_BAT - 20, BAT["defend"])], t)
    if OUTCOME == "pull": return track([(1700, BAT["stance"]), (2150, BAT["back"]), (T_BAT, BAT["pull"]), (T_BAT + 320, BAT["pullEnd"])], t)
    if OUTCOME == "six": return track([(1700, BAT["stance"]), (2150, BAT["back"]), (T_BAT, BAT["loft"]), (T_BAT + 300, BAT["loftEnd"])], t)
    if OUTCOME == "bowled": return track([(1700, BAT["stance"]), (2150, BAT["back"]), (T_BAT + 40, BAT["drive"]), (T_BAT + 380, mix(BAT["drive"], BAT["driveEnd"], 0.4))], t)
    return track([(1700, BAT["stance"]), (2150, BAT["back"]), (T_BAT, BAT["drive"]), (T_BAT + 320, BAT["driveEnd"])], t)


# ----------------------------------------------------------------------------- characters
class Player:
    """MPFB human + game rig, posed through IK targets from 2D joint data.
    view: 'back' (seen from behind), 'side' (profile facing screen-left, opened towards camera)"""

    def __init__(self, name, view, facing, kit, hair=True, md=None):
        self.name, self.view = name, view
        self.F = Vector(facing).normalized(); self.R = Vector((self.F.y, -self.F.x, 0)); self.Z = Vector((0, 0, 1))
        macro = {"gender": 1.0, "age": 0.45, "muscle": 0.72, "weight": 0.5, "proportions": 0.75, "height": 0.62, "cupsize": 0.5, "firmness": 0.5,
                 "race": {"asian": 0.45, "caucasian": 0.1, "african": 0.45}}
        macro.update(md or {})
        self.body = HS.create_human(macro_detail_dict=macro); self.body.name = f"{name}.body"
        self.rig = HS.add_builtin_rig(self.body, "game_engine"); self.rig.name = f"{name}.rig"
        suit = HS.add_mhclo_asset(f"{DATA}/clothes/male_casualsuit06/male_casualsuit06.mhclo", self.body, asset_type="Clothes", subdiv_levels=0)
        shoes = HS.add_mhclo_asset(f"{DATA}/clothes/shoes01/shoes01.mhclo", self.body, asset_type="Clothes", subdiv_levels=0)
        extras = []
        if hair: extras.append(HS.add_mhclo_asset(f"{DATA}/hair/short02/short02.mhclo", self.body, asset_type="Hair", subdiv_levels=0))
        try: extras.append(HS.add_mhclo_asset(f"{DATA}/eyebrows/eyebrow001/eyebrow001.mhclo", self.body, asset_type="Eyebrows", subdiv_levels=0))
        except Exception: pass
        # materials: flat toon skin, kit recolour, white shoes, dark hair
        set_mats(self.body, toon("skin", SKIN, 0.68))   # MPFB body comes with no material slots
        add_outline(self.body, 0.01)
        set_mats(suit, toon_kit(f"{name}.kit", f"{DATA}/clothes/male_casualsuit06/male_casualsuit06_diffuse.png", kit[0], kit[1])); add_outline(suit, 0.012)
        set_mats(shoes, toon(f"{name}.shoes", kit[2] if len(kit) > 2 else "#f8fafc", 0.7)); add_outline(shoes, 0.01)
        for e in extras:
            if e: set_mats(e, toon("hair", HAIR, 0.55))
        self.targets = {}
        bpy.context.view_layer.update()
        self.rest_pelvis_z = (self.rig.matrix_world @ self.rig.pose.bones["pelvis"].head).z
        self._ik()

    def _empty(self, n):
        e = bpy.data.objects.new(f"{self.name}.{n}", None); bpy.context.collection.objects.link(e); e.empty_display_size = 0.05; return e

    def _ik(self):
        pb = self.rig.pose.bones
        for side in "lr":
            for chain, tgt in (("lowerarm", "hand"), ("calf", "foot")):
                t = self._empty(f"{tgt}_{side}"); pole = self._empty(f"{chain}_pole_{side}")
                c = pb[f"{chain}_{side}"].constraints.new("IK"); c.target = t; c.pole_target = pole; c.chain_count = 2; c.pole_angle = -math.pi / 2
                self.targets[f"{tgt}_{side}"] = t; self.targets[f"{chain}_pole_{side}"] = pole; self.targets[f"{chain}_ik_{side}"] = c
        for b in ("spine_01", "spine_02", "spine_03", "head"): pb[b].rotation_mode = "XYZ"

    # 2D joint -> world point
    def w(self, origin, xy, lat=0.0, fwd=0.0):
        o = Vector((origin[0], origin[1], 0))
        if self.view == "side": return o + self.F * (-xy[0]) + self.R * lat + self.Z * xy[1]
        return o + self.R * xy[0] + self.F * fwd + self.Z * xy[1]

    def joints(self, origin, p):
        """world positions for pelvis, neck, hands, elbows, ankles, knees; side letters are the person's own l/r"""
        J = {}
        side = self.view == "side"
        for key, bone_side, lat in (("L", "l", -0.13), ("R", "r", 0.13)):
            h, e, k, f = p["h" + key], p["e" + key], p["k" + key], p["f" + key]
            lift = clamp(f[1] / 0.4)
            J[f"hand_{bone_side}"] = self.w(origin, h, lat * 0.25 if side else 0, 0.22 if h[1] > 1.7 else 0.12)
            J[f"elbow_{bone_side}"] = self.w(origin, e, lat * 1.4 if side else 0, -0.05)
            J[f"knee_{bone_side}"] = self.w(origin, k, lat, 0.12 + 0.25 * lift)
            J[f"ankle_{bone_side}"] = self.w(origin, [f[0], f[1] + 0.08], lat, -0.12 * lift)
        J["pelvis"] = self.w(origin, p["hip"]); J["neck"] = self.w(origin, p["nk"])
        return J

    def pose(self, origin, p, frame=None):
        J = self.joints(origin, p)
        ang = math.atan2(self.F.x, -self.F.y)
        self.rig.rotation_euler = (0, 0, ang)
        self.rig.location = J["pelvis"] - Vector((0, 0, self.rest_pelvis_z))
        # spine lean towards the neck point, split over three spine bones (axes from calibration)
        v = (J["neck"] - J["pelvis"]).normalized()
        lean_f = math.atan2(v.dot(self.F), v.dot(self.Z)); lean_r = math.atan2(v.dot(self.R), v.dot(self.Z))
        pb = self.rig.pose.bones
        for b in ("spine_01", "spine_02", "spine_03"):
            r = [0.0, 0.0, 0.0]
            r[self.cal_f[0]] += self.cal_f[1] * lean_f / 3; r[self.cal_r[0]] += self.cal_r[1] * lean_r / 3
            pb[b].rotation_euler = r
        for s in "lr":
            self.targets[f"hand_{s}"].location = J[f"hand_{s}"]; self.targets[f"foot_{s}"].location = J[f"ankle_{s}"]
            mid_a = (J[f"hand_{s}"] + J["neck"]) / 2; mid_l = (J[f"ankle_{s}"] + J["pelvis"]) / 2
            self.targets[f"lowerarm_pole_{s}"].location = J[f"elbow_{s}"] + (J[f"elbow_{s}"] - mid_a).normalized() * 0.6 - self.F * 0.15
            self.targets[f"calf_pole_{s}"].location = J[f"knee_{s}"] + (J[f"knee_{s}"] - mid_l).normalized() * 0.6 + self.F * 0.6
        if frame is not None:
            self.rig.keyframe_insert("location", frame=frame); self.rig.keyframe_insert("rotation_euler", frame=frame)
            for b in ("spine_01", "spine_02", "spine_03"): pb[b].keyframe_insert("rotation_euler", frame=frame)
            for n, t in self.targets.items():
                if not n.startswith(("lowerarm_ik", "calf_ik")): t.keyframe_insert("location", frame=frame)
        return J

    def calibrate(self, origin, p):
        """find which spine axis bends forward / sideways, and the best IK pole angles, by measuring the posed rig"""
        pb = self.rig.pose.bones
        self.cal_f, self.cal_r = (0, 1.0), (2, 1.0)
        self.rig.rotation_euler = (0, 0, math.atan2(self.F.x, -self.F.y)); self.rig.location = (origin[0], origin[1], 0)
        bpy.context.view_layer.update()
        base = self.rig.matrix_world @ pb["neck_01"].head
        moves = {}
        for ax in (0, 1, 2):
            r = [0, 0, 0]; r[ax] = 0.3
            for b in ("spine_01",): pb[b].rotation_euler = r
            bpy.context.view_layer.update(); d = (self.rig.matrix_world @ pb["neck_01"].head) - base
            moves[ax] = (d.dot(self.F), d.dot(self.R)); pb["spine_01"].rotation_euler = (0, 0, 0)
        fa = max(moves, key=lambda a: abs(moves[a][0])); ra = max((a for a in moves if a != fa), key=lambda a: abs(moves[a][1]))
        self.cal_f = (fa, 1.0 if moves[fa][0] > 0 else -1.0); self.cal_r = (ra, 1.0 if moves[ra][1] > 0 else -1.0)
        # pole angles: try four, keep the one that puts elbows/knees nearest the wanted points
        J = self.pose(origin, p)
        for s in "lr":
            for chain, want, bone in (("lowerarm", f"elbow_{s}", f"lowerarm_{s}"), ("calf", f"knee_{s}", f"calf_{s}")):
                c = self.targets[f"{chain}_ik_{s}"]; best = None
                for a in (-math.pi / 2, 0.0, math.pi / 2, math.pi):
                    c.pole_angle = a; bpy.context.view_layer.update()
                    err = ((self.rig.matrix_world @ pb[bone].head) - J[want]).length
                    if best is None or err < best[0]: best = (err, a)
                c.pole_angle = best[1]
        print(f"CAL {self.name}: spine fwd axis {self.cal_f}, side axis {self.cal_r}, poles",
              {k: round(v.pole_angle, 2) for k, v in self.targets.items() if k.endswith(("ik_l", "ik_r"))})


# ----------------------------------------------------------------------------- build
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x, sc.render.resolution_y = (1920, 1080) if LIB else (1080, 1920); sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, NFRAMES
    sc.view_settings.view_transform = "Standard"; sc.render.film_transparent = False
    try: sc.eevee.taa_render_samples = 16
    except Exception: pass
    world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = lin(GRASS); world.node_tree.nodes["Background"].inputs[1].default_value = 0.6

    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.2; sun.angle = 0.2
    so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(50), 0, math.radians(-35))

    # flat ground, pitch, creases
    def flat(name, hexcol, size, loc):
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc); o = bpy.context.active_object; o.name = name; o.scale = (*size, 1)
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        em = nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = lin(hexcol); out = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(em.outputs[0], out.inputs[0])
        set_mats(o, m); return o
    flat("grass", GRASS, (400, 400), (0, FAR / 2, 0))
    flat("pitch", PITCH, (3.2, FAR + 2.8), (0, FAR / 2, 0.002))
    for y in (0, FAR): flat(f"bowlcrease{y}", "#fbfaf2", (2.64, 0.05), (0, y, 0.004))
    for y in (1.22, FAR - 1.22): flat(f"popcrease{y}", "#fbfaf2", (3.2, 0.05), (0, y, 0.004))

    # stumps + bails
    wood = toon("stump", "#f3e6c4", 0.75); bail = toon("bail", "#f59e0b", 0.7)
    stumps = {}
    for y in (0, FAR):
        for i, x in enumerate((-0.11, 0, 0.11)):
            stumps[(y, i)] = prim("cylinder", f"stump{y}_{i}", wood, loc=(x, y, 0.355), radius=0.019, depth=0.71, vertices=12, ink=0.008)
        for j, x in enumerate((-0.055, 0.055)):
            stumps[(y, "b", j)] = prim("cylinder", f"bail{y}_{j}", bail, loc=(x, y, 0.72), rot=(0, math.pi / 2, 0), radius=0.012, depth=0.11, vertices=8, ink=0.006)

    # camera: TV long lens from high behind the bowler, portrait
    el, D, tgt = math.radians(11), 110.0, Vector((0, 10.05, 0.9))
    cam = bpy.data.cameras.new("cam"); cam.lens = 344; cam.sensor_fit = "VERTICAL"; cam.sensor_height = 24; cam.clip_end = 400; cam.shift_y = 0.036
    co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co); sc.camera = co
    co.location = (0, tgt.y - D * math.cos(el), tgt.z + D * math.sin(el))
    co.rotation_euler = (tgt - co.location).to_track_quat("-Z", "Y").to_euler()
    if FLAT:   # TV push-in: wide on the delivery, then zoom onto the batter for the shot
        aim = bpy.data.objects.new("aim", None); sc.collection.objects.link(aim)
        tr = co.constraints.new("TRACK_TO"); tr.target = aim; tr.track_axis = "TRACK_NEGATIVE_Z"; tr.up_axis = "UP_Y"; cam.shift_y = 0
        f_ = lambda ms: int(ms / 1000 * FPS) + 1
        WIDE, ZOOM = ((0, 9.6, 0.9), 300), ((0.45, 18.8, 1.05), 820)
        if not LIB: WIDE, ZOOM = ((0, 9.4, 0.6), 290), ((0.5, 18.75, 1.1), 760)
        shots = [(1, *WIDE), (60, *WIDE), (78, *ZOOM)]
        if OUTCOME == "lbw": shots += [(f_(T_BAT + 650), *ZOOM), (f_(T_BAT + 1150), *WIDE), (NFRAMES, *WIDE)]   # pull back to show the umpire's finger
        else: shots += [(NFRAMES, *ZOOM)]
        for fr, loc, lens in shots:
            aim.location = loc; cam.lens = lens; aim.keyframe_insert("location", frame=fr); cam.keyframe_insert("lens", frame=fr)

    # players
    batter = Player("batter", "side", (-0.87, -0.5, 0), (BAT_COL, BAT_COL), hair=True)
    bowler = Player("bowler", "back", (0, 1, 0), (BOWL_COL, BOWL_COL), hair=True)
    umpire = Player("umpire", "back", (0, 1, 0), (UMP_SHIRT, "#1f2937", "#111827"), hair=True, md={"age": 0.7, "muscle": 0.5, "weight": 0.6})
    BAT_O, UMP_O = (0.32, FAR - 1.2), (0.42, -1.5)
    batter.calibrate(BAT_O, BAT["stance"]); bowler.calibrate((-0.55, -7.5), BOWL["runA"]); umpire.calibrate(UMP_O, UMP)
    umpire.pose(UMP_O, UMP, frame=1)
    if OUTCOME == "lbw":
        umpire.pose(UMP_O, UMP, frame=int((T_BAT + 800) / 1000 * FPS) + 1); umpire.pose(UMP_O, UMP_OUT, frame=int((T_BAT + 1150) / 1000 * FPS) + 1)

    # batter kit: pads, gloves, helmet with grille, bat
    white = toon("pad", "#f8fafc", 0.72); navy = toon("helmet", HELMET, 0.55); steel = toon("grille", "#94a3b8", 0.6); orange = toon("trim", BAT_TRIM, 0.6)
    batter.pose(BAT_O, BAT["stance"]); bpy.context.view_layer.update()
    for s in "lr":
        m, h, t = bone_frame(batter.rig, f"calf_{s}")
        mid = (h + t) / 2 + (t - h).normalized() * 0.02; up = (t - h).normalized()
        pad = prim("cylinder", f"pad_{s}", white, loc=mid, radius=0.1, depth=(t - h).length * 1.05, vertices=16, ink=0.01)
        pad.rotation_mode = "QUATERNION"; pad.rotation_quaternion = up.to_track_quat("Z", "Y")
        pad.scale = (1.15, 0.85, 1); bone_parent(pad, batter.rig, f"calf_{s}")
        m, h, t = bone_frame(batter.rig, f"hand_{s}")
        glove = prim("uv_sphere", f"glove_{s}", white, loc=(h + t) / 2, radius=0.06, segments=16, ring_count=10, ink=0.008)
        glove.scale = (1.0, 1.3, 0.9); bone_parent(glove, batter.rig, f"hand_{s}")
    m, h, t = bone_frame(batter.rig, "head")
    hc = h + (t - h) * 0.55
    helmet = prim("uv_sphere", "helmet", navy, loc=hc, radius=0.125, segments=24, ring_count=12, ink=0.01); helmet.scale = (1.05, 1.12, 1.0)
    bone_parent(helmet, batter.rig, "head")
    face_dir = -batter.F * -1  # helmet front faces the batter's forward
    for i, dz in enumerate((-0.03, -0.07, -0.11)):
        bar = prim("cylinder", f"grille{i}", steel, loc=hc + batter.F * 0.11 + Vector((0, 0, dz)), radius=0.007, depth=0.17, vertices=6, ink=0.004)
        bar.rotation_mode = "QUATERNION"; bar.rotation_quaternion = batter.R.to_track_quat("Z", "Y"); bone_parent(bar, batter.rig, "head")
    peak = prim("cube", "peak", navy, loc=hc + batter.F * 0.12 + Vector((0, 0, 0.03)), size=1, ink=0.006); peak.scale = (0.06, 0.16, 0.012)
    peak.rotation_mode = "QUATERNION"; peak.rotation_quaternion = batter.F.to_track_quat("X", "Z"); bone_parent(peak, batter.rig, "head")

    bat_e = bpy.data.objects.new("bat", None); sc.collection.objects.link(bat_e); bat_e.rotation_mode = "QUATERNION"
    grip = prim("cylinder", "bat_grip", toon("grip", "#27272a", 0.6), loc=(0, 0.08, 0), rot=(math.pi / 2, 0, 0), radius=0.017, depth=0.3, vertices=10, ink=0.005)
    blade = prim("cube", "bat_blade", toon("willow", "#ecc98a", 0.72), loc=(0, 0.53, 0), size=1, ink=0.008); blade.scale = (0.108, 0.58, 0.05)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    sticker = prim("cube", "bat_sticker", toon("sticker", "#dc2626", 0.6), loc=(0, 0.33, 0.026), size=1, ink=0); sticker.scale = (0.11, 0.08, 0.004)
    for o in (grip, blade, sticker): o.parent = bat_e

    # bowler shirt number band (simple yellow trim on the back)
    # ball
    ball = prim("uv_sphere", "ball", toon("ballw", "#fafafa", 0.8), radius=0.045, segments=16, ring_count=10, ink=0.006)

    # ---------------------------------------------------------------- animate every frame
    C = (0.02, 0.36, FAR - 1.45) if OUTCOME == "lbw" else (-0.06, 0.42, FAR - 1.6)   # lbw: ball strikes the front pad
    hit_frame = None
    for fr in range(1, NFRAMES + 1):
        t = (fr - 1) / FPS * 1000
        bx, bz, bp = bowler_at(t); bowler.pose((bx, bz), bp, frame=fr)
        p = batter_at(t); Jb = batter.pose(BAT_O, p, frame=fr)
        # bat: from the hands, in the batter's swing plane
        hm = (Jb["hand_l"] + Jb["hand_r"]) / 2; a = p["a"]
        d = (batter.F * (-math.sin(a)) + Vector((0, 0, -math.cos(a)))).normalized()
        xa = batter.R; za = xa.cross(d)
        bat_e.location = hm; bat_e.rotation_quaternion = Matrix((xa, d, za)).transposed().to_quaternion()
        bat_e.keyframe_insert("location", frame=fr); bat_e.keyframe_insert("rotation_quaternion", frame=fr)
        # ball
        Jw = bowler.joints((bx, bz), bp)
        if t < T_REL:
            loc = Jw["hand_r"]
        else:
            rel = bowler.joints(bowler_at(T_REL)[:2], BOWL["release"])["hand_r"]
            R0 = (rel.x, rel.z, rel.y); Pp = (-0.04, 0.0, 15.2)
            if t < T_PITCH:
                u = (t - T_REL) / (T_PITCH - T_REL); q = (lerp(R0[0], Pp[0], u), lerp(R0[1], 0.045, u ** 1.25), lerp(R0[2], Pp[2], u))
            elif SHOT == "bowled" and OUTCOME != "lbw":
                u = (t - T_PITCH) / (T_BAT + 80 - T_PITCH)
                if u <= 1: q = (lerp(Pp[0], 0, u), 0.045 + 0.32 * math.sin(u * math.pi / 2), lerp(Pp[2], FAR, u))
                else:
                    hit_frame = hit_frame or fr; v = clamp((t - T_BAT - 80) / 400); q = (0, 0.36 - 0.31 * v, FAR + 1.4 * ease_out(v))
            elif t < T_BAT:
                u = (t - T_PITCH) / (T_BAT - T_PITCH); q = (lerp(Pp[0], C[0], u), 0.045 + (C[1] - 0.045) * math.sin(u * math.pi / 2), lerp(Pp[2], C[2], u))
            else:
                u = t - T_BAT
                if OUTCOME == "lbw": v = ease_out(clamp(u / 700)); q = (lerp(C[0], 0.35, v), max(0.045, C[1] - u / 300), lerp(C[2], FAR - 2.4, v))
                elif OUTCOME == "six_pull": v = clamp(u / 1500); q = (lerp(C[0], 26, v), C[1] + 26 * math.sin(v * math.pi * 0.6), lerp(C[2], FAR - 6, v))
                elif SHOT == "four": v = clamp(u / 1100); q = (lerp(C[0], -24, v), max(0.045, C[1] - u / 250), lerp(C[2], FAR - 7, v))
                elif SHOT == "pull": v = clamp(u / 1000); q = (lerp(C[0], 22, v), max(0.045, C[1] + 1.2 * math.sin(v * math.pi * 0.5) - 1.6 * v * v), lerp(C[2], FAR - 3, v))
                elif SHOT == "six": v = clamp(u / 1500); q = (lerp(C[0], 14, v), C[1] + 30 * math.sin(v * math.pi * 0.6), lerp(C[2], 4, v))
                else: v = ease_out(clamp(u / 800)); q = (lerp(C[0], -0.25, v), max(0.045, C[1] * (1 - u / 140)), lerp(C[2], FAR - 4.5, v))
            loc = Vector((q[0], q[2], q[1]))
        ball.location = loc; ball.keyframe_insert("location", frame=fr)
    if hit_frame:   # stumps knocked back, bails fly
        for i, lean in ((0, 0.35), (1, 1.1), (2, 0.15)):
            o = stumps[(FAR, i)]; o.keyframe_insert("rotation_euler", frame=hit_frame); o.keyframe_insert("location", frame=hit_frame)
            o.rotation_euler = (lean, 0, 0); o.location.z = 0.355 * math.cos(lean); o.location.y = FAR + 0.355 * math.sin(lean)
            o.keyframe_insert("rotation_euler", frame=hit_frame + 8); o.keyframe_insert("location", frame=hit_frame + 8)
        for j, vx in ((0, -1.6), (1, 1.4)):
            o = stumps[(FAR, "b", j)]; x0, z0 = o.location.x, o.location.z
            for k in range(0, 40, 2):
                tt = k / FPS; o.location = (x0 + vx * tt, FAR + 2.0 * tt, max(0.01, z0 + 3.6 * tt - 4.9 * tt * tt)); o.rotation_euler = (0, math.pi / 2 + 8 * tt, 5 * tt)
                o.keyframe_insert("location", frame=hit_frame + k); o.keyframe_insert("rotation_euler", frame=hit_frame + k)
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print("SAVED", OUT, "frames", NFRAMES)


build()
