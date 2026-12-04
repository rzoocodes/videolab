"""Auction Shorts with voice (Neerja), a beat and sound effects made here in code (no licences needed).
usage: make2.py stills <name...> | make2.py video <name>=<out.mp4> ...   names: race quiz spin xi"""
import json, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
from videolab.cricket_replay import CHROME, FFMPEG
from videolab.story import tts
H = Path(__file__).parent; W = H / "work"; W.mkdir(exist_ok=True); SR = 48000
POOL = ThreadPoolExecutor(1)   # edge-tts needs a thread without a running event loop
CFG = {"story": {"voices": {"en": "edge:en-IN-NeerjaNeural"}, "speed": 1.12}}
rng = np.random.default_rng(7)
env = lambda n, d: np.exp(-np.arange(n) / SR / d)
tone = lambda f, s: np.sin(2 * np.pi * f * np.arange(int(s * SR)) / SR)
noise = lambda s: rng.uniform(-1, 1, int(s * SR))
hp = lambda x: np.diff(x, prepend=0)
def sweep(a, b, s, d):
    n = int(s * SR); f = b + (a - b) * np.exp(-np.arange(n) / SR / d); return np.sin(2 * np.pi * np.cumsum(f) / SR)
def fx(name):
    if name == "cheer":
        raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(H.parents[1] / "videolab/live/static/cheer_big.mp3"), "-t", "3", "-af", "afade=t=out:st=1.8:d=1.2", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.float32)
    n = lambda s: int(s * SR)
    return {"pop": lambda: sweep(900, 300, .16, .03) * env(n(.16), .05),
            "key": lambda: hp(noise(.03)) * env(n(.03), .006),
            "tick": lambda: tone(1250, .09) * env(n(.09), .02),
            "ding": lambda: (tone(1319, .9) + .5 * tone(1976, .9)) * env(n(.9), .25) * .6,
            "thud": lambda: sweep(170, 50, .3, .05) * env(n(.3), .09),
            "stamp": lambda: sweep(220, 45, .4, .04) * env(n(.4), .1) + .5 * noise(.4) * env(n(.4), .025),
            "whoosh": lambda: hp(noise(.35)) * np.sin(np.linspace(0, np.pi, n(.35))) ** 2}[name]()
def put(buf, t, x, g=1.0):
    i = int(t * SR)
    if 0 <= i < len(buf): x = x[:len(buf) - i]; buf[i:i + len(x)] += g * x
STYLE = {  # bpm, bass notes (one per bar, Hz), chord steps, kick / clap / hat pattern in 16ths
    "race": (128, [55, 65.4, 49, 73.4], [0, 7, 12, 15], "x...x...x...x...", "....x.......x...", "..x...x...x...x."),
    "quiz": (92, [49, 49, 58.3, 46.2], [0, 3, 7, 10], "x.....x...x.....", "....x.......x...", "x.x.x.x.x.x.x.x."),
    "spin": (140, [65.4, 87.3, 98, 87.3], [0, 4, 7, 12], "x...x...x...x...", "....x.......x..x", "x.xxx.xxx.xxx.xx"),
    "xi": (108, [55, 43.7, 65.4, 49], [0, 7, 12, 19], "x..x..x...x.....", "....x.......x...", "x.x.x.x.x.x.x.xx")}
