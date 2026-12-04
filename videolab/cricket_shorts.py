"""Match Shorts (cricket): vertical Shorts and Reels drawn from ball-by-ball data. No footage is used and the videos are silent.

Formats (the page videolab/live/static/shortlab.html draws them):
  wagon  every run of the top knock, on the field view
  quiz   out, four or six? three real balls with a 3-2-1 freeze, then the reveal
  worm   the chase in 20 seconds (run lines against the target)
  over   the over that won it (runs per over, the biggest over and its balls)
  knocks the best 2-3 innings of the match, each shot by shot on the field view, then "who played the best knock?"
  spells the best 2-3 bowling spells, over by over with every wicket, then "who bowled the best spell?"
  moments the top 5 moments (#5 -> #1): wickets, sixes, milestones, the winning runs
Looks: navy, neon, paper (newspaper), team (the batting team's colours), electric.

Each Short is captured frame by frame (30 fps) and piped into ffmpeg, so the result is the same on any machine speed.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

from .cricket_replay import CHROME, FFMPEG, STATIC, display, match_balls

FORMATS = {
    "wagon": "Every run of the top knock",
    "quiz": "Quiz: out, four or six?",
    "worm": "The chase in 20 seconds",
    "over": "The over that won it",
    "knocks": "Top knocks",
    "spells": "Top spells",
    "moments": "Top moments",
}
LOOKS = {"navy": "Navy", "neon": "Night neon", "paper": "Newspaper", "team": "Team colours", "electric": "Electric"}
_KEEP = ("inn", "bat", "bowl", "ball_number", "batsman", "bowler", "runs", "extras", "is_wicket", "details",
         "before", "after", "bat_score", "dir")


def _latest_day(balls: list[dict]) -> list[dict]:
    days = sorted({time.strftime("%Y-%m-%d", time.localtime(int(b["day"]) / 1000)) for b in balls if b.get("day")})
    if not days:
        return balls
    return [b for b in balls if b.get("day") and time.strftime("%Y-%m-%d", time.localtime(int(b["day"]) / 1000)) == days[-1]]


def page_data(m: dict, scope: str = "match", channel: str = "RZOO LIVE", handle: str = "") -> dict:
    """match_balls() -> the small JSON the page draws from."""
    from .cricket_thumb import colours
    teams = {}
    for code, name in m["teams"].items():
        c1, c2 = colours(code)
        teams[code] = {"short": display(code, name), "name": name, "c1": c1, "c2": c2}
    balls = _latest_day(m["balls"]) if scope == "day" else m["balls"]
    info = m["info"]
    return {"teams": teams, "order": m["order"], "status": m["snap"].get("status") or "",
            "desc": info.get("desc") or "", "series": info.get("series") or "", "format": str(info.get("format") or ""),
            "channel": channel, "handle": handle, "maxb": m.get("max_balls") or 0,
            "balls": [{k: (list(b[k]) if isinstance(b.get(k), tuple) else _clean(b.get(k)) if k == "details" else b.get(k)) for k in _KEEP}
                      for b in balls]}


def _clean(s):
    """Cricinfo text has HTML entities and a dagger before the keeper's name."""
    import html
    return html.unescape(s or "").replace("†", "").replace("  ", " ")


def available(d: dict) -> dict[str, str | None]:
    """For each format: None if it can be made from this match, else why not (shown in the job log)."""
    balls, order = d["balls"], d["order"]
    tot: dict = {}
    legal: dict = {}
    for b in balls:
        tot[(b["inn"], b["batsman"])] = (b.get("bat_score") or [0])[0]
        ex = b.get("extras") or {}
        if not ex.get("wide") and not ex.get("noball"):
            legal[(b["inn"], b["bowler"])] = legal.get((b["inn"], b["bowler"]), 0) + 1
    kmin = 15 if 0 < (d.get("maxb") or 0) < 100 else 25         # shorter games (10 overs or less) have smaller scores
    big_moments = sum(1 for b in balls if b.get("is_wicket") or b.get("runs") == 6)
    top = max(tot.values(), default=0)
    inn2 = [b for b in balls if len(order) > 1 and b["inn"] == order[1]]
    chase = d["format"].upper() != "TEST" and len(order) == 2 and len(inn2) >= 30
    quizable = chase and sum(1 for b in inn2[-60:] if b.get("is_wicket") or b.get("runs") in (4, 6)) >= 2
    return {"wagon": None if top >= 20 else "no innings of 20 or more yet",
            "quiz": None if quizable else "needs a limited-overs chase with wickets and boundaries",
            "worm": None if chase else "needs a limited-overs chase",
            "over": None if chase else "needs a limited-overs chase",
            "knocks": None if sum(1 for v in tot.values() if v >= kmin) >= 2 else f"needs two innings of {kmin} or more",
            "spells": None if sum(1 for v in legal.values() if v >= 12) >= 2 else "needs two bowlers with 2+ overs",
            "moments": None if big_moments >= 5 else "needs 5 wickets or sixes"}


