"""3D auction Shorts: Blender props (models/auction.glb) animated in three.js, with voice, music and effects.
usage: make3d.py stills <page> | make3d.py video <page> <out.mp4>"""
import mimetypes, subprocess, sys, time
from pathlib import Path
from sound import FFMPEG, SR, W, audio, np, voice
from playwright.sync_api import sync_playwright
from videolab.cricket_replay import CHROME
import re
H = Path(__file__).parent; THREE = H.parents[1] / "videolab/remotion/node_modules/three"
mode, name = sys.argv[1:3]; out = Path(sys.argv[3]) if mode == "video" else None
if out and out.exists(): sys.exit(f"{out} exists: pick a new name")
def serve(r):
    p = r.request.url.split("http://s.local/")[1]; f = THREE / p[6:] if p.startswith("three/") else H / p
    r.fulfill(status=200, body=f.read_bytes(), headers={"content-type": "text/javascript" if f.suffix == ".js" else mimetypes.guess_type(f.name)[0] or "application/octet-stream"}) if f.is_file() else r.fulfill(status=404)
scn = eval(re.search(r"SCN=(\[\[.*?\]\]);", (H / f"{name}.html").read_text())[1]); T, t0 = [], 0.0   # voices first: edge-tts can't run inside Playwright's loop
for i, (say, pad) in enumerate(scn):
    w = voice(name, i, say) if say else np.zeros(0); d = round((len(w) / SR + pad + (.2 if say else 0)) * 30) / 30; T.append({"t0": t0, "d": d, "wav": w}); t0 += d
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=str(CHROME), args=["--hide-scrollbars", "--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1080, "height": 1920}); pg.on("pageerror", lambda e: print("PAGE ERROR", e)); pg.on("console", lambda m: m.type == "error" and print("console", m.text[:300]))
    pg.route("http://s.local/**", serve); pg.goto(f"http://s.local/{name}.html", wait_until="networkidle"); pg.wait_for_function("window.READY", timeout=30000); pg.evaluate("document.fonts.ready")
    pg.evaluate("t=>setTimes(t)", [{"t0": t["t0"], "d": t["d"]} for t in T]); print(f"{t0:.1f}s")
    if mode == "stills":
        ts = [0, .7] + [t["t0"] + t["d"] * .8 for t in T]; s = time.time()
        for i, t in enumerate(ts): pg.evaluate(f"drawAt({t})"); pg.screenshot(path=str(W / f"{name}_{i:02d}.png"))
        print(f"{(time.time() - s) / len(ts):.2f}s a frame")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(W / f"{name}_%02d.png"), "-vf", "scale=280:-1,tile=7x2", "-frames:v", "1", str(W / f"sheet_{name}.png")], check=True)
    else:
        wav = audio("race", scn, T, pg.evaluate("sfx()"), t0)
        ff = subprocess.Popen([FFMPEG, "-v", "error", "-n", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg", "-i", "-", "-i", str(wav), "-af", "loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", "48000",
                               "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        for i in range(round(t0 * 30)): pg.evaluate(f"drawAt({i / 30})"); ff.stdin.write(pg.screenshot(type="jpeg", quality=93))
        ff.stdin.close(); print("ffmpeg", ff.wait())
    b.close()
