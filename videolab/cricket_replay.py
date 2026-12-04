"""Ground-replay Shorts/Reels: a match's big moments acted out on the stream's field view, upright for phones.

From a Cricbuzz link: Cricinfo's ball-by-ball -> moments (every wicket, every six, the top scorer's knock, the
finish) -> live/static/replay.html captured frame by frame in headless Chrome on a fake clock -> silent 1080x1920
MP4s, plus English titles, descriptions and hashtags for YouTube Shorts and Instagram Reels. No AI and no audio.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import time
from pathlib import Path

FPS = 30
W, H = 1080, 1920
STATIC = Path(__file__).resolve().parent / "live" / "static"
CHROME = Path(__file__).resolve().parent / "remotion" / "node_modules" / ".remotion" / "chrome-headless-shell" / \
    "mac-arm64" / "chrome-headless-shell-mac-arm64" / "chrome-headless-shell"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

# Everything in the page runs on these timers, so time only moves when we say (exact 30 fps frames, any CPU speed).
FAKE_CLOCK = r"""
(() => {
  let now = 0, id = 1, rafs = [];
  const timers = new Map();
  const ch = new MessageChannel(), q = [];
  ch.port1.onmessage = () => { const r = q.shift(); r && r(); };
  const tick = () => new Promise(r => { q.push(r); ch.port2.postMessage(0); });
  performance.now = () => now;
  const D0 = 1767225600000; Date.now = () => D0 + now;
  window.setTimeout = (fn, ms = 0, ...a) => { const i = id++; timers.set(i, {t: now + Math.max(0, +ms || 0), fn, a}); return i; };
  window.setInterval = (fn, ms = 0, ...a) => { const v = Math.max(1, +ms || 0), i = id++; timers.set(i, {t: now + v, fn, a, v}); return i; };
  window.clearTimeout = window.clearInterval = i => timers.delete(i);
  window.requestAnimationFrame = fn => { const i = id++; rafs.push([i, fn]); return i; };
  window.cancelAnimationFrame = i => { rafs = rafs.filter(r => r[0] !== i); };
  let seed = 20261130; Math.random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  window.__advance = async ms => {
    const end = now + ms;
    for (let guard = 0; guard < 5000; guard++) {
      let best = null;
      for (const [i, t] of timers) if (t.t <= end && (!best || t.t < best[1].t)) best = [i, t];
      if (!best) break;
      const [i, t] = best; now = Math.max(now, t.t);
      if (t.v) t.t += t.v; else timers.delete(i);
      try { typeof t.fn === "function" ? t.fn(...t.a) : 0; } catch (e) { console.error(e); }
      await tick();
    }
    now = end;
    const cur = rafs; rafs = [];
    for (const [, fn] of cur) { try { fn(now); } catch (e) { console.error(e); } }
    await tick(); await tick();
  };
})();
"""


# ------------------------------------------------------------------ data: balls -> moments
def _colours():
    from .cricket_thumb import colours
    return colours


def _short_name(code: str, name: str) -> str:
    return (code or name or "").upper()


def display(code: str, name: str) -> str:
    """Scoreboard name: "PAKA" -> "PAK A", "INDW" -> "IND W" (Cricbuzz runs the suffix into the code)."""
    c = (code or "").upper()
    m = re.match(r"^([A-Z]{2,4}?)(A|W|WMN|U19)$", c)
    if m and name and re.search(r"\b(A|Women|U19)\b", name, re.I):
        return f"{m.group(1)} {m.group(2)[:1] if m.group(2) != 'U19' else 'U19'}"
    return c or (name or "").upper()


def _overs(legal: int) -> str:
    return f"{legal // 6}.{legal % 6}"


def _how(details: str) -> str:
    """'out DC Jurel c †Blundell b Jamieson 88 (257m 170b ...' -> 'c Blundell b Jamieson'."""
    m = re.match(r"out\s+(.*?)\s+\d+\s*\(", details or "")
    s = m.group(1) if m else ""
    s = s.replace("†", "").replace("&dagger;", "").replace("&amp;", "&")
    m2 = re.search(r"\b(c\s*&\s*b\s+.*|c\s+.*|b\s+.*|lbw\s+.*|run out.*|st\s+.*|hit wicket.*)$", s)
    return (m2.group(1) if m2 else s).strip()


def _items(url: str, names: list, info: dict, espn, cricbuzz) -> tuple[list, str]:
    """Every ball of the match: Cricinfo first (its text gives shot directions more often); if Cricinfo doesn't have
    the match (small leagues, some domestic games), Cricbuzz's own full ball-by-ball."""
    cb = None
    for attempt in range(4):                              # Cricinfo's search is flaky: try again before giving up
        try:
            found = espn.find_any(*names[:2], start=info.get("start")) if len(names) >= 2 else None
        except Exception:  # noqa: BLE001
            found = None
        if found:
            items = espn.Espn(*found).all_items()
            if items:
                return items, "cricinfo"
        if cb is None:
            cb = cricbuzz.full_items(url)
            if cb:
                return cb, "cricbuzz"
        time.sleep(3 + attempt * 4)
    raise SystemExit("No balls have been bowled in this match yet (or the ball-by-ball isn't up yet). Try again later.")


