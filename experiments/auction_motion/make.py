"""2D motion-graphics Short at 60 fps, cut to the music's beat.  usage: make.py <page> stills t,t,t | make.py <page> video <out.mp4>"""
import subprocess, sys; from pathlib import Path
import numpy as np, soundfile as sf
from sound import FFMPEG, SR, W, fx, put, voice
from playwright.sync_api import sync_playwright
from videolab.cricket_replay import CHROME
H = Path(__file__).parent; name, mode, arg = sys.argv[1:4]
if mode in ("video", "remix") and Path(arg).exists(): sys.exit("exists: pick a new name")
def page(p):
    b = p.chromium.launch(executable_path=str(CHROME), args=["--hide-scrollbars"]); g = b.new_page(viewport={"width": 1080, "height": 1920}); g.on("pageerror", lambda e: print("PAGE ERROR", e))
    g.set_content((H / f"{name}.html").read_text().replace("__PLAYERS__", (H.parent / "auction2027/players.json").read_text()), wait_until="networkidle"); g.evaluate("document.fonts.ready"); g.evaluate("window.ready"); return b, g
with sync_playwright() as p:
    b, g = page(p); VO, FX, T, (TRACK, BPM) = g.evaluate("[VO,FX,TOT,window.MU||['music.mp3',97]]")
    if mode == "stills":
        for i, t in enumerate(arg.split(",")): g.evaluate(f"drawAt({t})"); g.screenshot(path=str(W / f"{name}_{i:02d}.png"))
    b.close()
if mode == "stills": sys.exit()
v = np.zeros(int(T * SR)); e = np.zeros_like(v)
for i, (t, s) in enumerate(VO): w = voice(name, i, s); put(v, t, w); print(f"{t:5.2f}s {len(w) / SR:.2f}s {s}")
for t, n, k in FX: put(e, t, fx(n), k * .4)
m = np.frombuffer(subprocess.run([FFMPEG, "-v", "error", "-i", str(H / TRACK), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout, np.float32)
# line the beats up: try every start offset and keep the one whose drum hits fall on our beats
hop = SR // 200; en = np.sqrt(np.add.reduceat(m[:len(m) // hop * hop] ** 2, np.arange(0, len(m) // hop * hop, hop)) / hop); on = np.maximum(0, np.diff(en, prepend=0)); on = np.convolve(on, np.ones(3), "same"); B = 60 / BPM * 200
best = max(range(20 * 200, len(on) - int(T * 200) - 10), key=lambda o: sum(on[int(o + k * B)] for k in range(int(T / (60 / BPM)))))
mu = m[best * hop:][:len(v)].copy(); mu /= np.sqrt(np.mean(mu ** 2)); duck = np.clip(3 * np.convolve(np.abs(v) > .02, np.ones(SR // 5) / (SR // 5), "same"), 0, 1); mu *= .15 - .07 * duck; mu[-SR:] *= np.linspace(1, 0, SR)
sf.write(str(W / f"{name}.mix.wav"), np.tanh(1.5 * v + e + mu).astype(np.float32), SR); print("music from", best / 200)
if mode == "remix":   # new sound on an already rendered picture: make.py <page> remix <new out.mp4> <rendered.mp4>
    sys.exit(subprocess.run([FFMPEG, "-v", "error", "-n", "-i", sys.argv[4], "-i", str(W / f"{name}.mix.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", arg]).returncode)
with sync_playwright() as p:
    b, g = page(p)
    ff = subprocess.Popen([FFMPEG, "-v", "error", "-n", "-f", "image2pipe", "-framerate", "60", "-c:v", "mjpeg", "-i", "-", "-i", str(W / f"{name}.mix.wav"), "-af", "loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", "48000", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", arg], stdin=subprocess.PIPE)
    for i in range(int(T * 60)): g.evaluate(f"drawAt({i / 60})"); ff.stdin.write(g.screenshot(type="jpeg", quality=94))
    ff.stdin.close(); print("ffmpeg", ff.wait(), f"{T:.1f}s"); b.close()
