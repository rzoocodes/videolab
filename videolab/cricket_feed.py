"""Record a live match from the Stream Desk score feed (GET /api/score-feed) so a recap can be written later.

Each poll is appended to inbox/<match>/feed.jsonl only when something changed; every ball the feed has ever shown
is kept in balls.json (the feed itself only returns the last ~12 balls). `summarize()` turns both into compact
text for the recap writer.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from datetime import datetime
from pathlib import Path

DEFAULT_FEED = "http://127.0.0.1:8000/api/score-feed"
END_WORDS = re.compile(r"\b(won|drawn|draw|tied|abandoned|no result|stumps)\b", re.IGNORECASE)


def _get(url: str, timeout: float = 20) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _key(s: dict) -> str:
    return json.dumps({k: s.get(k) for k in ("score", "status", "batsmen", "bowlers", "current_innings")},
                      sort_keys=True, ensure_ascii=False)


def _ball_id(b: dict, innings) -> str:
    return f"{innings}|{b.get('ball_number')}|{b.get('bowler')}|{b.get('batsman')}"


def record(folder: Path, feed_url: str = DEFAULT_FEED, interval: float = 60, stop_at_end: bool = True,
           log=print) -> None:
    """Poll the feed until the match/day ends (or Ctrl+C)."""
    folder.mkdir(parents=True, exist_ok=True)
    feed, balls_file = folder / "feed.jsonl", folder / "balls.json"
    balls: dict[str, dict] = json.loads(balls_file.read_text()) if balls_file.exists() else {}
    last = None
    log(f"recording {feed_url} → {folder} every {interval:.0f}s (Ctrl+C to stop)")
    while True:
        try:
            snap = _get(feed_url)
        except Exception as e:  # the desk may be restarting; keep going
            log(f"  feed unavailable ({e}); retrying")
            time.sleep(interval)
            continue
        if snap.get("score") == "unknown":
            log(f"  no score yet: {snap.get('status')}")
        else:
            inn = snap.get("current_innings")
            new = 0
            for b in snap.get("balls") or []:
                k = _ball_id(b, inn)
                if k not in balls:
                    balls[k] = {**b, "innings": inn, "team": snap.get("batting_team_short_name")}
                    new += 1
            if new:
                balls_file.write_text(json.dumps(balls, ensure_ascii=False, indent=1))
            k = _key(snap)
            if k != last:
                last = k
                row = {"t": datetime.now().isoformat(timespec="seconds"), **{x: snap.get(x) for x in (
                    "match_title", "batting_team", "batting_team_short_name", "current_innings", "score", "crr",
                    "status", "target", "runs_required", "batsmen", "bowlers")}}
                with feed.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                log(f"  {row['t'][11:]}  {snap.get('batting_team_short_name') or ''} {snap.get('score')}  "
                    f"{snap.get('status') or ''}  (+{new} balls)")
            if stop_at_end and END_WORDS.search(str(snap.get("status") or "")):
                log(f"  match/day over: {snap.get('status')}")
                return
        time.sleep(interval)


def summarize(folder: Path, max_snaps: int = 120) -> str:
    """Compact text of a recorded feed for the recap writer: score timeline + every ball seen (wickets in full)."""
    out = []
    feed = folder / "feed.jsonl"
    if feed.exists():
        snaps = [json.loads(l) for l in feed.read_text(encoding="utf-8").splitlines() if l.strip()]
        if snaps:
            out.append(f"MATCH (from the live feed): {snaps[-1].get('match_title')}")
            # keep the first, the last and evenly spaced ones in between, plus every snapshot where wickets changed
            def wk(s):
                m = re.match(r"\d+/(\d+)", str(s.get("score") or ""))
                return (s.get("current_innings"), m.group(1) if m else None)
            keep = {0, len(snaps) - 1} | {i for i in range(1, len(snaps)) if wk(snaps[i]) != wk(snaps[i - 1])}
            step = max(1, len(snaps) // max_snaps)
            keep |= set(range(0, len(snaps), step))
            out.append("\nSCORE TIMELINE (local time · innings · batting team · score · status · batters · bowlers):")
            for i in sorted(keep):
                s = snaps[i]
                bat = ", ".join(f"{b.get('name')} {b.get('score')}({b.get('balls')})" for b in s.get("batsmen") or []
                                if b.get("name") != "unknown")
                bowl = ", ".join(f"{b.get('name')} {b.get('overs', '?')}-{b.get('maidens', '?')}-{b.get('runs')}-"
                                 f"{b.get('wicket')}" for b in s.get("bowlers") or [] if b.get("name") != "unknown")
                out.append(f"- {s['t'][11:16]} · inn {s.get('current_innings')} · {s.get('batting_team_short_name')} "
                           f"{s.get('score')} · {s.get('status')} · bat: {bat} · bowl: {bowl}")
    bf = folder / "balls.json"
    if bf.exists():
        balls = sorted(json.loads(bf.read_text()).values(), key=lambda b: (b.get("innings") or 0, b["ball_number"]))
        out.append(f"\nBALLS SEEN ({len(balls)}; over.ball · bowler to batter · outcome):")
        for b in balls:
            mark = "WICKET " if b.get("is_wicket") else ""
            out.append(f"- inn {b.get('innings')} {b.get('team') or ''} {b['ball_number']} {b['bowler']} to "
                       f"{b['batsman']}: {mark}{b.get('details') or b.get('display')}")
    return "\n".join(out)