def max_balls(fmt: str, inns: dict, order: list) -> int:
    """Balls per innings: from the format, or from the first innings when it's a shorter game (e.g. a 10-over league
    listed as T20). 0 for Tests."""
    f = (fmt or "").upper()
    if f == "TEST":
        return 0
    base = 60 if "T10" in f else 300 if f in ("ODI", "LIST A") else 100 if "100" in f or "HUN" in f else 120
    if order:
        first = inns[order[0]]
        if first["wkts"] < 10 and len(order) > 1 and first["legal"] % 6 == 0 and 0 < first["legal"] < base:
            return first["legal"]                         # innings 1 ended on a whole over without being all out
    return base


def match_balls(url: str) -> dict:
    """Every ball of a match with the running score, batter's score and context, from a Cricbuzz link."""
    import html
    from .live import cricbuzz, espn, shots
    snap = cricbuzz.fetch(url)
    info = snap.get("info") or {}
    teams = info.get("teams") or {}
    names = list(teams.values())
    items, source = _items(url, names, info, espn, cricbuzz)
    code_of = {v.lower(): k for k, v in teams.items()}
    balls, inns = [], {}
    for it in items:
        b = espn._ball(it)
        p = b.get("period")
        if not p:
            continue
        tname = ((it.get("team") or {}).get("displayName") or (it.get("team") or {}).get("name") or "")
        tab = ((it.get("team") or {}).get("abbreviation") or "")
        code = code_of.get(tname.lower()) or next((k for k in teams if k.lower() == tab.lower()), None) or tab or tname
        I = inns.setdefault(p, {"bat": code, "runs": 0, "wkts": 0, "legal": 0, "batters": {}, "pair": []})
        ex = b.get("extras") or {}
        before = (f"{I['runs']}/{I['wkts']}", _overs(I["legal"]))
        I["runs"] += (b.get("runs") or 0) + sum(ex.values())
        if not ({"wide", "noball"} & set(ex)):
            I["legal"] += 1
        bt = I["batters"].setdefault(b["batsman"], [0, 0])
        bt[0] += b.get("runs") or 0
        if "wide" not in ex:
            bt[1] += 1
        if b["batsman"] not in I["pair"]:
            I["pair"] = (I["pair"] + [b["batsman"]])[-2:]
        if b.get("is_wicket"):
            I["wkts"] += 1
        text = html.unescape(" ".join(x for x in (b.get("details"), b.get("commentary")) if x))
        balls.append({**b, "inn": p, "bat": code, "before": before, "after": (f"{I['runs']}/{I['wkts']}", _overs(I["legal"])),
                      "bat_score": tuple(bt), "pair": list(I["pair"]), "text": text,
                      "dir": shots.direction(shots.parse(text)), "day": it.get("bbbTimestamp")})
    order = list(inns)
    for b in balls:                                      # the other side, and the chase target for the last innings
        b["bowl"] = next((k for k in teams if k != b["bat"]), "")
    return {"snap": snap, "info": info, "teams": teams, "balls": balls, "innings": inns, "order": order, "source": source,
            "max_balls": max_balls(str(info.get("format") or ""), inns, order)}