def music(name, secs):
    bpm, bass, steps, K, C, HT = STYLE[name]; b = np.zeros(int(secs * SR)); s16 = 60 / bpm / 4; n = lambda s: int(s * SR)
    kick = sweep(150, 48, .28, .035) * env(n(.28), .1); clap = hp(noise(.16)) * env(n(.16), .04); hat = hp(hp(noise(.05))) * env(n(.05), .012)
    for i in range(int(secs / s16) + 1):
        t, k = i * s16, i % 16; f = bass[(i // 16) % 4]
        if K[k] == "x": put(b, t, kick, .9)
        if C[k] == "x": put(b, t, clap, .5)
        if HT[k] == "x": put(b, t, hat, .13)
        if k % 4 in (0, 3) or k == 6: x = tone(f, s16 * 1.8); put(b, t, np.tanh(2 * x) * env(len(x), .16), .35)
        if k % 2 == 0:
            g = f * 4 * 2 ** (steps[(i // 2) % 4] / 12); x = tone(g, .3) + .35 * tone(2 * g, .3); put(b, t, x * env(len(x), .09), .16)
    return b
def audio(name, scn, T, events, secs):
    v = np.zeros(int(secs * SR)); e = np.zeros_like(v)
    for i, (s, t) in enumerate(zip(scn, T)):
        if s[0]: put(v, t["t0"] + .05, t["wav"])
    for t, nme, g in events: put(e, t, fx(nme), g * .35)
    duck = np.convolve(np.abs(v) > .02, np.ones(SR // 5) / (SR // 5), "same"); m = music(name, secs) * (.26 - .14 * np.clip(duck * 3, 0, 1))
    m[-SR // 2:] *= np.linspace(1, 0, SR // 2)
    x = v * 1.5 + e + m; x = np.tanh(x * .9); out = W / f"{name}.wav"; sf.write(str(out), x.astype(np.float32), SR); return out
def voice(name, i, text):
    f = W / f"{name}-{i}.wav"; POOL.submit(tts, text, "en", CFG, f).result()
    x, sr = sf.read(str(f), dtype="float32"); a = np.where(np.abs(x) > .01)[0]; x = x[max(0, a[0] - 200):a[-1] + 1200]
    return np.interp(np.arange(0, len(x), sr / SR), np.arange(len(x)), x)
mode = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=str(CHROME), args=["--hide-scrollbars"])
    for a in sys.argv[2:]:
        name, _, out = a.partition("=")
        if out and Path(out).exists(): print("exists, skipped:", out); continue
        pg = b.new_page(viewport={"width": 1080, "height": 1920}); pg.on("pageerror", lambda e: print("PAGE ERROR", e))
        js = (H / "common.js").read_text().replace("__DATA__", (H / "players.json").read_text())
        pg.set_content((H / f"{name}.html").read_text().replace('<script src="common.js"></script>', f"<script>{js}</script>"), wait_until="networkidle")
        pg.evaluate("document.fonts.ready"); scn = pg.evaluate("SCN"); T, t0 = [], 0.0
        for i, (say, pad) in enumerate(scn):
            w = voice(name, i, say) if say else np.zeros(0); d = len(w) / SR + pad + (.22 if say else 0); d = round(d * 30) / 30; T.append({"t0": t0, "d": d, "wav": w}); t0 += d
        pg.evaluate("t=>setTimes(t)", [{"t0": t["t0"], "d": t["d"]} for t in T]); total = t0
        if mode == "stills":
            ts = [0.0] + [t["t0"] + t["d"] - .12 for t in T]
            for i, t in enumerate(ts): pg.evaluate(f"drawAt({t})"); pg.screenshot(path=str(W / f"{name}_{i:02d}.png"))
            subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(W / f"{name}_%02d.png"), "-vf", "scale=300:-1,tile=6x2", "-frames:v", "1", str(W / f"sheet_{name}.png")], check=True)
        else:
            wav = audio(name, scn, T, pg.evaluate("sfx()"), total)
            ff = subprocess.Popen([FFMPEG, "-v", "error", "-n", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg", "-i", "-", "-i", str(wav), "-af", "loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", "48000",
                                   "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
            for i in range(round(total * 30)): pg.evaluate(f"drawAt({i / 30})"); ff.stdin.write(pg.screenshot(type="jpeg", quality=92))
            ff.stdin.close(); print("ffmpeg", ff.wait())
        print(name, f"{total:.1f}s", flush=True); pg.close()
    b.close()