def _texts(d: dict, mode: str, info: dict) -> dict:
    t = d["teams"]
    codes = list(t)
    vs = " vs ".join(t[c]["short"] for c in codes[:2])
    ev = " ".join(x for x in (d["desc"], d["series"]) if x)
    star, runs, faced = (info.get("knock") or ["", 0, 0])[:3]
    big = info.get("big") or [0, 0, ""]
    kn = info.get("knocks") or []
    sp = info.get("spells") or []
    kn_t = ", ".join(f"{k[0]} {k[1]}" for k in kn[:2])
    sp_t = ", ".join(f"{s[0]} {s[1]}/{s[2]}" for s in sp[:2])
    title = {"wagon": f"Every run of {star}'s {runs} ({faced}) | {vs} {d['desc']}",
             "quiz": f"Out, four or six? Guess the ball | {vs} {d['desc']}",
             "worm": f"The chase in 20 seconds | {vs} {d['desc']}",
             "over": f"The over that won it? Over {big[0]}, {big[1]} runs off {big[2]} | {vs}",
             "knocks": f"Top knocks: {kn_t} | {vs} {d['desc']}",
             "spells": f"Top spells: {sp_t} | {vs} {d['desc']}",
             "moments": f"Top {len(info.get('moments') or [])} moments | {vs} {d['desc']}"}[mode]
    title = re.sub(r"\s+", " ", title).strip()[:95]
    ask = {"wagon": "Which shot was the best? Comment below.", "quiz": "How many did you get right? Comment your score.",
           "worm": "Where did the chase turn? Comment below.", "over": "Was this the turning point? Comment below.",
           "knocks": "Who played the best knock? Comment 1, 2 or 3.", "spells": "Who bowled the best spell? Comment 1, 2 or 3.",
           "moments": "Which moment was the biggest? Comment below."}[mode]
    desc = f"{FORMATS[mode]}: {t[codes[0]]['name']} vs {t[codes[1]]['name'] if len(codes) > 1 else ''}, {ev}.\n{d['status']}\n\n{ask}\nDrawn ball by ball from the match data on the {d['channel']} field view."
    words = codes[:2] + [f"{codes[0]}vs{codes[1]}" if len(codes) > 1 else "", "cricket", "cricketshorts", "crickethighlights"]
    if mode == "wagon" and star:
        words.append(star.replace(" ", ""))
    if mode in ("knocks", "spells"):
        words += [x[0].replace(" ", "") for x in (kn if mode == "knocks" else sp)[:2]]
    words += [re.sub(r"\W", "", w) for w in d["series"].split()[:3] if len(w) > 2]
    tags = list(dict.fromkeys("#" + re.sub(r"[^\w]", "", w) for w in words if re.sub(r"[^\w]", "", w)))
    return {"title": title, "description": desc, "yt": tags[:8] + ["#shorts"],
            "ig": (tags + ["#reels", "#cricketreels", "#cricketlovers", "#instacricket", "#cricketfans"])[:30]}