def _ctx(m: dict, b: dict, after: bool) -> str:
    inns, order = m["innings"], m["order"]
    fmt = str(m["info"].get("format") or "").upper()
    if fmt != "TEST" and len(order) == 2 and b["inn"] == order[1]:
        target = inns[order[0]]["runs"] + 1
        runs = int((b["after"] if after else b["before"])[0].split("/")[0])
        legal = sum(int(x) * (6 if k == 0 else 1) for k, x in enumerate((b["after"] if after else b["before"])[1].split(".")))
        total = m.get("max_balls") or (120 if "T20" in fmt else 300 if fmt in ("ODI", "LIST A") else None)
        need = target - runs
        if need <= 0:
            return f"{_short_name(b['bat'], '')} WIN"
        return f"Need {need} off {total - legal} balls" if total and total > legal else f"Target {target}"
    if b["inn"] != order[0]:
        return f"Innings {order.index(b['inn']) + 1}"
    return ""


def _moment(m: dict, b: dict, word: str | None = None, colour: str | None = None) -> dict:
    kind = "wicket" if b.get("is_wicket") else "six" if b.get("runs") == 6 else "four" if b.get("runs") == 4 \
        else "extra" if b.get("extras") else "dot" if not b.get("runs") else "runs"
    r, bb = b["bat_score"]
    if kind == "wicket":
        word = word or "OUT!"
        colour = colour or "#ef4444"
        how = _how(b.get("details", ""))
        det = f"{how} · {r} ({bb})" if how else f"{r} ({bb})"
    elif kind == "six":
        word, colour = word or "SIX!", colour or "#a855f7"
        det = f"off {b['bowler']} · now {r} ({bb})"
    elif kind == "four":
        word, colour = word or "FOUR!", colour or "#22c55e"
        det = f"off {b['bowler']} · now {r} ({bb})"
    else:
        word, colour = word or (f"{b.get('runs') or 0} RUN{'S' if (b.get('runs') or 0) != 1 else ''}"), colour or "#fde047"
        det = f"off {b['bowler']} · now {r} ({bb})"
    striker = b["batsman"]
    non = next((x for x in b["pair"] if x != striker), "")
    return {"kind": kind, "bat": b["bat"], "bowl": b["bowl"], "before": b["before"][0], "after": b["after"][0],
            "over_before": b["before"][1], "over_after": b["after"][1], "over_label": f"{b['ball_number']:.1f}",
            "ctx_before": _ctx(m, b, False), "ctx_after": _ctx(m, b, True),
            "matchup": f"{b['bowler'].split()[-1]} to {striker.split()[-1]}", "lead": "",
            "word": word, "colour": colour, "who": striker, "det": det,
            "ball": {k: b.get(k) for k in ("ball_number", "batsman", "bowler", "runs", "extras", "is_wicket", "display", "details")},
            "dir": b.get("dir"),
            "state": {"batsmen": [{"name": striker, "is_striker": True}] + ([{"name": non}] if non else []), "bowler": {"name": b["bowler"]}}}


