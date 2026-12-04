"""Render chosen frames of a pitch3d .blend to PNGs.  Blender -b <file.blend> --python render_frames.py -- <outdir> <step>"""
import bpy, os, sys
a = sys.argv[sys.argv.index("--") + 1:]; out, step = a[0], int(a[1]) if len(a) > 1 else 6
os.makedirs(out, exist_ok=True); sc = bpy.context.scene
for fr in range(sc.frame_start, sc.frame_end + 1, step):
    sc.frame_set(fr); sc.render.filepath = os.path.join(out, f"f{fr:04d}.png"); bpy.ops.render.render(write_still=True); print("RENDERED", fr, flush=True)
