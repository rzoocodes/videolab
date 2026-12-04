"""Re-air the parts of a streamed match the recording missed (the stream started late, OBS stopped for a while), so
the highlights run end to end (2026-12-03).

The missing balls (Cricinfo's ball-by-ball via cricket_replay.match_balls) are fed one by one to the real live engine
and stream page on a spare port (8031, never the stream's 8020), with the usual commentators and voices. Headless
Chrome records the page, picture and sound, into a file named like an OBS recording, and the engine writes its own
moments.json, so the highlights cutter treats it exactly like a stretch of the stream.

    python -m videolab.cricket_reair serve <work dir>     (the server half; started by reair())
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

PORT = 8031
FPS = 30
LEAD = 14.0      # seconds before the first ball: the page settles, the welcome line plays
TAIL = 45.0      # after the last ball: its call, the replay, the cards


# ---------------------------------------------------------------- which balls the stream recordings miss
def missing(balls: list[dict], recs: list[dict], seen: dict, lag: float | None = None) -> tuple[list[tuple[int, int]], float]:
    """(index ranges [lo, hi] of balls nobody recorded, the stream's delay behind Cricinfo). seen: (innings, over) -> when the stream first showed it."""
    import statistics
    lags = [seen[(int(b["inn"]), float(b["after"][1]))] - b["ts"] / 1000 for b in balls
            if b.get("ts") and (int(b["inn"]), float(b["after"][1])) in seen]
    lag = lag if lag is not None else (statistics.median(lags) if lags else 30.0)
    f0 = min(seen.values()) if seen else math.inf
    f1 = max(seen.values()) if seen else -math.inf

    def covered(b: dict) -> bool:
        if not b.get("ts"):
            return True
        t = b["ts"] / 1000 + lag
        return f0 - 5 <= t <= f1 + 120 and any(r["start"] + 4 <= t <= r["end"] - 4 for r in recs)
    out: list[list[int]] = []
    for i, b in enumerate(balls):
        if covered(b):
            continue
        if out and out[-1][1] == i - 1 and int(balls[out[-1][0]]["inn"]) == int(b["inn"]):
            out[-1][1] = i
        else:
            out.append([i, i])
    return [(a, z) for a, z in out], lag


# ---------------------------------------------------------------- the match, ball by ball, as Cricbuzz snapshots
def _ov(legal: int) -> str:
    return f"{legal // 6}.{legal % 6}"


def _gap(b: dict) -> float:
    if b.get("is_wicket"):
        return 30.0
    if (b.get("runs") or 0) >= 6:
        return 21.0
    if (b.get("runs") or 0) >= 4:
        return 19.0
    if {"wide", "noball"} & set(b.get("extras") or {}):
        return 6.0
    return 8.5


def schedule(balls: list[dict], lo: int, hi: int) -> list[float]:
    """Seconds after the start at which each ball lo..hi is revealed."""
    at, t = [], LEAD
    for b in balls[lo:hi + 1]:
        at.append(t)
        t += _gap(b)
    return at


def snapshot(mb: dict, k: int) -> dict:
    """What Cricbuzz showed after the first k balls of the match (k = 0: before the first ball)."""
    balls, info, teams = mb["balls"], mb["info"], mb["teams"]
    upto = balls[:k]
    cur = upto[-1] if upto else balls[0]
    inn = int(cur["inn"])
    mine = [b for b in upto if int(b["inn"]) == inn]
    inns = []
    for p in sorted({int(b["inn"]) for b in upto} | {inn}):
        pb = [b for b in upto if int(b["inn"]) == p]
        last = pb[-1] if pb else None
        r, w = (last["after"][0] if last else "0/0").split("/")
        inns.append({"team": (last or cur)["bat"], "id": p, "runs": int(r), "wickets": int(w),
                     "overs": float(last["after"][1]) if last else 0.0, "declared": False})
    score = f"{mine[-1]['after'][0]} ({mine[-1]['after'][1]} ov)" if mine else f"0/0 (0.0 ov)"
    bat: dict[str, list[int]] = {}
    bowl: dict[str, list[int]] = {}
    out_names = set()
    for b in mine:
        ex = b.get("extras") or {}
        s = bat.setdefault(b["batsman"], [0, 0, 0, 0])
        s[0] += b.get("runs") or 0
        if "wide" not in ex:
            s[1] += 1
        s[2] += (b.get("runs") == 4)
        s[3] += (b.get("runs") == 6)
        o = bowl.setdefault(b["bowler"], [0, 0, 0])
        o[1] += (b.get("runs") or 0) + (ex.get("wide") or 0) + (ex.get("noball") or 0)
        if not ({"wide", "noball"} & set(ex)):
            o[0] += 1
        if b.get("is_wicket"):
            d = str(b.get("details") or "")
            if "run out" not in d.lower():
                o[2] += 1
            m = re.match(r"out\s+(.+?)\s+(?:c|b|lbw|st|run out|hit wicket)\b", d)
            out_names.add(b["batsman"])
    pair = [n for n in (mine[-1]["pair"] if mine else []) if n not in out_names] if mine else []
    batsmen = [{"name": n, "is_striker": bool(mine) and n == mine[-1]["batsman"], "score": str(bat.get(n, [0])[0]),
                "balls": str(bat.get(n, [0, 0])[1]), "fours": str(bat.get(n, [0, 0, 0])[2]),
                "sixes": str(bat.get(n, [0, 0, 0, 0])[3]),
                "sr": f"{100 * bat[n][0] / bat[n][1]:.2f}" if bat.get(n) and bat[n][1] else "0.00"} for n in pair]
    order = list(dict.fromkeys(b["bowler"] for b in reversed(mine)))[:2]
    bowlers = [{"name": n, "overs": _ov(bowl[n][0]).replace(".0", ""), "maidens": "0", "runs": str(bowl[n][1]),
                "wicket": str(bowl[n][2]), "eco": f"{6 * bowl[n][1] / bowl[n][0]:.2f}" if bowl[n][0] else "0.00"}
               for n in order]
    pk = max((i for i, b in enumerate(mine) if b.get("is_wicket")), default=-1)
    part = mine[pk + 1:]
    snap = {"match_title": " vs ".join(teams.values()), "current_innings": inn, "batting_team_short_name": cur["bat"],
            "batting_team": teams.get(cur["bat"]), "score": score, "status": "", "innings": inns,
            "info": info, "target": None, "runs_required": None,
            "partnership": {"runs": sum((b.get("runs") or 0) + sum((b.get("extras") or {}).values()) for b in part),
                            "balls": sum(1 for b in part if "wide" not in (b.get("extras") or {}))},
            "last_wicket": None, "batsmen": batsmen, "bowlers": bowlers, "notes": [],
            "balls": [{k2: b.get(k2) for k2 in ("ball_number", "over_number", "batsman", "bowler", "runs", "extras",
                                                "is_wicket", "display", "commentary", "details")}
                      for b in reversed(mine[-30:])]}
    if inn > 1 and inns:
        target = inns[0]["runs"] + 1
        runs = inns[-1]["runs"]
        legal = sum(1 for b in mine if not ({"wide", "noball"} & set(b.get("extras") or {})))
        left = mb.get("max_balls", 120) - legal
        snap.update(target=target, runs_required=max(0, target - runs),
                    status=f"{teams.get(cur['bat'], cur['bat'])} need {max(0, target - runs)} runs in {left} balls")
    if mine and mine[-1].get("is_wicket"):
        snap["last_wicket"] = mine[-1].get("details")
    return snap


class Source:
    """Reveals balls lo..hi on the real clock, as a Cricbuzz poller would see them."""

    def __init__(self, mb: dict, lo: int, hi: int, t0: float):
        self.mb, self.lo, self.hi, self.t0 = mb, lo, hi, t0
        self.at = schedule(mb["balls"], lo, hi)

    def __call__(self) -> dict:
        el = time.time() - self.t0
        n = sum(1 for a in self.at if a <= el)
        return snapshot(self.mb, self.lo + n)


# ---------------------------------------------------------------- server half (a subprocess)
def _serve(work: Path) -> None:
    from videolab import projects
    from videolab.config import load_config
    job = json.loads((work / "job.json").read_text(encoding="utf-8"))
    cfg = load_config(projects.PROJECTS / "cricket" / "config.yaml")
    cfg["paths"] = {**cfg["paths"], "inbox": str(work / "inbox")}   # the engine's match record stays in the work dir
    mb = json.loads((work / "match.json").read_text(encoding="utf-8"))
    src = Source(mb, job["lo"], job["hi"], job["t0"])
    from videolab.live import sources
    sources.Combined = lambda url, log=None: src                      # the engine polls our snapshots, not Cricbuzz
    import threading
    from videolab.live import engine as E
    init, eng = E.Engine.__init__, []

    def keep(self, *a, **k):
        init(self, *a, **k)
        eng.append(self)
    E.Engine.__init__ = keep

    def save() -> None:                   # the live engine saves moments only at the result: save them as we go
        while True:
            time.sleep(2)
            if eng:
                ms = [{k: l.get(k) for k in ("t", "kind", "dur", "text", "who")} for l in list(eng[0].lines)]
                tmp = work / "moments.json.tmp"
                tmp.write_text(json.dumps(ms, ensure_ascii=False), encoding="utf-8")
                tmp.replace(work / "moments.json")
    threading.Thread(target=save, daemon=True).start()
    from videolab.live.server import serve
    serve(cfg, job["url"], port=PORT, open_browser=False)


# ---------------------------------------------------------------- recorder half
AUDIO_TAP = r"""
(() => {
  const A = window.Audio; let ctx = null, dest = null;
  const ensure = () => { if (!ctx) { ctx = new AudioContext(); dest = ctx.createMediaStreamDestination(); } };
  window.Audio = function (src) {
    const a = new A(src); ensure();
    try {
      const g = ctx.createGain(); ctx.createMediaElementSource(a).connect(g); g.connect(dest);
      Object.defineProperty(a, "volume", { get: () => g.gain.value, set: v => { g.gain.value = v; } });
    } catch (e) {}
    return a;
  };
  window.Audio.prototype = A.prototype;
  window.__startRec = () => {
    ensure(); ctx.resume();
    const r = new MediaRecorder(dest.stream, { mimeType: "audio/webm;codecs=opus", audioBitsPerSecond: 160000 });
    r.ondataavailable = async e => {
      const b = new Uint8Array(await e.data.arrayBuffer()); let s = "";
      for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode.apply(null, b.subarray(i, i + 32768));
      window.__chunk(btoa(s));
    };
    r.start(1000); window.__rec = r; return Date.now() / 1000;
  };
  window.__stopRec = () => new Promise(res => { window.__rec.onstop = () => setTimeout(res, 800); window.__rec.stop(); });
})();
"""


def _record(work: Path, seconds: float, log=print) -> Path:
    from playwright.sync_api import sync_playwright
    from .cricket_replay import CHROME, FFMPEG
    aud = work / "audio.webm"
    vid = work / "video.mp4"
    ff = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-",
                           "-c:v", "h264_videotoolbox", "-b:v", "8M", "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    st = {"v0": None, "next": None, "last": None, "n": 0}

    def emit_until(ts: float) -> None:
        while st["last"] is not None and st["next"] <= ts:
            ff.stdin.write(st["last"]); st["n"] += 1
            st["next"] += 1 / FPS
    with sync_playwright() as p, open(aud, "wb") as af:
        b = p.chromium.launch(executable_path=str(CHROME) if CHROME.exists() else None,
                              args=["--hide-scrollbars", "--autoplay-policy=no-user-gesture-required"])
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        pg.expose_function("__chunk", lambda s: af.write(base64.b64decode(s)))
        pg.add_init_script(AUDIO_TAP)
        pg.goto(f"http://127.0.0.1:{PORT}/")
        pg.wait_for_timeout(2500)
        a0 = pg.evaluate("window.__startRec()")
        cdp = pg.context.new_cdp_session(pg)

        def on(ev):
            ts = ev["metadata"]["timestamp"]
            data = base64.b64decode(ev["data"])
            if st["v0"] is None:
                st["v0"], st["next"] = ts, ts
            emit_until(ts)
            st["last"] = data
            cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        cdp.on("Page.screencastFrame", on)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 90, "maxWidth": 1920, "maxHeight": 1080})
        end = time.time() + seconds
        while time.time() < end:
            pg.wait_for_timeout(1000)
            emit_until(time.time())          # a still page sends no frames: keep the timeline filled
        cdp.send("Page.stopScreencast")
        pg.evaluate("window.__stopRec()")
        b.close()
    ff.stdin.close()
    ff.wait()
    v0 = st["v0"]
    start = math.ceil(v0)
    name = work / f"{dt.datetime.fromtimestamp(start):%Y-%m-%d %H-%M-%S}.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{start - v0:.3f}", "-i", str(vid), "-ss", f"{max(0, start - a0):.3f}",
                    "-i", str(aud), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-shortest", str(name)], check=True)
    vid.unlink(missing_ok=True)
    log(f"  re-air recorded: {st['n'] / FPS:.0f}s, audio started {a0 - v0:+.2f}s from the picture")
    return name


