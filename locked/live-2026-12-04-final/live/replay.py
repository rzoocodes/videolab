"""Replay a match ball by ball through the live engine, on a virtual clock, and score the commentary.

    videolab -p cricket replay <cricbuzz link | espn:LEAGUE:EVENT> --innings 2 --overs 10

The real gaps between balls (from Cricinfo's timestamps, capped) are kept, so pacing is measured as it would be live,
but nothing waits: a 10-over spell replays in about a minute plus the writer's real time. No audio is made; each
line's speaking time is estimated from its length. At the end it prints the commentary scorecard and saves the
transcript.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import espn
from .engine import Engine


class Clock:
    def __init__(self, t0: float):
        self.t = t0

    def now(self) -> float:
        return self.t

    def sleep(self, dt: float) -> bool:
        self.t += dt
        return False

    def spent(self, dt: float) -> None:
        self.t += dt


class Source:
    """Reveals Cricinfo's balls as the virtual clock passes their (compressed) times."""

    def __init__(self, items: list[dict], clock: Clock, *, start: int, end: int, fmt: str, gap_cap: float = 75,
                 title: str = "", info: dict | None = None):
        self.items, self.clock, self.start, self.end, self.fmt = items, clock, start, end, fmt
        self.title, self.info = title, info or {}
        self.t0 = clock.now()
        self.at: list[float] = []
        acc, prev = 0.0, None
        for x in items[start:end]:
            ts = (x.get("bbbTimestamp") or 0) / 1000
            gap = min(gap_cap, max(8.0, ts - prev)) if prev and ts else 30.0
            acc += gap if self.at else 0.0
            self.at.append(acc)
            prev = ts or prev
        self.shown = 0
        self.done_at = None

    def __call__(self) -> dict:
        el = self.clock.now() - self.t0
        while self.shown < len(self.at) and self.at[self.shown] <= el:
            self.shown += 1
        if self.shown >= len(self.at) and self.done_at is None:
            self.done_at = self.clock.now()
        upto = self.items[:self.start + max(1, self.shown)]
        snap = espn.snapshot(upto)
        cur = upto[-1]
        period = cur.get("period")
        hist = espn.history(upto)
        tot = {"T20": 120, "ODI": 300, "T10": 60}.get(self.fmt)
        inns = []
        for p in sorted(hist):
            last = next(x for x in reversed(upto) if x.get("period") == p)
            i = last.get("innings") or {}
            inns.append({"team": (last.get("team") or {}).get("abbreviation"), "id": p, "runs": i.get("runs"),
                         "wickets": i.get("wickets"), "overs": float((last.get("over") or {}).get("overs") or 0)})
        status = ""
        if snap.get("runs_required") and tot:
            done = espn_balls((cur.get("over") or {}).get("overs"))
            status = f"{snap.get('batting_team')} need {snap['runs_required']} runs in {max(0, tot - done)} balls"
        return {**snap, "match_title": self.title, "status": status, "innings": inns, "current_innings": period,
                "info": {**self.info, "format": self.fmt}, "history": hist}


def espn_balls(overs) -> int:
    w, _, b = f"{float(overs or 0):.1f}".partition(".")
    return int(w) * 6 + int(b)


def _event(ref: str) -> tuple[str, str, str]:
    """(league, event, title) from 'espn:LEAGUE:EVENT' or a Cricbuzz link (match must be on ESPN's score panel)."""
    m = re.fullmatch(r"espn:(\d+):(\d+)", ref.strip())
    if m:
        return m.group(1), m.group(2), ""
    from . import cricbuzz
    snap = cricbuzz.fetch(ref)
    teams = list((snap.get("info") or {}).get("teams", {}).values())
    found = espn.find_event(*teams[:2]) if len(teams) >= 2 else None
    if not found:
        raise SystemExit("Couldn't find this match on Cricinfo. Pass espn:LEAGUE:EVENT instead.")
    return found[0], found[1], snap.get("match_title") or ""


