"""Short builder (cricket, 2026-12-03): build one 9:16 Short / Reel from a finished match, part by part.

The page (Make from a match -> Build a Short) loads a match, gets a suggested running order, and lets the user swap each
part's template, pick its moment (which wicket, which batter...), change its time, reorder or delete it. Render stitches
the parts into one vertical video with the Remotion "Cricket" comp (the NZ vs IND recap look the user liked), music only,
and writes posting.txt (YouTube Shorts) and reels.txt (Instagram) with search-friendly titles.

Data only (Cricinfo ball by ball + the Cricbuzz scorecard and match page): no stream footage, no replays, no rope effects.
"""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path

import requests

FPS = 30

# id -> (name, default seconds, what it shows). The order here is the gallery order on the page.
TEMPLATES = {
    "intro":   ("Venue & date", 3.0, "Series, ground and date"),
    "toss":    ("Toss", 2.8, "Who won the toss and chose what"),
    "xi":      ("Playing XIs", 3.6, "Both elevens side by side"),
    "start":   ("The start", 2.4, "The first six (or four) of the match"),
    "phase":   ("Innings rail", 3.2, "Score climbing through a phase, with wickets and 50s marked"),
    "wicket":  ("Wicket", 4.4, "Bowled / caught / edged: the batter, the fielder's spot on the field"),
    "batter":  ("Top batter", 3.2, "Runs, balls, fours and sixes"),
    "bowling": ("Bowling card", 3.4, "An innings' best bowlers, the star highlighted"),
    "worm":    ("The race", 3.4, "Both innings over by over"),
    "stats":   ("Match stats", 2.8, "Sixes, fours, best stand, margin"),
    "mom":     ("Player of the match", 3.0, "The award winner's numbers"),
    "result":  ("Result", 3.2, "Who won, both totals and a question for the comments"),
}
LENGTHS = (30, 60, 90)


# ---------------------------------------------------------------------------------------------- loading a match
def _page_facts(url: str) -> dict:
    """Toss and player of the match from the Cricbuzz match page (not in the ball-by-ball)."""
    from .live.cricbuzz import HEADERS
    try:
        t = requests.get(url, headers=HEADERS, timeout=20).text.replace('\\"', '"')
    except Exception:  # noqa: BLE001 - the Short still works without these two cards
        return {}
    out = {}
    m = re.search(r'"tossWinnerName":"([^"]+)","decision":"(\w+)"', t)
    if m:
        out["toss"] = {"won": m.group(1), "chose": "bowl" if m.group(2).lower().startswith("bowl") else "bat"}
    m = re.search(r'"playersOfTheMatch":\[\{.*?"fullName":"([^"]+)".*?"battingSummary":"([^"]*)","bowlingSummary":"([^"]*)"', t)
    if m:
        out["mom"] = {"name": m.group(1), "bat": m.group(2), "bowl": m.group(3)}
    return out