def plans(m: dict, scope: str = "match", count: int = 3) -> list[dict]:
    """Up to `count` Shorts, each a list of moments with a headline. Picks what makes a good Short from this match."""
    balls = m["balls"]
    if scope == "day":
        days = sorted({time.strftime("%Y-%m-%d", time.localtime(int(b["day"]) / 1000)) for b in balls if b.get("day")})
        if days:
            balls = [b for b in balls if b.get("day") and time.strftime("%Y-%m-%d", time.localtime(int(b["day"]) / 1000)) == days[-1]]
    out = []
    # 1) the wickets of the deciding stretch (last innings played, or the day): up to 7, the latest ones
    last_inn = balls[-1]["inn"] if balls else None
    wk = [b for b in balls if b.get("is_wicket") and (scope == "day" or b["inn"] == last_inn)]
    if len(wk) >= 3:
        pick = wk[-7:]
        out.append({"headline": f"{'THE LAST ' + str(len(pick)) if len(wk) > 7 else 'EVERY'} WICKET{'S' if len(pick) > 1 else ''}",
                    "kind": "wickets", "moments": [_moment(m, b) for b in pick]})
    # 2) every six (up to 7: the biggest names first if more)
    sx = [b for b in balls if b.get("runs") == 6 and not b.get("extras")]
    if len(sx) >= 3:
        pick = sx[:7] if len(sx) <= 7 else sorted(sx, key=lambda b: -b["bat_score"][0])[:7]
        pick.sort(key=lambda b: (b["inn"], b["ball_number"]))
        out.append({"headline": f"{'EVERY' if len(sx) <= 7 else 'TOP'} SIX{'ES' if len(pick) > 1 else ''}", "kind": "sixes",
                    "moments": [_moment(m, b) for b in pick]})
    # 3) the top scorer's knock: boundaries, the milestone ball, and how it ended
    tot = {}
    for b in balls:
        tot[(b["inn"], b["batsman"])] = b["bat_score"][0]
    if tot:
        (inn, star), runs = max(tot.items(), key=lambda kv: kv[1])
        mine = [b for b in balls if b["inn"] == inn and b["batsman"] == star]
        pts = []
        for b in mine:
            r = b["bat_score"][0]
            prev = r - (b.get("runs") or 0)
            mark = next((x for x in (50, 100, 150, 200) if prev < x <= r), None)
            if mark:
                pts.append((b, "FIFTY!" if mark == 50 else f"{mark}!", "#fde047"))
            elif b.get("is_wicket"):
                pts.append((b, None, None))
            elif b.get("runs") == 6:
                pts.append((b, None, None))
        fours = [b for b in mine if b.get("runs") == 4 and not b.get("extras")]
        for b in fours[:: max(1, len(fours) // 3)][:3]:
            pts.append((b, None, None))
        pts.sort(key=lambda x: x[0]["ball_number"])
        if runs >= 40 and len(pts) >= 3:
            pts = pts[:7] if len(pts) <= 7 else [p for p in pts if p[1] or p[0].get("is_wicket") or p[0].get("runs") == 6][:5] + pts[-2:]
            pts = sorted({id(p[0]): p for p in pts}.values(), key=lambda x: x[0]["ball_number"])[:7]
            out.append({"headline": f"{star.split()[-1].upper()}'S {runs}", "kind": "knock", "star": star, "runs": runs,
                        "moments": [_moment(m, b, w, c) for b, w, c in pts]})
    # 4) the finish: the last 5 big balls of the match (wickets and boundaries) and the final ball
    big = [b for b in balls if b.get("is_wicket") or b.get("runs") in (4, 6)]
    fin = big[-5:]
    if balls and balls[-1] not in fin:
        fin = fin[-4:] + [balls[-1]]
    if len(fin) >= 3:
        out.append({"headline": "THE FINISH", "kind": "finish", "moments": [_moment(m, b) for b in fin]})
    close = re.search(r"by (1|2) wkts?|by ([1-9]|1\d) runs?|super over|tied", m["snap"].get("status") or "", re.I)
    if close:
        out.sort(key=lambda p: {"finish": 0, "wickets": 1, "knock": 2, "sixes": 3}[p["kind"]])
    for p in out:                                    # each moment: ~2.8 s of ball, 2.2 s hold, 0.6 s card in/out
        p["est_ms"] = 2600 + len(p["moments"]) * 5900 + 3200
    return out[:count]


# ------------------------------------------------------------------ text for YouTube / Instagram
def texts(m: dict, plan: dict) -> dict:
    info, teams = m["info"], m["teams"]
    codes = list(teams)
    a, b = (codes + ["", ""])[:2]
    vs = f"{display(a, teams.get(a, ''))} vs {display(b, teams.get(b, ''))}"
    ev = " ".join(x for x in (info.get("desc"), info.get("series")) if x)
    status = m["snap"].get("status") or ""
    kind = plan["kind"]
    title = {"wickets": f"{plan['headline'].title()}: {vs} {info.get('desc') or ''}",
             "sixes": f"{plan['headline'].title()}: {vs} {info.get('desc') or ''}",
             "knock": f"{plan.get('star', '')} {plan.get('runs', '')}: every big moment | {vs}",
             "finish": f"The finish: {vs} {info.get('desc') or ''}"}.get(kind, f"{plan['headline']}: {vs}")
    title = re.sub(r"\s+", " ", title).strip()[:90]
    desc = f"{plan['headline'].title()} from {teams.get(a, a)} vs {teams.get(b, b)}, {ev}.\n{status}\n\nReplayed ball by ball on the RZOO LIVE field view."
    words = [a, b, f"{a}vs{b}", "cricket", "crickethighlights", "cricketshorts"]
    if plan.get("star"):
        words.append(plan["star"].replace(" ", ""))
    words += [re.sub(r"\W", "", w) for w in (info.get("series") or "").split()[:3] if len(w) > 2]
    tags = list(dict.fromkeys("#" + re.sub(r"[^\w]", "", w) for w in words if re.sub(r"[^\w]", "", w)))
    yt = tags[:8] + ["#shorts"]
    ig = tags + ["#reels", "#cricketreels", "#cricketlovers", "#instacricket", "#cricketfans"]
    return {"title": title, "description": desc, "yt_tags": yt, "ig_tags": ig[:30]}


# ------------------------------------------------------------------ render
def render(spec: dict, out: Path, log=print, max_seconds: float = 75) -> float:
    """Capture replay.html for `spec` frame by frame into a silent MP4. Returns seconds."""
    from playwright.sync_api import sync_playwright
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".rendering.mp4")
    ff = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
                           "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
    frames = 0
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=str(CHROME) if CHROME.exists() else None, args=["--hide-scrollbars"])
        page = br.new_page(viewport={"width": W, "height": H})

        def serve(route):
            name = route.request.url.split("/static/", 1)[1].split("?")[0]
            f = (STATIC / name).resolve()
            if STATIC not in f.parents or not f.is_file():
                return route.fulfill(status=404, body="")
            ct = "text/html" if f.suffix == ".html" else "application/javascript" if f.suffix == ".js" else "text/plain"
            route.fulfill(status=200, body=f.read_bytes(), headers={"content-type": ct})
        page.route("http://replay.local/static/**", serve)
        page.add_init_script(FAKE_CLOCK)
        page.goto("http://replay.local/static/replay.html", wait_until="load")
        try:
            page.evaluate("document.fonts.ready.then(() => 1)")
        except Exception:  # noqa: BLE001
            pass
        page.evaluate("spec => { window.runReplay(spec); }", spec)
        step = 1000 / FPS
        limit = int(max_seconds * FPS)
        try:
            while frames < limit:
                page.evaluate(f"window.__advance({step})")
                ff.stdin.write(page.screenshot(type="jpeg", quality=92))
                frames += 1
                if frames % 30 == 0 and page.evaluate("window.__done === true"):
                    for _ in range(int(FPS * 0.3)):          # a short still tail
                        page.evaluate(f"window.__advance({step})")
                        ff.stdin.write(page.screenshot(type="jpeg", quality=92))
                        frames += 1
                    break
        finally:
            br.close()
            ff.stdin.close()
            ff.wait()
    if ff.returncode != 0:
        raise SystemExit("ffmpeg couldn't encode the replay")
    tmp.replace(out)
    return frames / FPS


