"""Frames from film.py + text + voice + music -> mp4.  usage: compose.py <frames dir> <out.mp4>  (missing frames repeat the one before)"""
import json, subprocess, sys; from pathlib import Path
import numpy as np, soundfile as sf
H = Path(__file__).parent; sys.path.insert(0, str(H.parent))
from sound import FFMPEG, SR, fx, put
from playwright.sync_api import sync_playwright
from videolab.cricket_replay import CHROME
D, out = Path(sys.argv[1]).resolve(), sys.argv[2]; S = json.loads((H / "shots.json").read_text()); N = S[-1]["f0"] + S[-1]["n"]; secs = N / 24
if Path(out).exists(): sys.exit("exists: pick a new name")
raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(H / "music.mp3"), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout; m = np.frombuffer(raw, np.float32)
hop = SR // 100; e = np.sqrt(np.convolve(m ** 2, np.ones(hop) / hop, "same")[::hop]); L = int(secs * 100)
on = np.maximum(0, np.diff(e, prepend=0)); c = np.cumsum(e); best = max(range(800, len(e) - L - 100, 5), key=lambda i: c[i + L] - c[i])   # the fullest stretch, started on a drum hit
best += int(np.argmax(on[best - 60:best + 60])) - 60; mu = m[max(0, best - 1) * hop:][:int(secs * SR)].copy(); mu /= np.sqrt(np.mean(mu ** 2)) + 1e-6
v = np.zeros(int(secs * SR)); fxs = np.zeros_like(v)
for i, s in enumerate(S): w, _ = sf.read(str(H / f"v{i}.wav")); put(v, s["f0"] / 24 + (.06 if i else .15), w)
for s in S:
    if s["k"] in (T := {"GT": (6, .6), "MI": (9, .6), "KKR": (10, .6), "LSG": (14, .95)}):
        n, sp = T[s["k"]]; put(fxs, s["f0"] / 24 - .12, fx("whoosh"), .12)
        for j in range(n): put(fxs, s["f0"] / 24 + .28 + sp * j / n, fx("coin"), .13)
duck = np.clip(3 * np.convolve(np.abs(v) > .02, np.ones(SR // 4) / (SR // 4), "same"), 0, 1); mu *= .12 - .07 * duck; mu[-SR:] *= np.linspace(1, 0, SR) ** .7
sf.write(str(H / "mix.wav"), np.tanh(1.5 * v + fxs + mu).astype(np.float32), SR); print("music from", round(best / 100, 1), "s")
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=str(CHROME)); g = b.new_page(viewport={"width": 1080, "height": 1920}); g.on("pageerror", lambda x: print("PAGE ERROR", x))
    html = (H / "film.html").read_text().replace("__SHOTS__", json.dumps(S))
    g.route("http://s.local/**", lambda r: r.fulfill(body=(D / r.request.url.split("/")[-1]).read_bytes(), headers={"content-type": "image/jpeg"}) if r.request.url.endswith("jpg") else r.fulfill(body=html, headers={"content-type": "text/html"}))
    g.goto("http://s.local/", wait_until="networkidle"); g.evaluate("document.fonts.ready")
    ff = subprocess.Popen([FFMPEG, "-v", "error", "-n", "-f", "image2pipe", "-framerate", "24", "-c:v", "mjpeg", "-i", "-", "-i", str(H / "mix.wav"), "-af", "loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", "48000", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    last = None
    for f in range(N):
        n = f"{f:04d}.jpg"; last = n if (D / n).exists() else last; g.evaluate("([f,s])=>frame(f,s)", [f, "http://s.local/" + last]); ff.stdin.write(g.screenshot(type="jpeg", quality=95))
    ff.stdin.close(); print("ffmpeg", ff.wait(), f"{secs:.1f}s"); b.close()
