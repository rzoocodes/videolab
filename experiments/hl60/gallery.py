"""Experiment (2026-12-03): the 5 moments the user liked in the NZ vs IND Day 3 recap (0:38, 1:00, 1:35, 2:00, 2:28),
made as templates from PUN vs MUM. One render, then cut into one clip per template."""
import json
import re
import subprocess
import sys
from pathlib import Path

H = Path(__file__).parent
exec((H / "builder_short.py").read_text().split("tb1, tb2, tw1")[0])  # data + helpers (wkt, marks, bowl_rows, nm)

from videolab.cricket_replay import FFMPEG  # noqa: E402


def detail(inn, bat):
    b = next(r for r in raw if int(r["inn"]) == inn and r["batsman"] == bat and r["is_wicket"])
    t = re.sub(r"^.*?\bout\b[^,]*,\s*", "", b.get("text_full") or "", flags=re.I)
    t = re.split(r"[.!]", t)[0].strip()
    return (t[:1].upper() + t[1:])[:60] if t else None


def w(inn, bat, position=None):
    x = wkt(inn, lambda b: b["bat"] == bat)
    if position:
        x["position"] = position
    m = re.match(r"c\s+(.+?)\s+b\s", x["detail"] or "")
    if m and x["how"] == "caught":
        x["fielder"] = m.group(1).strip()
    d = detail(inn, bat)
    if d and len(d) > 46:
        d = d[:46].rsplit(" ", 1)[0]
    x["detail"] = d or x["detail"]
    return x


ph1 = D["phase"]["1"]
r = lambda s: int(s.split("/")[0])
sc = [
    ("wicket - bowled (like 0:38)", 4.6, {"type": "wicket", "kicker": "WICKET", "wicket": w(2, "Sarfaraz Khan")}),
    ("bowling card (like 1:00)", 4.2, {"type": "bowling", "kicker": f"{t2} CHASE · PUNJAB'S BOWLERS", "headline": "Punjab's bowlers", "bowling": {"team": t1, "rows": bowl_rows(2, "Umesh Yadav")}}),
    ("wicket - caught (like 1:35)", 4.6, {"type": "wicket", "kicker": "WICKET", "wicket": {**w(2, "Shivam Dube", "mid-on"), "detail": "Holed out to Dhir at long-on"}}),
    ("innings rail (like 2:00)", 4.6, {"type": "progress", "kicker": "PUNJAB INNINGS · DEATH OVERS", "headline": f"{ph1['mid']} → 326/7",
                                       "progress": {"team": t1, "startScore": r(ph1["mid"]), "startWkts": int(ph1["mid"].split("/")[1]),
                                                    "endScore": 326, "marks": marks(1, r(ph1["mid"]), 999)}}),
    ("wicket - edged to the keeper (like 2:28)", 4.6, {"type": "wicket", "kicker": "WICKET", "wicket": w(2, "Angkrish Raghuvanshi", "keeper")}),
]
t, scenes, cuts = 0, [], []
for name, secs, s in sc:
    d = int(secs * FPS)
    scenes.append({**s, "from": t, "duration": d})
    cuts.append((name, t / FPS, secs))
    t += d
props = {"lang": "en", "vertical": True, "durationInFrames": t + int(0.3 * FPS), "header": "PUN vs MUM · SMAT 2026",
         "handle": None, "accent": "#facc15", "teams": T, "look": "navy", "scenes": scenes, "narration": [], "sfx": [],
         "music": None, "captions": [], "showCaptions": False}
print(json.dumps([s.get("wicket") for s in scenes if s["type"] == "wicket"], indent=1))
if "--dry" in sys.argv:
    sys.exit()
cfg = load_config(projects.PROJECTS / "cricket" / "config.yaml")
work = H / "work"
(work / "public").mkdir(parents=True, exist_ok=True)
allv = H / "gallery_all.mp4"
render_video(props, allv, work, _voice_cfg(cfg), "gallery", print, comp="Cricket", scale4k=False)
out = Path(sys.argv[1])
for name, start, secs in cuts:
    f = out / f"template - {name} (PUN vs MUM).mp4"
    if f.exists():
        continue
    subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(allv), "-t", f"{secs:.3f}", "-c:v", "libx264",
                    "-crf", "18", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(f)], check=True)
    print("  ", f.name)