def reair(mb: dict, lo: int, hi: int, url: str, work: Path, log=print) -> tuple[Path, list[dict]]:
    """Play balls lo..hi through the live engine + page and record it. Returns (recording, moments)."""
    import requests
    work.mkdir(parents=True, exist_ok=True)
    (work / "match.json").write_text(json.dumps(mb, ensure_ascii=False, default=list), encoding="utf-8")
    t0 = time.time() + 12                                 # server up + page loaded before the lead-in starts
    (work / "job.json").write_text(json.dumps({"lo": lo, "hi": hi, "t0": t0, "url": url}), encoding="utf-8")
    at = schedule(mb["balls"], lo, hi)
    secs = (t0 - time.time()) + at[-1] + TAIL
    a, z = mb["balls"][lo], mb["balls"][hi]
    log(f"  re-airing innings {a['inn']} balls {a['ball_number']}-{z['ball_number']} ({hi - lo + 1} balls, ~{secs / 60:.0f} min)")
    srv = subprocess.Popen([sys.executable, "-m", "videolab.cricket_reair", "serve", str(work)],
                           stdout=open(work / "server.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(40):
            try:
                if requests.get(f"http://127.0.0.1:{PORT}/api/state", timeout=1).ok:
                    break
            except requests.RequestException:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("the re-air server didn't start (see server.log)")
        rec = _record(work, secs - 3, log)
    finally:
        srv.terminate()
        try:
            srv.wait(10)
        except subprocess.TimeoutExpired:
            srv.kill()
    mo = work / "moments.json"
    moments = json.loads(mo.read_text(encoding="utf-8")) if mo.exists() else []
    return rec, moments


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "serve":
        _serve(Path(sys.argv[2]))