# ------------------------------------------------------------------ the recap's top-down field (Remotion "CricketMoments")
_POS = {"keeper": (500, 668), "first slip": (538, 662), "second slip": (570, 653), "third slip": (601, 641),
        "gully": (652, 612), "point": (785, 560), "cover": (760, 395), "mid-off": (590, 245), "mid-on": (410, 245),
        "midwicket": (240, 420), "square leg": (215, 590), "fine leg": (330, 875), "third man": (700, 885)}
_FIXED = {"keeper": "keeper", "slip1": "first slip", "slip2": "second slip", "gully": "gully"}
HIT = 45


def _done(kind: str, how: str | None) -> int:
    return {"six": HIT + 34, "four": HIT + 30, "runs": HIT + 26}.get(kind) or \
        (HIT + 8 if how == "bowled" else HIT + 4 if how == "lbw" else HIT + 20)


def _dismissal(details: str) -> str | None:
    d = re.sub(r"^out\s+", "", details or "")
    h = _how(details or "")
    if re.match(r"c\s*&\s*b\b", h):
        return "caught and bowled"
    if h.startswith("c "):
        return "caught"
    if h.startswith("lbw"):
        return "lbw"
    if h.startswith("st "):
        return "stumped"
    if "run out" in h or "run out" in d[:80]:
        return "run out"
    if h.startswith("b "):
        return "bowled"
    return "caught" if " c " in f" {d[:80]} " else None


