"""Render shortlab.html modes: stills (--stills) or full videos into the experiments folder."""
import json, subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from videolab.cricket_replay import CHROME, FFMPEG
HERE = Path(__file__).resolve().parent
data = json.loads((HERE / sys.argv[1]).read_text())
modes = sys.argv[2].split(",")
stills = "--stills" in sys.argv
outdir = Path(sys.argv[3]) if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else HERE
names = json.loads(sys.argv[4]) if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else {}
with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path=str(CHROME))
    pg = br.new_page(viewport={"width": 1080, "height": 1920})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    pg.route("http://lab.local/**", lambda r: r.fulfill(status=200, body=(HERE / "shortlab.html").read_bytes(), headers={"content-type": "text/html"}))
    pg.add_init_script("window.DATA = " + json.dumps(data) + ";")
    pg.goto("http://lab.local/")
    print("info:", pg.evaluate("info()"))
    for spec in modes:
        m, _, theme = spec.partition("@")
        pg.evaluate(f"setTheme('{theme or 'navy'}')")
        dur = pg.evaluate(f"setMode('{m}')")
        if stills:
            ts = [dur * f for f in (.12, .35, .6, .97)]
            files = []
            for i, t in enumerate(ts):
                pg.evaluate(f"drawAt({t})"); f = HERE / f"still_{m}_{theme}_{i}.jpg"; pg.screenshot(path=str(f), type="jpeg", quality=80); files.append(str(f))
            subprocess.run([FFMPEG, "-v", "error", "-y", *sum([["-i", f] for f in files], []), "-filter_complex",
                            f"{''.join(f'[{i}]scale=360:-1[s{i}];' for i in range(4))}{''.join(f'[s{i}]' for i in range(4))}hstack=4", str(HERE / f"sheet_{m}_{theme}.jpg")])
            print(m, f"{dur/1000:.1f}s", "sheet ready")
            continue
        out = outdir / names.get(spec, f"{m}_{theme}.mp4")
        ff = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg", "-i", "-",
                               "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        n = int(dur / 1000 * 30)
        for i in range(n):
            pg.evaluate(f"drawAt({i * 1000 / 30})")
            ff.stdin.write(pg.screenshot(type="jpeg", quality=90))
        ff.stdin.close(); ff.wait()
        print(m, f"{n/30:.1f}s →", out)
    print("errors:", errs)
    br.close()
