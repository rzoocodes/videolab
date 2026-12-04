"""ESPNcricinfo data through ESPN's public sports API (espncricinfo.com itself blocks automated requests).

`find_event(team_a, team_b)` finds the live match on ESPN's score panel; `Espn(league, event).fetch()` returns the
newest balls (Cricinfo's ball-by-ball) in the same snapshot shape as `cricbuzz.fetch`, so the two can be merged.
"""
from __future__ import annotations

import math
import re
import time

import requests

API = "https://site.web.api.espn.com/apis/site/v2/sports/cricket"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/131.0 Safari/537.36", "Accept": "application/json"}
PAGE = 25


def _norm(s: str) -> str:
    return re.sub(r"[^a-z]", "", (s or "").lower())


def find_event(team_a: str, team_b: str, timeout: float = 10, dates: str | None = None) -> tuple[str, str] | None:
    """(league id, event id) of the match between these two teams on ESPN's live score panel, preferring one in play.
    dates="YYYYMMDD": that day's panel instead (finished matches drop off the live one after a day or so)."""
    params = {"lang": "en", **({"dates": dates} if dates else {})}
    r = requests.get(f"{API}/scorepanel", params=params, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    a, b = _norm(team_a), _norm(team_b)
    found = []
    for lg in r.json().get("scores", []):
        league = str((lg.get("leagues") or [{}])[0].get("id") or "")
        for ev in lg.get("events", []):
            names = [_norm(c["team"].get(k, "")) for c in ev["competitions"][0]["competitors"]
                     for k in ("displayName", "abbreviation", "shortDisplayName")]
            if any(a and (a == n or a in n) for n in names) and any(b and (b == n or b in n) for n in names):
                state = ev.get("status", {}).get("type", {}).get("state")
                found.append((state == "in", league, str(ev["id"])))
    if not found:
        return None
    found.sort(reverse=True)
    return found[0][1], found[0][2]


def find_any(team_a: str, team_b: str, start: float | None = None, days: int = 6) -> tuple[str, str] | None:
    """find_event on the live panel, then on each day from the match's start (unix seconds) for `days` days."""
    import time as _t
    try:
        hit = find_event(team_a, team_b)
    except requests.RequestException:
        hit = None
    if hit or not start:
        return hit
    for k in range(-1, days):
        try:
            hit = find_event(team_a, team_b, dates=_t.strftime("%Y%m%d", _t.gmtime(start + k * 86400)))
        except requests.RequestException:
            hit = None
        if hit:
            return hit
    return None


def _ball(it: dict) -> dict:
    """One ESPN play -> the cricbuzz ball shape (plus Cricinfo's own text)."""
    ov = it.get("over") or {}
    d = it.get("dismissal") or {}
    pt = ((it.get("playType") or {}).get("description") or "").lower()
    runs = int(it.get("scoreValue") or 0)
    extras = {}
    for key, name, disp in (("wide", "wide", "Wd"), ("noBall", "noball", "Nb"), ("legByes", "legbyes", "Lb"), ("byes", "byes", "B")):
        if "wide" in pt and name == "wide" or "no ball" in pt and name == "noball" or "leg bye" in pt and name == "legbyes" \
                or pt == "bye" and name == "byes":
            extras[name] = max(1, runs)
    wicket = bool(d.get("dismissal"))
    display = "W" if wicket else next((v for k, n, v in (("wide", "wide", "Wd"), ("noBall", "noball", "Nb"),
                                                          ("legByes", "legbyes", "Lb"), ("byes", "byes", "B")) if n in extras), None) \
        or str(runs)
    short = it.get("shortText") or ""
    text = re.sub(r"<[^>]+>", "", it.get("text") or "").strip()
    outcome = short.split(",", 1)[1].strip() if "," in short else pt
    details = ", ".join(x for x in (("out " + d.get("text", "")) if wicket and d.get("text") else outcome, text) if x)
    over = float(ov.get("overs") or 0)
    # in some matches the last ball of over 36 comes as 36.0, not 35.6, and was counted in the next over (2026-12-04)
    if over and over == int(over) and int(ov.get("number") or 0) == int(over):
        over -= 0.4
    bat = ((it.get("batsman") or {}).get("athlete") or {}).get("displayName") or ""
    bowl = ((it.get("bowler") or {}).get("athlete") or {}).get("displayName") or ""
    # same split as Cricbuzz: "runs" off the bat only, everything else in "extras" (ESPN's scoreValue is the total)
    if "noball" in extras:
        extras["noball"] = 1
        bat_runs = max(0, runs - 1)
    elif extras:
        bat_runs = 0
    else:
        bat_runs = 4 if pt == "four" else 6 if pt == "six" else runs
    return {"ball_number": round(over, 1), "over_number": int(ov.get("number") or math.ceil(over) or 0),
            "batsman": bat, "bowler": bowl, "runs": bat_runs,
            "extras": extras or None, "is_wicket": wicket, "display": display,
            "commentary": short, "details": details[:700], "period": it.get("period"),
            "seq": it.get("sequence"), "ts": it.get("bbbTimestamp"), "source": "cricinfo"}


class Espn:
    def __init__(self, league: str, event: str):
        self.league, self.event, self.last_page = league, event, 1
        self.s = requests.Session()
        self.s.headers.update(HEADERS)

    def _page(self, n: int, timeout: float) -> dict:
        r = self.s.get(f"{API}/{self.league}/playbyplay", params={"event": self.event, "page": n}, timeout=timeout)
        r.raise_for_status()
        return r.json().get("commentary") or {}

    def roster(self, timeout: float = 12) -> dict:
        """{player name: {"hand": "R"/"L", "bowl": "Right-arm medium", "team": "AUS"}} from Cricinfo's team lists."""
        r = self.s.get(f"{API}/{self.league}/summary", params={"event": self.event}, timeout=timeout)
        r.raise_for_status()
        out = {}
        for t in r.json().get("rosters") or []:
            team = (t.get("team") or {}).get("abbreviation")
            for p in t.get("roster") or []:
                a = p.get("athlete") or {}
                styles = {x.get("type"): x.get("description") or "" for x in a.get("style") or []}
                bat = styles.get("batting", "")
                out[a.get("displayName") or a.get("name")] = {
                    "hand": "L" if bat.lower().startswith("left") else "R" if bat else None,
                    "bowl": styles.get("bowling", ""), "team": team}
        return out

    def fetch(self, timeout: float = 8) -> dict:
        """The newest balls (up to about 30) and the live state carried on the latest one."""
        c = self._page(self.last_page, timeout)
        last = max(1, math.ceil((c.get("count") or 0) / PAGE))
        items = c.get("items") or []
        if last != self.last_page:                      # new balls spilled onto a new page
            prev = items if last == self.last_page + 1 else []
            self.last_page = last
            c = self._page(last, timeout)
            items = prev + (c.get("items") or [])
        elif len(items) < 6 and last > 1:               # just started a page: keep the previous balls too
            items = (self._page(last - 1, timeout).get("items") or []) + items
        items.sort(key=lambda x: x.get("sequence") or 0)
        return snapshot(items)

    def all_items(self, timeout: float = 10) -> list[dict]:
        """Every ball of the match so far, oldest first. Full pages never change, so they are fetched once."""
        cache = self.__dict__.setdefault("_pages", {})
        first = self._page(1, timeout)
        last = max(1, math.ceil((first.get("count") or 0) / PAGE))
        cache[1] = first.get("items") or []
        for n in range(2, last + 1):
            if n not in cache or n == last or len(cache[n]) < PAGE:
                cache[n] = self._page(n, timeout).get("items") or []
        items = [x for n in sorted(cache) if n <= last for x in cache[n]]
        return sorted({x.get("id") or x.get("sequence"): x for x in items}.values(), key=lambda x: x.get("sequence") or 0)


def history(items: list[dict]) -> dict:
    """{innings: [[overs float, runs, wickets], ...]} after every ball, for "at this stage" comparisons."""
    out: dict[int, list] = {}
    for x in items:
        inn = x.get("innings") or {}
        p = x.get("period")
        if p is None or inn.get("runs") is None:
            continue
        out.setdefault(int(p), []).append([float((x.get("over") or {}).get("overs") or 0), inn.get("runs"), inn.get("wickets")])
    return out


def per_over(items: list[dict]) -> dict:
    """{innings: {over number (1-based): {"runs", "wickets", "balls": [display, ...]}}} for every ball so far."""
    out: dict[int, dict] = {}
    for x in items:
        p = x.get("period")
        if p is None:
            continue
        b = _ball(x)
        o = int(float(b["ball_number"])) + 1
        d = out.setdefault(int(p), {}).setdefault(o, {"over": o, "runs": 0, "wickets": 0, "balls": []})
        d["runs"] += (b.get("runs") or 0) + sum((b.get("extras") or {}).values())
        d["wickets"] += 1 if b.get("is_wicket") else 0
        d["balls"].append(b["display"])
    return out


def snapshot(items: list[dict]) -> dict:
    """The live state carried on the latest of these balls (oldest first), in the cricbuzz snapshot shape."""
    if not items:
        return {}
    cur = items[-1]
    inn = cur.get("innings") or {}
    bats = []
    for key, striker in (("batsman", True), ("otherBatsman", False)):
        p = cur.get(key) or {}
        if p.get("athlete"):
            bats.append({"name": p["athlete"].get("displayName"), "is_striker": striker,
                         "score": str(p.get("totalRuns", 0)), "balls": str(p.get("faced", 0)),
                         "fours": str(p.get("fours", 0)), "sixes": str(p.get("sixes", 0))})
    bowls = []
    for key in ("bowler", "otherBowler"):
        p = cur.get(key) or {}
        if p.get("athlete"):
            bowls.append({"name": p["athlete"].get("displayName"), "overs": str(p.get("overs")),
                          "maidens": str(p.get("maidens", 0)), "runs": str(p.get("conceded")),
                          "wicket": str(p.get("wickets"))})
    balls = [_ball(x) for x in items[-40:] if x.get("period") == cur.get("period")]
    balls.reverse()
    team = cur.get("team") or {}
    return {"period": cur.get("period"), "batting_team": team.get("displayName"),
            "batting_team_short_name": team.get("abbreviation"),
            # same text form as Cricbuzz: "174/7 (19.6 ov)"
            "score": f'{inn.get("runs")}/{inn.get("wickets")} ({(cur.get("over") or {}).get("overs")} ov)',
            "target": inn.get("target") or None, "runs_required": inn.get("remainingRuns") if inn.get("target") else None,
            "crr": str(inn.get("runRate")) if inn.get("runRate") is not None else None,
            "batsmen": bats, "bowlers": bowls, "balls": balls, "fetched": time.time()}


def merge(cb: dict | None, ci: dict | None, log=None) -> dict:
    """Cricbuzz snapshot with Cricinfo's balls folded in; whichever source has the newer ball wins the live state."""
    if not ci or not ci.get("balls"):
        if cb is None:
            raise RuntimeError("no data from Cricbuzz or Cricinfo")
        return cb
    if cb is None:                                    # Cricbuzz failed: run on Cricinfo alone
        return {**ci, "match_title": "", "status": "", "innings": [], "info": {},
                "current_innings": ci.get("period")}
    if cb.get("current_innings") and ci.get("period") and cb["current_innings"] != ci["period"]:
        return cb if (cb.get("current_innings") or 0) > (ci.get("period") or 0) else {**cb, **_live(ci)}
    # group each source's deliveries by ball number, oldest first: a wide and the legal ball after it share a number
    def groups(balls):
        g: dict[float, list] = {}
        for b in reversed(balls or []):              # snapshots are newest first
            g.setdefault(round(b["ball_number"], 1), []).append(b)
        return g
    by, cig = groups(cb.get("balls")), groups(ci["balls"])
    out: dict[float, list] = {k: list(v) for k, v in by.items()}
    for k, grp in cig.items():
        if k in out:                                  # same ball in both: keep Cricbuzz's, add Cricinfo's text
            out[k] = [{**b, "cricinfo": c["details"]} if i < len(grp) and (c := grp[i])["details"]
                      and c["details"] not in (b.get("details") or "") else b for i, b in enumerate(out[k])]
        else:
            out[k] = grp
    balls = [b for k in sorted(out, reverse=True) for b in reversed(out[k])][:30]
    cb_top = max(by) if by else -1
    ci_top = max(cig)
    snap = {**cb, "balls": balls}
    if ci_top > cb_top:                               # Cricinfo is ahead: its score, batters and bowlers are newer
        snap.update(_live(ci))
        if log:
            log(f"  Cricinfo ahead: {ci_top} (Cricbuzz {cb_top if cb_top >= 0 else '-'})")
    return snap


def _live(ci: dict) -> dict:
    out = {"score": ci["score"], "batsmen": ci["batsmen"], "bowlers": ci["bowlers"]}
    if ci.get("crr"):
        out["crr"] = ci["crr"]
    if ci.get("runs_required") is not None:
        out["runs_required"] = ci["runs_required"]
    return out