def _catch_pos(details: str, d: dict | None) -> str | None:
    if re.search(r"\bc\s+(?:†|&dagger;)", details or ""):
        return "keeper"
    d = d or {}
    if d.get("pos") in _FIXED:
        return _FIXED[d["pos"]]
    a = d.get("angle")
    if a is None:
        return None
    sx, sy = 507, 583
    dx, dy = -math.cos(a), -math.sin(a)
    r = 330 if d.get("deep") else 220
    x, y = sx + dx * r, sy + dy * r
    return min(_POS, key=lambda k: (_POS[k][0] - x) ** 2 + (_POS[k][1] - y) ** 2)


def moments_props(spec: dict) -> dict:
    """replay spec -> CricketMoments props (frame timeline)."""
    intro = 75
    t = intro
    ms = []
    for m in spec["moments"]:
        b = m["ball"]
        how = _dismissal(b.get("details") or "") if m["kind"] == "wicket" else None
        kind = m["kind"] if m["kind"] in ("wicket", "six", "four") else "runs"
        dur = _done(kind, how) + 85
        d = m.get("dir") or {}
        ms.append({"kind": kind, "how": how, "position": _catch_pos(b.get("details") or "", d) if how in ("caught", "run out") else None,
                   "angle": d.get("angle"), "word": m["word"], "colour": m["colour"], "who": m["who"], "det": m["det"],
                   "over": m["over_label"], "matchup": m["matchup"], "bat": m["bat"], "bowl": m["bowl"],
                   "before": m["before"], "after": m["after"], "overBefore": m["over_before"], "overAfter": m["over_after"],
                   "ctxBefore": m.get("ctx_before"), "ctxAfter": m.get("ctx_after"), "from": t, "duration": dur})
        t += dur
    outro = 110
    teams = {k: {"short": v["short"], "name": v["name"], "color": v["c1"], "accent": v["c2"]} for k, v in spec["teams"].items()}
    return {"durationInFrames": t + outro, "teams": teams, "headline": spec["headline"], "event": spec.get("event") or "",
            "channel": spec.get("channel") or "RZOO LIVE", "handle": spec.get("handle") or "",
            "intro": {**spec["intro"], "duration": intro}, "outro": {**spec["outro"], "from": t}, "moments": ms,
            "vertical": True}


