"""Record page.html in real time with the CDP screencast -> mp4 (experiment)."""
import base64
import json
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from videolab.cricket_replay import CHROME, FFMPEG

H = Path(__file__).parent
out = Path(sys.argv[1])
fr = H / "frames"
fr.mkdir(exist_ok=True)
for f in fr.glob("*.jpg"):
    f.unlink()
page = (H / "page.html").read_text().replace("__DATA__", (H / "data.json").read_text())
fv = (H / "fieldview.js").read_text()
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=str(CHROME), args=["--hide-scrollbars"])
    pg = b.new_page(viewport={"width": 1080, "height": 1920})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("http://hl60.local/", lambda r: r.fulfill(status=200, body=page, headers={"content-type": "text/html"}))
    pg.route("http://hl60.local/fieldview.js", lambda r: r.fulfill(status=200, body=fv, headers={"content-type": "application/javascript"}))
    pg.goto("http://hl60.local/")
    pg.wait_for_timeout(2500)  # fonts, crowd
    cdp = pg.context.new_cdp_session(pg)
    frames = []

    def on(ev):
        frames.append((ev["metadata"]["timestamp"], ev["data"]))
        cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
    cdp.on("Page.screencastFrame", on)
    cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 88, "maxWidth": 1080, "maxHeight": 1920, "everyNthFrame": 1})
    total = pg.evaluate("go()")
    pg.wait_for_timeout(total + 600)
    cdp.send("Page.stopScreencast")
    b.close()
t0 = frames[0][0]
lines = []
for i, (ts, data) in enumerate(frames):
    (fr / f"{i:05d}.jpg").write_bytes(base64.b64decode(data))
for i, (ts, _) in enumerate(frames):
    nxt = frames[i + 1][0] if i + 1 < len(frames) else ts + 0.1
    lines.append(f"file '{fr / f'{i:05d}.jpg'}'\nduration {max(0.001, nxt - ts):.4f}")
lines.append(f"file '{fr / f'{len(frames) - 1:05d}.jpg'}'")
(fr / "list.txt").write_text("\n".join(lines))
subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(fr / "list.txt"), "-vf", "fps=30,scale=1080:1920",
                "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)
dur = frames[-1][0] - t0
print(f"{len(frames)} frames over {dur:.1f}s = {len(frames) / dur:.1f} fps captured; errors: {errs[:3]}")