def _info(url: str) -> dict:
    """Teams, series, venue... for a finished match. Cricbuzz's page parser returns an empty info for finished matches
    (2026-12-03), so it's rebuilt here from the page's own JSON (the live code is locked and isn't touched)."""
    from .live.cricbuzz import HEADERS
    mid = (re.search(r"/(\d{4,})/", url) or [None, ""])[1]
    t = requests.get(url, headers=HEADERS, timeout=20).text.replace('\\"', '"')
    g = lambda pat: (re.search(pat, t) or [None, None])[1]
    a, b = g(rf'"matchId":{mid},"team1":"([^"]+)"'), g(rf'"matchId":{mid},"team1":"[^"]+","team2":"([^"]+)"')
    names = {}
    for m in re.finditer(r'"teamId":\d+,"teamName":"([^"]+)","teamSName":"([^"]+)"', t):
        names.setdefault(m.group(2), m.group(1))
    if not (a and b):
        return {}
    from .live import cricbuzz
    listed = next((x for x in cricbuzz.matches(recent=True) if str(x.get("id")) == mid), {})
    full = (listed.get("title") or "").split(" vs ")
    teams = {a: names.get(a) or (full[0] if len(full) == 2 else a), b: names.get(b) or (full[1] if len(full) == 2 else b)}
    start = g(rf'"matchId":{mid},"matchDescription":"[^"]*","matchFormat":"\w+","matchType":"\w+","complete":\w+,"domestic":\w+,"matchStartTimestamp":(\d+)')
    return {"teams": teams, "series": listed.get("series") or g(r'"title":"([^"]+)","href":"/cricket-series/') or "",
            "format": listed.get("format") or g(rf'"matchId":{mid},"matchDescription":"[^"]*","matchFormat":"(\w+)"') or "",
            "desc": listed.get("desc") or g(rf'"matchId":{mid},"matchDescription":"([^"]+)"') or "",
            "venue": (re.search(r'title="Venue[^"]*">([^<]+)<', t) or [None, ""])[1],
            "city": "", "start": listed.get("start") or (int(start) // 1000 if start else None)}


def _event(url: str, info: dict) -> tuple[tuple[str, str], list, dict] | None:
    """Cricinfo's id, balls and batting hands for exactly this match. Its day lists fail now and then, and the plain lookup then slides on to the next
    match between the same teams (2026-12-04), so a match only counts when its batters' runs agree with this scorecard."""
    from .live import cricbuzz, espn
    want = {(c["innings"], b["name"].split()[-1].lower(), int(b["r"])) for c in cricbuzz.scorecard(url) for b in c["bat"] if str(b["r"]).isdigit()}
    names, start = list((info.get("teams") or {}).values()), info.get("start")
    if len(names) < 2 or not want:
        return None

    def retry(f, n=4):
        for k in range(n):
            try:
                return f()
            except (requests.RequestException, KeyError, ValueError):
                time.sleep(1 + 2 * k)
        return None

    def same(hit):
        got, items = {}, retry(espn.Espn(*hit).all_items) or []
        for b in map(espn._ball, items):
            k = (b.get("period"), (b.get("batsman") or "?").split()[-1].lower())
            got[k] = got.get(k, 0) + (b.get("runs") or 0)
        have = {(*k, v) for k, v in got.items()}
        if sum(w in have for w in want) < .7 * len(want):
            return None
        return hit, items, {n: x["hand"] for n, x in (retry(espn.Espn(*hit).roster) or {}).items()}
    seen = []
    for k in (0, -1, 1, 2, -2, 3, -3, 4, -4, 5, -5):
        day = time.strftime("%Y%m%d", time.gmtime(start + k * 86400)) if start else None
        hit = retry(lambda: espn.find_event(*names[:2], dates=day), 2)
        if hit and hit not in seen:
            seen.append(hit)
            if r := same(hit):
                return r
        if not start:
            break
    for league, ev in list(seen):                       # a series' matches have neighbouring ids
        for k in (1, -1, 2, -2, 3, -3, 4, -4):
            hit = (league, str(int(ev) + k))
            if hit not in seen:
                seen.append(hit)
                if r := same(hit):
                    return r
    return None


def _balls(url: str) -> dict:
    """cricket_replay.match_balls with the match info filled in, in its own process (it patches cricbuzz.fetch)."""
    import subprocess
    import sys
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "m.json"
        r = subprocess.run([sys.executable, "-m", "videolab.cricket_builder", "balls", url, str(out)],
                           capture_output=True, text=True, timeout=900, cwd=Path(__file__).resolve().parent.parent)
        if not out.exists():
            raise ValueError((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "Couldn't read the match.")
        return json.loads(out.read_text())


def _how(txt: str) -> dict:
    t = (txt or "").replace("(sub)", "").strip()
    if t.startswith(("c and b", "c & b")):
        return {"how": "caught", "fielder": t.split(" b ")[-1].strip()}
    if t.startswith("c "):
        return {"how": "caught", "fielder": re.sub(r"^c\s+", "", t).split(" b ")[0].strip()}
    if t.startswith("st "):
        return {"how": "stumped", "fielder": t[3:].split(" b ")[0].strip()}
    if t.startswith("lbw"):
        return {"how": "lbw"}
    if t.startswith("b "):
        return {"how": "bowled"}
    return {"how": "run out" if "run out" in t else "out"}


def load(url: str) -> dict:
    """Everything the templates need, for a finished limited-overs match (int keys; use load_cached for the page)."""
    mid = (re.search(r"/(\d{4,})/", url) or [None, "x"])[1]
    from .cricket_thumb import colours
    from .live import cricbuzz
    m = _balls(url)
    card = cricbuzz.scorecard(url)
    facts = _page_facts(url)
    info, order = m["info"], m["order"]
    inns = {str(k): v for k, v in m["innings"].items()}
    if len(inns) < 2 or "TEST" in str(info.get("format") or "").upper():
        raise ValueError("The builder needs a finished T20 or ODI match with both innings.")
    names = m["teams"]
    code_of = {v.lower(): k for k, v in names.items()}
    teams = {}
    for code, name in names.items():
        c1, c2 = colours(code)
        teams[code] = {"short": code, "name": name, "color": c1, "accent": c2}
    cards = {c["innings"]: c for c in card}
    balls = []
    for b in m["balls"]:
        i = int(b["inn"])
        d = b.get("dir") or {}
        balls.append({"inn": i, "over": int(b["over_number"]), "runs": int(b["runs"] or 0), "bat": b["batsman"],
                      "bowl": b["bowler"], "after": b["after"][0], "angle": d.get("angle"), "deep": bool(d.get("deep")),
                      "w": bool(b["is_wicket"]), "extra": bool(b.get("extras")), "illegal": bool({"wide", "noball"} & set(b.get("extras") or {})), "bs": b.get("bat_score") or [0, 0],
                      "text": b.get("text_full") or b.get("text") or ""})
    maxo = max(1, (m.get("max_balls") or 120) // 6)
    tot = {}
    for i in (1, 2):
        x = inns[str(i)]
        tot[i] = {"bat": x["bat"], "runs": x["runs"], "wkts": x["wkts"],
                  "overs": str(maxo) if x["legal"] >= maxo * 6 else f"{x['legal'] // 6}.{x['legal'] % 6}"}

    def after(i, over):
        last = [b for b in balls if b["inn"] == i and b["over"] < over]
        return last[-1]["after"] if last else "0/0"

    toss = facts.get("toss")
    if toss:
        toss["won"] = code_of.get(toss["won"].lower(), toss["won"])
    xi = {}
    for i in (1, 2):
        c = cards.get(i) or {}
        xi[tot[i]["bat"]] = [b["name"] for b in c.get("bat", [])] + [re.sub(r"\s*\((c|wk|c & wk)\)\s*", "", y) for y in c.get("yet", [])]
    winner = tot[1]["bat"] if tot[1]["runs"] > tot[2]["runs"] else tot[2]["bat"] if tot[2]["runs"] > tot[1]["runs"] else None
    if winner == tot[1]["bat"]:
        margin = f"{tot[1]['runs'] - tot[2]['runs']} runs"
    elif winner:
        margin = f"{10 - tot[2]['wkts']} wickets"
    else:
        margin = "tie"
    pp, mid_o = (6, 15) if maxo <= 20 else (10, 40)
    return {
        "url": url, "id": mid, "teams": teams, "order": order,
        "series": str(info.get("series") or ""), "desc": str(info.get("desc") or ""), "format": str(info.get("format") or ""),
        "venue": info.get("venue") or "", "city": info.get("city") or "",
        "date": time.strftime("%-d %b %Y", time.localtime(info["start"])) if info.get("start") else "",
        "maxo": maxo, "pp": pp, "mid": mid_o, "toss": toss, "mom": facts.get("mom"), "xi": xi, "totals": tot,
        "phase": {i: {"pp": after(i, pp + 1), "mid": after(i, mid_o + 1), "end": f"{tot[i]['runs']}/{tot[i]['wkts']}"} for i in (1, 2)},
        "worm": {i: [int(after(i, o + 1).split("/")[0]) for o in range(0, maxo + 1)] for i in (1, 2)},
        "card": {i: cards.get(i) or {"bat": [], "bowl": []} for i in (1, 2)},
        "hows": {f"{i}|{b['name']}": {**_how(b["how"]), "detail": b["how"].replace("(sub)", "")}
                 for i in (1, 2) for b in (cards.get(i) or {}).get("bat", []) if b.get("out")},
        "winner": winner, "margin": margin, "balls": balls, "hands": m.get("hands") or {},
    }


def load_cached(url: str, cache: Path) -> dict:
    cache.mkdir(parents=True, exist_ok=True)
    mid = (re.search(r"/(\d{4,})/", url) or [None, "x"])[1]
    f = cache / f"{mid}.json"
    if f.exists() and time.time() - f.stat().st_mtime < 6 * 3600:
        return json.loads(f.read_text())
    f.write_text(json.dumps(load(url), ensure_ascii=False))
    return json.loads(f.read_text())        # same shape (string keys) whether cached or fresh


# ---------------------------------------------------------------------------------------------- helpers
def _nm(n: str) -> str:
    p = n.split()
    return f"{p[0][0]} {' '.join(p[1:])}" if len(p) > 1 else n


def _pos(a) -> str:
    if a is None:
        return "mid-on"
    zones = [(-3.2, -2.2, "third man"), (-2.2, -1.75, "first slip"), (-1.75, -1.35, "keeper"), (-1.35, -0.4, "fine leg"),
             (-0.4, 0.25, "square leg"), (0.25, 0.95, "midwicket"), (0.95, 1.5, "mid-on"), (1.5, 1.65, "bowler"),
             (1.65, 2.2, "mid-off"), (2.2, 2.75, "cover"), (2.75, 3.3, "point")]
    while a > math.pi:
        a -= 2 * math.pi
    return next((z for lo, hi, z in zones if lo <= a < hi), "point")


def _r(s: str) -> int:
    return int(s.split("/")[0])


def _w(s: str) -> int:
    return int(s.split("/")[1]) if "/" in s else 0


def _tot(d, i):
    return d["totals"][str(i)]


def _marks(d, i, lo, hi):
    out = []
    for b in d["balls"]:
        if b["inn"] != i or not (lo < _r(b["after"]) <= hi):
            continue
        before = b["bs"][0] - b["runs"]
        for mk in (50, 100):
            if before < mk <= b["bs"][0]:
                out.append({"score": _r(b["after"]), "kind": "milestone", "label": f"{_nm(b['bat'])} {mk}", "sub": f"{b['bs'][1]} balls"})
        if b["w"]:
            out.append({"score": _r(b["after"]), "kind": "wicket", "label": f"{_nm(b['bat'])} {b['bs'][0]}", "sub": b["after"]})
    return out


def _card(d, i):
    return d["card"].get(str(i)) or {"bat": [], "bowl": []}


# ---------------------------------------------------------------------------------------------- choices per template
def choices(d: dict, tpl: str) -> list[dict]:
    """The moments a template can show, for the page's picker: [{v, label}]. Empty = not possible for this match."""
    t1, t2 = _tot(d, 1)["bat"], _tot(d, 2)["bat"]
    if tpl == "wicket":
        out = []
        for b in d["balls"]:
            if b["w"]:
                h = d["hows"].get(f"{b['inn']}|{b['bat']}") or {}
                out.append({"v": f"{b['inn']}|{b['bat']}", "label": f"{b['bat']} {b['bs'][0]} ({b['bs'][1]}) · {h.get('how', 'out')} · {b['after']}"})
        return out
    if tpl == "phase":
        lab = {"pp": f"Powerplay (1–{d['pp']})", "mid": f"Middle overs ({d['pp'] + 1}–{d['mid']})", "death": f"Death overs ({d['mid'] + 1}–{d['maxo']})", "all": "Whole innings"}
        return [{"v": f"{i}|{k}", "label": f"{d['teams'][_tot(d, i)['bat']]['name']} · {lab[k]}"} for i in (1, 2) for k in ("pp", "mid", "death", "all")]
    if tpl == "batter":
        rows = [(i, b) for i in (1, 2) for b in _card(d, i)["bat"]]
        rows.sort(key=lambda x: -int(x[1]["r"] or 0))
        return [{"v": f"{i}|{b['name']}", "label": f"{b['name']} {b['r']} ({b['b']}) · {_tot(d, i)['bat']}"} for i, b in rows[:8]]
    if tpl == "bowling":
        return [{"v": str(i), "label": f"{d['teams'][t2 if i == 1 else t1]['name']} bowling ({d['teams'][_tot(d, i)['bat']]['name']} innings)"} for i in (1, 2)]
    if tpl == "start":
        return [{"v": str(i), "label": f"{d['teams'][_tot(d, i)['bat']]['name']}'s first boundary"} for i in (1, 2)]
    if tpl == "toss":
        return [{"v": "", "label": "Toss"}] if d.get("toss") else []
    if tpl == "mom":
        return [{"v": "", "label": d["mom"]["name"]}] if d.get("mom") else []
    if tpl == "xi":
        return [{"v": "", "label": "Both XIs"}] if all(len(v) >= 11 for v in d["xi"].values()) else []
    return [{"v": "", "label": TEMPLATES[tpl][0]}]


# ---------------------------------------------------------------------------------------------- a part -> a Remotion scene
def scene(d: dict, part: dict) -> dict:
    tpl, v = part["tpl"], str(part.get("v") or "")
    T = d["teams"]
    t1, t2 = _tot(d, 1)["bat"], _tot(d, 2)["bat"]
    head = (part.get("head") or "").strip()
    if tpl == "intro":
        s = {"type": "intro", "kicker": re.sub(r",?\s*20\d\d(-\d\d)?", "", d["series"]).upper()[:40] or "MATCH",
             "headline": (d["venue"].split(",")[0][:34] + (f", {d['city']}" if d["city"] and d["city"] not in d["venue"] else ""))
             if d["venue"] else f"{T[t1]['name']} vs {T[t2]['name']}", "sub": " · ".join(x for x in (d["desc"].split(",")[0], d["date"]) if x)}
    elif tpl == "toss":
        tw = d["toss"]
        s = {"type": "toss", "kicker": "TOSS", "toss": tw, "headline": f"{T.get(tw['won'], {}).get('name', tw['won'])} won the toss", "sub": f"and chose to {tw['chose']}"}
    elif tpl == "xi":
        s = {"type": "xi", "kicker": "PLAYING XI", "xi": [{"team": c, "players": d["xi"][c][:11]} for c in (t1, t2)]}
    elif tpl == "start":
        i = int(v or 1)
        b = next((x for x in d["balls"] if x["inn"] == i and x["runs"] == 6), None) or next((x for x in d["balls"] if x["inn"] == i and x["runs"] == 4), None)
        if not b:
            raise ValueError("no boundary")
        s = {"type": "note", "icon": "🏏", "kicker": "THE START", "headline": f"{b['bat'].split()[-1]} hits a {'six' if b['runs'] == 6 else 'four'} in over {b['over']}", "sub": f"off {b['bowl']}"}
    elif tpl == "phase":
        i, k = (v.split("|") + ["all"])[:2] if v else ("1", "all")
        i = int(i)
        ph, tm = d["phase"][str(i)], _tot(d, i)["bat"]
        lo, hi, kick, end = {"pp": ("0/0", ph["pp"], f"POWERPLAY · OVERS 1–{d['pp']}", ph["pp"]),
                             "mid": (ph["pp"], ph["mid"], f"MIDDLE OVERS · {d['pp'] + 1}–{d['mid']}", ph["mid"]),
                             "death": (ph["mid"], ph["end"], f"DEATH OVERS · {d['mid'] + 1}–{d['maxo']}", ph["end"]),
                             "all": ("0/0", ph["end"], f"THE CHASE · TARGET {_tot(d, 1)['runs'] + 1}" if i == 2 else f"{T[tm]['name'].upper()} INNINGS", ph["end"])}[k]
        mk = _marks(d, i, _r(lo), _r(end))
        if k == "all" and len(mk) > 7:
            mk = [x for x in mk if x["kind"] == "milestone"] + [x for x in mk if x["kind"] == "wicket"][-3:]
        s = {"type": "progress", "kicker": kick, "headline": f"{T[tm]['name']} {end}",
             "progress": {"team": tm, "startScore": _r(lo), "startWkts": _w(lo), "endScore": _r(end), "marks": mk}}
    elif tpl == "wicket":
        i, name = v.split("|", 1)
        i = int(i)
        b = next(x for x in d["balls"] if x["inn"] == i and x["w"] and x["bat"] == name)
        h = d["hows"].get(v) or {"how": "out"}
        how = h["how"] if h["how"] in ("caught", "stumped", "lbw", "bowled") else "caught"
        row = next((x for x in _card(d, i)["bat"] if x["name"] == name), None)
        txt = re.split(r"[.!]", re.sub(r"^.*?\bout\b[^,]*,\s*", "", b["text"], flags=re.I))[0].strip()
        detail = (txt[:1].upper() + txt[1:])[:46].rsplit(" ", 1)[0] if len(txt) > 46 else (txt[:1].upper() + txt[1:]) if txt else h.get("detail")
        pos = "keeper" if how == "stumped" or (how == "caught" and re.search(r"\b(keeper|edge[ds]? .*behind|gloves)\b", b["text"], re.I)) else _pos(b["angle"]) if how == "caught" else None
        s = {"type": "wicket", "kicker": "WICKET", "wicket": {
            "batter": name, "runs": f"{row['r']} ({row['b']})" if row else f"{b['bs'][0]} ({b['bs'][1]})", "how": how,
            "fielder": h.get("fielder"), "position": pos, "bowler": b["bowl"], "at": b["after"],
            "batting": _tot(d, i)["bat"], "bowling": t2 if i == 1 else t1, "detail": detail}}
    elif tpl == "batter":
        i, name = v.split("|", 1)
        i = int(i)
        b = next(x for x in _card(d, i)["bat"] if x["name"] == name)
        s = {"type": "player", "kicker": f"TOP BATTER · {_tot(d, i)['bat']}", "player": {
            "name": name, "team": _tot(d, i)["bat"], "value": int(b["r"]), "unit": "RUNS",
            "facts": [f"{b['b']} balls", f"{b['f']} fours", f"{b['s']} sixes"], "bars": []}}
    elif tpl == "bowling":
        i = int(v or 1)
        team = t2 if i == 1 else t1
        rows = sorted(_card(d, i)["bowl"], key=lambda r: (-int(r["w"]), int(r["r"])))[:5]
        s = {"type": "bowling", "kicker": f"{T[team]['name'].upper()}'S BOWLERS", "headline": f"{T[team]['name']}'s bowlers",
             "bowling": {"team": team, "rows": [{"name": r["name"], "o": r["o"], "m": int(r["m"]), "r": int(r["r"]), "w": int(r["w"]),
                                                  "highlight": k == 0} for k, r in enumerate(rows)]}}
    elif tpl == "worm":
        s = {"type": "worm", "kicker": "THE RACE", "headline": "Over by over",
             "worm": {"lines": [{"team": _tot(d, i)["bat"], "points": _wpts(d, i)} for i in (1, 2)]}}
    elif tpl == "stats":
        fours = sum(1 for b in d["balls"] if b["runs"] == 4 and not b["extra"])
        sixes = sum(1 for b in d["balls"] if b["runs"] == 6)
        s = {"type": "stats", "kicker": "MATCH STATS", "headline": f"{_tot(d, 1)['runs'] + _tot(d, 2)['runs']} runs in one game",
             "stats": [{"value": sixes, "label": "sixes"}, {"value": fours, "label": "fours"},
                       {"value": max(x["bs"][0] for x in d["balls"]), "label": "top score"}, {"value": d["margin"].split()[0], "label": d["margin"].split()[-1] if d["winner"] else "tie"}]}
    elif tpl == "mom":
        mo = d["mom"]
        bat = re.match(r"(\d+)\((\d+)\)", mo.get("bat") or "")
        bw = re.match(r"(\d+)-(\d+)", mo.get("bowl") or "")
        team = next((c for c, ps in d["xi"].items() if any(mo["name"].split()[-1] in p for p in ps)), t1)
        row = next((x for i in (1, 2) for x in _card(d, i)["bat"] if x["name"] == mo["name"]), None)
        if bat:
            facts = [f"{bat.group(2)} balls"] + ([f"{row['s']} sixes"] if row else []) + ([f"and {bw.group(1)}/{bw.group(2)} with the ball"] if bw and bw.group(1) != "0" else [])
            s = {"type": "player", "kicker": "PLAYER OF THE MATCH", "player": {"name": mo["name"], "team": team, "value": int(bat.group(1)), "unit": "RUNS", "facts": facts, "bars": []}}
        else:
            s = {"type": "player", "kicker": "PLAYER OF THE MATCH", "player": {"name": mo["name"], "team": team, "value": int(bw.group(1)) if bw else 0, "unit": "WICKETS", "facts": [f"for {bw.group(2)} runs" if bw else ""], "bars": []}}
    elif tpl == "result":
        n, unit = (d["margin"].split() + [""])[:2]
        win = d["teams"][d["winner"]]["name"].upper() if d["winner"] else ""
        a, b = _tot(d, 1), _tot(d, 2)
        top = max(((i, x) for i in (1, 2) for x in _card(d, i)["bat"]), key=lambda z: int(z[1]["r"] or 0), default=None)
        q = f"{top[1]['name'].split()[-1]}'s {top[1]['r']} or the bowlers: who won it?" if top else "Who was your player of the match?"
        s = {"type": "situation", "kicker": "RESULT", "big": {"value": int(n) if n.isdigit() else 0, "label": f"{unit.upper()} · {win} WIN" if win else "TIE"},
             "tiles": [{"value": f"{a['runs']}/{a['wkts']}" if a["wkts"] < 10 else str(a["runs"]), "label": T[a["bat"]]["name"], "icon": "🏏"},
                       {"value": f"{b['runs']}/{b['wkts']}" if b["wkts"] < 10 else str(b["runs"]), "label": f"{T[b['bat']]['name']}, {b['overs']} overs", "icon": "🎯"}],
             "question": q}
    else:
        raise ValueError(f"unknown template {tpl}")
    if head and "headline" in s:
        s["headline"] = head
    elif head:
        s["kicker"] = head.upper()
    return s


def _wpts(d, i):
    w = d["worm"][str(i)]
    if i == 2:                                 # stop the chase line where the chase ended
        last = max(b["over"] for b in d["balls"] if b["inn"] == 2) + 2
        w = w[:last]
    return w


# ---------------------------------------------------------------------------------------------- the suggested running order
def suggest(d: dict, length: int = 60) -> list[dict]:
    t1 = _tot(d, 1)["bat"]
    tb = {i: max(_card(d, i)["bat"], key=lambda b: int(b["r"] or 0), default=None) for i in (1, 2)}
    big_w = {i: f"{i}|{tb[i]['name']}" for i in (1, 2) if tb[i] and tb[i].get("out")}
    last_w = next((f"{b['inn']}|{b['bat']}" for b in reversed(d["balls"]) if b["w"] and b["inn"] == 2), None)
    p = []
    add = lambda tpl, v="": p.append({"tpl": tpl, "v": v, "secs": TEMPLATES[tpl][1]}) if choices(d, tpl) else None
    add("intro")
    if length >= 60:
        add("toss"); add("xi")
    add("start", "1")
    if length >= 60:
        add("phase", "1|pp"); add("phase", "1|mid")
    if 1 in big_w:
        add("wicket", big_w[1])
    add("phase", "1|death" if length >= 60 else "1|all")
    if tb[1]:
        add("batter", f"1|{tb[1]['name']}")
    if length >= 60:
        add("bowling", "1")
    add("phase", "2|all")
    w2 = big_w.get(2) or last_w
    if w2:
        add("wicket", w2)
    if length >= 60 and tb[2]:
        add("batter", f"2|{tb[2]['name']}")
    if length >= 60:
        add("bowling", "2")
    add("worm")
    if length >= 60:
        add("stats")
    add("mom")
    add("result")
    if length >= 90:                               # more wickets in the chase, before the race graph
        extra = [{"tpl": "wicket", "v": f"2|{b['bat']}", "secs": 4.2} for b in d["balls"] if b["inn"] == 2 and b["w"] and f"2|{b['bat']}" != w2][:4]
        at = next(k for k, x in enumerate(p) if x["tpl"] == "worm")
        p[at:at] = extra
    tot = sum(x["secs"] for x in p)
    k = min(1.0, (length - 1) / tot) if tot else 1
    for x in p:
        x["secs"] = round(max(2.0, x["secs"] * k), 1)
    return p


# ---------------------------------------------------------------------------------------------- titles (searchable, see memory)
def texts(d: dict) -> dict:
    from .youtube_live import LEAGUES
    T = d["teams"]
    t1, t2 = _tot(d, 1)["bat"], _tot(d, 2)["bat"]
    A, B = T[t1]["name"], T[t2]["name"]
    year = (re.search(r"20\d\d(-\d\d)?", d["series"]) or [time.strftime("%Y")])[0]
    tour = bool(re.search(r"\btour of\b", d["series"], re.I))
    series = re.sub(r",?\s*20\d\d(-\d\d)?", "", d["series"]).strip()
    league = "" if tour else next((n for pat, n in LEAGUES if re.search(pat, d["series"], re.I)), series if len(series) <= 28 else "")
    big = re.search(r"final|semi|qualifier|eliminator", d["desc"], re.I)
    lg = f"{league} {year}" if league else f"{d['desc']} {year}"
    title = f"{A} vs {B} Highlights | {lg}{' ' + d['desc'] if big and d['desc'] not in lg else ''} #shorts"
    if len(title) > 100:
        title = f"{t1} vs {t2} Highlights | {lg} #shorts"
    res = f"{T[d['winner']]['name']} won by {d['margin']}" if d["winner"] else "Match tied"
    a, b = _tot(d, 1), _tot(d, 2)
    tag = lambda x: "#" + re.sub(r"[^A-Za-z0-9]", "", x)
    hs = [tag(f"{t1}v{t2}"), tag(league) if league else "", "#CricketHighlights", "#Cricket", "#Shorts"]
    desc = (f"{A} vs {B} highlights, {d['desc']}{', ' + series + ' ' + year if series else ''}. {res}.\n"
            f"{A} {a['runs']}/{a['wkts']} · {B} {b['runs']}/{b['wkts']} ({b['overs']} ov)\n\n"
            "Who was your player of the match? Tell us in the comments!")
    return {"title": title, "description": desc, "yt": [h for h in hs if h],
            "ig": [h for h in hs if h and h != "#Shorts"] + ["#Reels", "#CricketReels", tag(A), tag(B)]}


# ---------------------------------------------------------------------------------------------- render
def render(d: dict, parts: list[dict], out_dir: Path, cfg: dict, look: str = "navy", music_on: bool = True, log=print) -> Path:
    from . import music
    from .cricket import _voice_cfg
    from .story import _publish, render_video, slug
    t, scenes = 0, []
    for k, p in enumerate(parts):
        if p.get("tpl") not in TEMPLATES:
            continue
        try:
            sc = scene(d, p)
        except Exception as e:  # noqa: BLE001 - skip a part that can't be drawn, say so
            log(f"  skipped part {k + 1} ({TEMPLATES[p['tpl']][0]}): {e}")
            continue
        n = int(max(1.5, min(12.0, float(p.get("secs") or TEMPLATES[p["tpl"]][1]))) * FPS)
        scenes.append({**sc, "from": t, "duration": n})
        t += n
    if not scenes:
        raise ValueError("No parts to render.")
    T = d["teams"]
    t1, t2 = _tot(d, 1)["bat"], _tot(d, 2)["bat"]
    yr = (re.search(r"20\d\d", d["series"]) or [""])[0]
    from .youtube_live import LEAGUES
    league = next((n for pat, n in LEAGUES if re.search(pat, d["series"], re.I)), "")
    props = {"lang": "en", "vertical": True, "durationInFrames": t + int(0.4 * FPS),
             "header": f"{t1} vs {t2}{' · ' + league + ' ' + yr if league else ''}", "handle": (cfg.get("channel") or {}).get("handle"),
             "accent": "#facc15", "teams": T, "look": look, "scenes": scenes, "narration": [], "sfx": [], "music": None,
             "captions": [], "showCaptions": False}
    base = out_dir
    n = 2
    while any(out_dir.glob("*.mp4")):              # never write over an earlier Short
        out_dir = base.with_name(f"{base.name}-v{n}")
        n += 1
    out_dir.mkdir(parents=True, exist_ok=True)
    work = out_dir / "work"
    (work / "public").mkdir(parents=True, exist_ok=True)
    if music_on:
        picks = music.pick(cfg, d["id"] + str(len(parts)))
        if picks:
            mc = cfg.get("music") or {}
            props["music"] = {"src": _publish(picks[0], work / "public"), "volume": float(mc.get("volume", 0.18)) * 1.6, "duck": float(mc.get("duck", 0.06))}
            log(f"  music: {picks[0].stem}")
    log(f"▶ rendering {len(scenes)} parts, {t / FPS:.1f}s, 9:16…")
    tx = texts(d)
    out = out_dir / (slug(tx["title"].replace("#shorts", ""), 70) + ".mp4")
    render_video(props, out, work, _voice_cfg(cfg), "short", log, comp="Cricket", scale4k=False)
    (out_dir / "posting.txt").write_text(f"{out.name}\nTITLE: {tx['title']}\n{tx['description']}\n{' '.join(tx['yt'])}\n", encoding="utf-8")
    (out_dir / "reels.txt").write_text(f"{out.name}\n{tx['title'].replace(' #shorts', '')}\n\n{tx['description']}\n\n{' '.join(tx['ig'])}\n", encoding="utf-8")
    (out_dir / "parts.json").write_text(json.dumps({"url": d["url"], "look": look, "parts": parts}, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "match.json").write_text(json.dumps({"title": f"{T[t1]['name']} vs {T[t2]['name']}", "style": "built short", "url": d["url"]}), encoding="utf-8")
    import shutil
    shutil.rmtree(work, ignore_errors=True)
    log(f"✔ {out.name}")
    return out_dir


if __name__ == "__main__":        # python -m videolab.cricket_builder balls <url> <out.json>
    import sys
    if sys.argv[1:2] == ["balls"]:
        from . import cricket_replay
        from .live import cricbuzz
        url, out = sys.argv[2], Path(sys.argv[3])
        info = _info(url)
        real = cricbuzz.fetch

        def fetch(u, timeout=20):
            s = real(u, timeout)
            if not (s.get("info") or {}).get("teams") and info:
                s["info"] = {**info, **{k: v for k, v in (s.get("info") or {}).items() if v}}
                s["match_title"] = s.get("match_title") or " vs ".join(info["teams"].values())
            return s
        cricbuzz.fetch = fetch
        from .live import espn
        ev = _event(url, info)
        espn.find_any = lambda *a, **k: ev and ev[0]
        if ev:
            espn.Espn.all_items = lambda self, timeout=10: ev[1]
        m = cricket_replay.match_balls(url)
        if ev:
            m["hands"] = ev[2]
            its = [x for x in ev[1] if espn._ball(x).get("period")]
            if len(its) == len(m["balls"]):             # Cricinfo's own running score: adding up the balls can be a run out
                for b, x in zip(m["balls"], its):
                    inn = x.get("innings") or {}
                    if inn.get("runs") is not None:
                        b["after"] = [f"{inn['runs']}/{inn.get('wickets') or 0}", *list(b["after"])[1:]]
                        m["innings"][b["inn"]].update(runs=inn["runs"], wkts=inn.get("wickets") or 0)
        if m.get("source") != "cricinfo":
            sys.exit("Cricinfo's ball-by-ball for this match isn't available, and Cricbuzz's alone gives wrong totals.")
        out.write_text(json.dumps(m, ensure_ascii=False, default=str))