def render(d: dict, jobs: list[tuple[str, str, Path]], log=print) -> dict:
    """Render [(mode, look, out.mp4), ...] from one page load. Returns the page's info() (knock, quiz, big over)."""
    from playwright.sync_api import sync_playwright
    page_html = (STATIC / "shortlab.html").read_bytes()
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=str(CHROME) if CHROME.exists() else None, args=["--hide-scrollbars"])
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        errs: list[str] = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route("http://shorts.local/**", lambda r: r.fulfill(status=200, body=page_html, headers={"content-type": "text/html"}))
        pg.add_init_script("window.DATA = " + json.dumps(d, ensure_ascii=False) + ";")
        pg.goto("http://shorts.local/")
        info = pg.evaluate("info()")
        try:
            for mode, look, out in jobs:
                pg.evaluate(f"setTheme({json.dumps(look)})")
                dur = pg.evaluate(f"setMode({json.dumps(mode)})")
                out.parent.mkdir(parents=True, exist_ok=True)
                tmp = out.with_suffix(".rendering.mp4")
                ff = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg", "-i", "-",
                                       "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                                       "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
                n = int(dur / 1000 * 30)
                try:
                    for i in range(n):
                        pg.evaluate(f"drawAt({i * 1000 / 30})")
                        ff.stdin.write(pg.screenshot(type="jpeg", quality=90))
                finally:
                    ff.stdin.close()
                    ff.wait()
                if ff.returncode != 0 or errs:
                    raise SystemExit(f"Couldn't render {FORMATS[mode]}: {errs[-1] if errs else 'ffmpeg failed'}")
                tmp.replace(out)
                log(f"    {out.name}: {n / 30:.0f}s")
        finally:
            br.close()
    return info


def add_shorts(url: str, out_dir: Path, formats: list[str], look: str, *, scope: str = "match", channel: str = "RZOO LIVE",
               handle: str = "", m: dict | None = None, d: dict | None = None, log=print) -> list[str]:
    """Render the chosen formats into out_dir/shorts and append their YouTube (posting.txt) and Instagram (reels.txt)
    text. Returns the formats made. Earlier files in the folder are kept; numbering continues after them."""
    from .story import slug
    look = look if look in LOOKS else "navy"
    if d is None:                                   # d is given for a match from history
        m = m or match_balls(url)
        d = page_data(m, scope, channel, handle)
    why = available(d)
    todo = [f for f in formats if f in FORMATS and not why[f]]
    for f in formats:
        if f in FORMATS and why[f]:
            log(f"  skipped {FORMATS[f]}: {why[f]}")
    if not todo:
        return []
    sd = out_dir / "shorts"
    sd.mkdir(parents=True, exist_ok=True)
    k = len(list(sd.glob("*.mp4")))
    jobs = []
    for f in todo:
        k += 1
        jobs.append((f, look, sd / f"{k:02d}_{slug(FORMATS[f], 30)}-{look}.mp4"))
    log(f"  {LOOKS[look]} look: " + ", ".join(FORMATS[f] for f in todo))
    info = render(d, jobs, log)
    post, reels = [], []
    for f, _, out in jobs:
        t = _texts(d, f, info)
        post.append(f"{out.name}\nTITLE: {t['title']}\n{t['description']}\n{' '.join(t['yt'])}\n")
        reels.append(f"{out.name}\n{t['title']}\n\n{t['description']}\n\n{' '.join(t['ig'])}\n")
    for name, blocks in (("posting.txt", post), ("reels.txt", reels)):
        p = sd / name
        old = p.read_text(encoding="utf-8").rstrip("\n") + "\n\n" if p.exists() and p.read_text(encoding="utf-8").strip() else ""
        p.write_text(old + "\n".join(blocks), encoding="utf-8")
    return todo


def make(url: str, out_dir: Path, formats: list[str], look: str, *, scope: str = "match", channel: str = "RZOO LIVE",
         handle: str = "", log=print) -> Path:
    """A new folder (a -vN version beside any folder that already has videos) with the chosen Shorts."""
    t0 = time.time()
    log("▶ reading the match ball by ball from Cricinfo…")
    m = match_balls(url)
    base, n = out_dir, 2
    while any((out_dir / "shorts").glob("*.mp4")):
        out_dir = base.with_name(f"{base.name}-v{n}")
        n += 1
    made = add_shorts(url, out_dir, formats, look, scope=scope, channel=channel, handle=handle, m=m, log=log)
    if not made:
        raise SystemExit("None of the chosen formats can be made from this match yet (see above).")
    (out_dir / "match.json").write_text(json.dumps({"title": m["snap"].get("match_title") or " vs ".join(m["teams"].values()),
                                                    "style": f"match shorts ({look})", "url": url}, ensure_ascii=False), encoding="utf-8")
    log(f"✔ done in {time.time() - t0:.0f}s → {out_dir}")
    return out_dir
