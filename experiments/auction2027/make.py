"""IPL 2027 auction list Short (silent, 1080x1920), drawn from the official list PDF (players.json, made by parse.py).
usage: python make.py stills <dir> | python make.py video <out.mp4>"""
import subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from videolab.cricket_replay import CHROME, FFMPEG
H = Path(__file__).parent
out = Path(sys.argv[2])
if sys.argv[1] == "video" and out.exists():
    sys.exit(f"{out} exists: pick a new name")
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=str(CHROME), args=["--hide-scrollbars"])
    pg = b.new_page(viewport={"width": 1080, "height": 1920})
    pg.on("pageerror", lambda e: print("PAGE ERROR", e))
    pg.set_content((H / "page.html").read_text().replace("__DATA__", (H / "players.json").read_text()), wait_until="networkidle")
    pg.evaluate("document.fonts.ready")
    print("Montserrat:", pg.evaluate("document.fonts.check('900 40px Montserrat') && [...document.fonts].some(f=>f.status==='loaded')"), "| too wide:", pg.evaluate("over()"))
    T = pg.evaluate("total()")
    if sys.argv[1] == "stills":
        out.mkdir(parents=True, exist_ok=True)
        t = 0
        for i, d in enumerate(pg.evaluate("S.map(s=>s[0])")):
            pg.evaluate(f"drawAt({t + d - .4})"); pg.screenshot(path=str(out / f"{i}.png")); t += d
    else:
        ff = subprocess.Popen([FFMPEG, "-v", "error", "-n", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264",
                               "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        for i in range(int(T * 30)):
            pg.evaluate(f"drawAt({i / 30})"); ff.stdin.write(pg.screenshot(type="jpeg", quality=93))
        ff.stdin.close(); print("ffmpeg", ff.wait())
    print(f"{T:.1f}s"); b.close()