def run(cfg: dict, ref: str, *, innings: int | None = None, from_over: float = 0, overs: float | None = None,
        writer: str = "auto", out: Path | None = None, log=print) -> dict:
    from videolab import llm
    from . import hindi, writer as w

    league, event, title = _event(ref)
    api = espn.Espn(league, event)
    log(f"loading Cricinfo ball-by-ball (league {league}, event {event})...")
    items = api.all_items()
    if not items:
        raise SystemExit("No ball-by-ball on Cricinfo for this match yet.")
    periods = sorted({x.get("period") for x in items if x.get("period")})
    innings = innings or periods[-1]
    inn_items = [i for i, x in enumerate(items) if x.get("period") == innings]
    if not inn_items:
        raise SystemExit(f"Innings {innings} has no balls (innings available: {periods}).")
    maxov = max(float((x.get("over") or {}).get("overs") or 0) for x in items)
    fmt = "ODI" if maxov > 20.6 else "T20"
    start = next((i for i in inn_items if float((items[i].get("over") or {}).get("overs") or 0) > from_over), inn_items[0])
    end = next((i for i in inn_items if overs and float((items[i].get("over") or {}).get("overs") or 0) > from_over + overs),
               inn_items[-1] + 1)
    teams = {}
    for x in items:
        t = x.get("team") or {}
        if t.get("abbreviation"):
            teams[t["abbreviation"]] = t.get("displayName")
    title = title or " vs ".join(teams.values())

    clock = Clock(time.time())
    src = Source(items, clock, start=start, end=end, fmt=fmt, title=title, info={"teams": teams})

    # the writer chain, as live (or built-in lines only)
    writers = []
    if writer in ("auto", "claude") and w.available():
        writers.append(w.Writer(cfg, log=log))
    free = [p for p in llm.available() if writer == "auto" or writer == p]
    if free:
        writers.append(w.FreeWriter(free, log=log))
    wr = None if writer == "builtin" or not writers else writers[0] if len(writers) == 1 else w.ChainWriter(writers)

    # two silent "voices" so the two-person box behaves as live; speaking time ~14 characters a second
    def voice(text, roman=None):
        return None, len(roman or text) / 14.0
    voice.reads_roman = True
    cast = [str(n).lower() for n in (cfg.get("cricket", {}).get("live_commentators") or ["prabhat", "swara"])]
    eng = Engine(src, hindi.Names(Path(cfg["_root"]) / "names_hi.json"), voice={n: voice for n in cast},
                 interval=3, chatter=3, writer=wr, log=lambda *a: None)
    eng.langs = {str(k).lower(): str(v).lower() for k, v in (cfg.get("cricket", {}).get("live_languages") or {}).items()}
    eng.background = False                # a virtual clock: everything stays in line
    llm.WAIT_ON_LIMIT = True              # wait out Gemini's per-minute limit (live never sends this fast)
    mark = [llm.waited]

    def spent(dt: float) -> None:         # writing time counts, waiting on a limit doesn't
        w_ = llm.waited - mark[0]
        mark[0] = llm.waited
        clock.spent(max(0.0, dt - w_))
    eng.now, eng.sleep, eng.spent = clock.now, clock.sleep, spent
    eng.remember_welcome = False
    eng.started = clock.now()

    log(f"replaying {title or 'match'}: innings {innings}, {fmt}, balls {start - inn_items[0] + 1}-{end - inn_items[0]}"
        f" ({len(src.at)} deliveries, about {src.at[-1] / 60:.0f} min of match time) · lines by "
        f"{getattr(wr, 'model', None) or 'built-in templates'}")
    real0 = time.time()
    shown = 0
    while True:
        eng.run_once()
        if src.done_at is not None and clock.now() - src.done_at > 40:
            break
        if len(eng.lines) > shown:
            for x in eng.lines[shown:]:
                log(f"  {_mmss(x['t'] - eng.started)} [{x['kind']}{'/' + x['who'] if x.get('who') else ''}·{x.get('by')}] {x['text']}")
            shown = len(eng.lines)
    card = eng.scorecard()
    card["replay_seconds"] = round(time.time() - real0)
    card["match_minutes"] = round((clock.now() - eng.started) / 60, 1)
    if out is None:
        out = Path(cfg["_root"]) / "live" / f"replay-{event}-inn{innings}-{time.strftime('%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"scorecard": card, "lines": eng.lines}, indent=1, ensure_ascii=False))
    log("\n" + format_card(card) + f"\ntranscript: {out}")
    return card


def _mmss(s: float) -> str:
    s = max(0, int(s))
    return f"{s // 60:02d}:{s % 60:02d}"


def format_card(c: dict) -> str:
    if not c.get("lines"):
        return "no lines spoken"
    by = ", ".join(f"{k} {v}" for k, v in sorted(c["by"].items(), key=lambda kv: -kv[1]))
    rep = "\n".join(f"    {n}x  {p}" for p, n in c.get("repeated") or []) or "    none"
    return (f"COMMENTARY SCORECARD\n"
            f"  lines            {c['lines']} over {c.get('match_minutes', '?')} match minutes ({c.get('replay_seconds', '?')} s to replay)\n"
            f"  distinct lines   {c['distinct'] * 100:.0f}%   (target above 90%)\n"
            f"  talk time        {c['talk_share'] * 100:.0f}% of the time\n"
            f"  ball to call     median {c['delay_median']} s, worst {c['delay_max']} s\n"
            f"  written by       {by}\n"
            f"  kinds            {', '.join(f'{k} {v}' for k, v in c['kinds'].items())}\n"
            f"  repeated 4-word phrases (3+ times):\n{rep}")