def render_field(spec: dict, out: Path, log=print) -> float:
    """Render a replay spec on the recap's top-down field (Remotion). Returns seconds."""
    from .story import render_video
    props = moments_props(spec)
    out = out.resolve()
    work = out.parent.parent / ".work"
    (work / "public").mkdir(parents=True, exist_ok=True)
    render_video(props, out, work, {"story": {"resolution": "1080"}}, re.sub(r"[^\w-]+", "-", out.stem), log,
                 comp="CricketMoments", scale4k=False)
    return props["durationInFrames"] / FPS


def make_replay_shorts(url: str, out_dir: Path, *, scope: str = "match", count: int = 3, channel: str = "RZOO LIVE",
                       handle: str = "@rzoogaming", style: str = "field", log=print) -> Path:
    """Ground-replay Shorts for a match into out_dir/shorts (+ posting.txt for YouTube, reels.txt for Instagram)."""
    from .story import slug
    t0 = time.time()
    log("▶ reading the match ball by ball from Cricinfo…")
    m = match_balls(url)
    teams, info = m["teams"], m["info"]
    colours = _colours()
    tdef = {}
    for code, name in teams.items():
        c1, c2 = colours(code)
        tdef[code] = {"short": display(code, name), "name": name, "c1": c1, "c2": c2}
    ps = plans(m, scope, count)
    if not ps:
        raise SystemExit("Not enough big moments in this match for a Short yet.")
    log(f"  {len(m['balls'])} balls → {len(ps)} Shorts: " + ", ".join(p["headline"] for p in ps))
    # never replace videos the user may still be choosing between: a folder that has videos gets a new version beside it
    base, n = out_dir, 2
    while any((out_dir / "shorts").glob("*.mp4")):
        out_dir = base.with_name(f"{base.name}-v{n}")
        n += 1
    sd = out_dir / "shorts"
    sd.mkdir(parents=True, exist_ok=True)
    if out_dir != base:
        log(f"  {base.name} already has videos, keeping them; this version goes to {out_dir.name}")
    codes = list(teams)
    status = m["snap"].get("status") or ""
    post, reels = [], []
    for k, p in enumerate(ps, 1):
        spec = {"channel": channel, "handle": handle, "headline": p["headline"],
                "event": " · ".join(x for x in (info.get("desc"), info.get("series")) if x),
                "teams": tdef, "moments": p["moments"], "est_ms": p["est_ms"],
                "intro": {"a": teams[codes[0]].upper() if codes else "", "b": teams[codes[1]].upper() if len(codes) > 1 else "",
                          "ev": info.get("desc") or info.get("series") or ""},
                "outro": {"result": status[:60] or "What a game!", "ask": "Which moment was the best? Comment below 👇"
                          if p["kind"] != "knock" else f"Rate {p.get('star', '').split()[-1]}'s knock out of 10 👇"}}
        t = texts(m, p)
        f = sd / f"{k:02d}_{slug(p['headline'], 30)}.mp4"
        log(f"  short {k}/{len(ps)}: {p['headline']} ({len(p['moments'])} moments), capturing…")
        secs = render_field(spec, f, log) if style == "field" else render(spec, f, log)
        log(f"    {f.name}: {secs:.1f}s")
        post.append(f"{f.name}\nTITLE: {t['title']}\n{t['description']}\n{' '.join(t['yt_tags'])}\n")
        reels.append(f"{f.name}\n{t['title']}\n\n{t['description']}\n\n{' '.join(t['ig_tags'])}\n")
    (sd / "posting.txt").write_text("\n".join(post), encoding="utf-8")
    (sd / "reels.txt").write_text("\n".join(reels), encoding="utf-8")
    (out_dir / "match.json").write_text(json.dumps({"title": m["snap"].get("match_title") or " vs ".join(teams.values()),
                                                    "style": "ground replay", "url": url}, ensure_ascii=False), encoding="utf-8")
    log(f"✔ done in {time.time() - t0:.0f}s → {out_dir}")
    return out_dir
