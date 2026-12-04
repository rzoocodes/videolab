"""Cricket history from Cricsheet (https://cricsheet.org): free ball-by-ball data for international matches and the IPL,
under the Open Data Commons Attribution licence. Videos made from it credit "Ball-by-ball data: Cricsheet.org".

The archives (zip files, about 70 MB) are downloaded once into projects/cricket/data/cricsheet and read straight from the
zips (never unpacked). A small index (one line per match) makes search instant.

  search("india sri lanka 2011 final")     -> matches
  facts(match_id)                          -> (name, facts text) for one match, for the highlights writer
  story_facts(team, event, season)         -> (name, facts text) for a team's whole tournament ("How India won ...")
"""
from __future__ import annotations

import json
import re
import threading
import time
import zipfile
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "projects" / "cricket" / "data" / "cricsheet"
ARCHIVES = {"odis": "One-day internationals", "tests": "Tests", "t20s": "T20 internationals", "ipl": "IPL"}
URL = "https://cricsheet.org/downloads/{}_json.zip"
INDEX = DIR / "index.json"
CREDIT = "Ball-by-ball data: Cricsheet.org"

ALIASES = {
    "ind": "india", "sl": "sri lanka", "aus": "australia", "eng": "england", "pak": "pakistan", "sa": "south africa",
    "rsa": "south africa", "nz": "new zealand", "wi": "west indies", "ban": "bangladesh", "afg": "afghanistan",
    "zim": "zimbabwe", "ire": "ireland", "ned": "netherlands", "sco": "scotland", "uae": "united arab emirates",
    "csk": "chennai super kings", "mi": "mumbai indians", "rcb": "royal challengers", "kkr": "kolkata knight riders",
    "srh": "sunrisers hyderabad", "dc": "delhi capitals", "rr": "rajasthan royals", "pbks": "punjab kings",
    "gt": "gujarat titans", "lsg": "lucknow super giants", "wc": "world cup", "cwc": "world cup", "t20wc": "t20 world cup",
    "semi": "semi final", "semis": "semi final", "sf": "semi final", "qf": "quarter final", "quarter": "quarter final",
}
_state = {"busy": False, "error": None, "progress": ""}
_cache: dict = {}


# ---------------------------------------------------------------- download + index
def status() -> dict:
    idx = _index() if INDEX.exists() else []
    return {"ready": bool(idx), "matches": len(idx), "busy": _state["busy"], "error": _state["error"], "progress": _state["progress"],
            "archives": [k for k in ARCHIVES if (DIR / f"{k}_json.zip").exists()]}


def sync_async() -> None:
    """Download (or refresh) the archives and rebuild the index in the background."""
    if _state["busy"]:
        return
    _state.update(busy=True, error=None, progress="starting…")

    def run():
        try:
            sync(log=lambda s: _state.update(progress=s))
        except Exception as e:  # noqa: BLE001
            _state["error"] = str(e)[:300]
        finally:
            _state["busy"] = False
    threading.Thread(target=run, daemon=True).start()


def sync(log=print) -> int:
    import requests
    DIR.mkdir(parents=True, exist_ok=True)
    for k, label in ARCHIVES.items():
        dest = DIR / f"{k}_json.zip"
        log(f"downloading {label}…")
        tmp = dest.with_suffix(".part")
        with requests.get(URL.format(k), stream=True, timeout=60, headers={"User-Agent": "VideoLab"}) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        with zipfile.ZipFile(tmp) as z:          # make sure it's a whole archive before replacing the old one
            if z.testzip() is not None:
                raise SystemExit(f"The {label} download is damaged; try again.")
        tmp.replace(dest)
    return build_index(log)


def build_index(log=print) -> int:
    rows = []
    for k in ARCHIVES:
        zp = DIR / f"{k}_json.zip"
        if not zp.exists():
            continue
        log(f"indexing {ARCHIVES[k]}…")
        with zipfile.ZipFile(zp) as z:
            for name in z.namelist():
                if not name.endswith(".json"):
                    continue
                try:
                    i = json.loads(z.read(name))["info"]
                except (ValueError, KeyError):
                    continue
                ev = i.get("event") or {}
                women = i.get("gender") == "female"        # Cricsheet calls both sides "India"; keep them apart
                rows.append({"id": name[:-5], "a": k, "date": (i.get("dates") or [""])[0],
                             "teams": [t + " Women" if women and not t.endswith("Women") else t for t in i.get("teams") or []],
                             "type": i.get("match_type") or "", "event": ev.get("name") or "", "stage": str(ev.get("stage") or ""),
                             "no": ev.get("match_number"), "season": str(i.get("season") or ""), "venue": i.get("venue") or "",
                             "city": i.get("city") or "", "result": _result(i, women), "pom": i.get("player_of_match") or []})
    rows.sort(key=lambda r: r["date"], reverse=True)
    INDEX.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    _cache.pop("index", None)
    log(f"ready: {len(rows)} matches")
    return len(rows)


def _index() -> list[dict]:
    if "index" not in _cache or _cache.get("index_mtime") != INDEX.stat().st_mtime:
        _cache["index"] = json.loads(INDEX.read_text(encoding="utf-8"))
        _cache["index_mtime"] = INDEX.stat().st_mtime
    return _cache["index"]


def _result(i: dict, women: bool = False) -> str:
    o = i.get("outcome") or {}
    if o.get("winner") and women and not o["winner"].endswith("Women"):
        o = {**o, "winner": o["winner"] + " Women"}
    if o.get("winner"):
        by = o.get("by") or {}
        how = " and ".join(f"{v} {k if v != 1 else k.rstrip('s')}" for k, v in by.items()) or ""
        return f"{o['winner']} won" + (f" by {how}" if how else "") + (f" ({o['method']})" if o.get("method") else "") + \
            (" (super over)" if o.get("eliminator") else "")
    return {"tie": "Match tied", "no result": "No result", "draw": "Match drawn"}.get(o.get("result", ""), o.get("result", "") or "")


def label(r: dict) -> str:
    stage = r["stage"] or (f"Match {r['no']}" if r.get("no") else "")
    return f"{' vs '.join(r['teams'])} · {r['event'] or r['type']}{' · ' + stage if stage else ''} · {r['date']} · {r['result']}"


def _load(match_id: str) -> dict:
    r = next((x for x in _index() if x["id"] == str(match_id)), None)
    if not r:
        raise SystemExit("That match isn't in the history data.")
    with zipfile.ZipFile(DIR / f"{r['a']}_json.zip") as z:
        return json.loads(z.read(f"{r['id']}.json"))


# ---------------------------------------------------------------- search
def _words(q: str) -> list[str]:
    q = re.sub(r"[^a-z0-9 ]", " ", (q or "").lower())
    out = []
    for w in q.split():
        out += ALIASES.get(w, w).split()
    return [w for w in out if w not in ("vs", "v", "the", "match", "of", "in", "and", "cricket", "how", "won", "between")]


def search(q: str, limit: int = 20) -> list[dict]:
    """Matches whose teams, event, stage, venue or year fit the words (all words must fit somewhere)."""
    ws = _words(q)
    if not ws:
        return []
    hits = []
    for r in _index():
        hay = " ".join([*r["teams"], r["event"], r["stage"], r["venue"], r["city"], r["date"][:4], r["season"], r["type"]]).lower()
        hay = hay.replace("-", " ")
        if all(w in hay for w in ws):
            score = sum(3 for w in ws if any(w in t.lower() for t in r["teams"])) + (5 if "final" in ws and r["stage"].lower() == "final" else 0)
            hits.append((score, r["date"], r))
    hits.sort(key=lambda h: (h[0], h[1]), reverse=True)
    return [{**h[2], "label": label(h[2])} for h in hits[:limit]]


def stories(team: str) -> list[dict]:
    """Tournaments and series this team played: event, season, matches, and how it ended for them."""
    t = _team(team)
    groups: "OrderedDict[tuple, list]" = OrderedDict()
    for r in _index():
        if t in r["teams"] and r["event"]:
            groups.setdefault((r["event"], r["season"]), []).append(r)
    out = []
    big = re.compile(r"world cup|champions trophy|asia cup|premier league|world test championship|ashes|border-gavaskar", re.I)
    for (ev, season), rs in groups.items():
        rs.sort(key=lambda r: r["date"])
        won = sum(1 for r in rs if r["result"].startswith(f"{t} won"))
        last = rs[-1]
        out.append({"team": t, "event": ev, "season": season, "matches": len(rs), "won": won,
                    "last": f"{last['stage'] or 'last match'}: {last['result']}",
                    "champion": last["stage"].lower() == "final" and last["result"].startswith(f"{t} won"),
                    "big": bool(big.search(ev))})
    out.sort(key=lambda s: (not s["big"], -int(re.sub(r"\D", "", s["season"][:4]) or 0)))
    return out


def teams() -> list[str]:
    seen: dict[str, int] = {}
    for r in _index():
        for t in r["teams"]:
            seen[t] = seen.get(t, 0) + 1
    return [t for t, _ in sorted(seen.items(), key=lambda kv: -kv[1])]


def _team(name: str) -> str:
    n = ALIASES.get(name.lower().strip(), name.lower().strip())
    for t in teams():
        if t.lower() == n:
            return t
    for t in teams():
        if n in t.lower():
            return t
    raise SystemExit(f"No team called {name!r} in the history data.")


# ---------------------------------------------------------------- facts
def _how(w: dict, bowler: str) -> str:
    k = w.get("kind", "")
    f = ", ".join(x.get("name", "") for x in w.get("fielders") or [] if x.get("name"))
    return {"caught": f"c {f} b {bowler}", "bowled": f"b {bowler}", "lbw": f"lbw b {bowler}", "stumped": f"st {f} b {bowler}",
            "caught and bowled": f"c & b {bowler}", "run out": f"run out ({f})" if f else "run out",
            "hit wicket": f"hit wicket b {bowler}"}.get(k, k)


def _cards(d: dict) -> list[dict]:
    cards = []
    for n, inn in enumerate(d.get("innings") or [], 1):
        if inn.get("super_over"):
            continue
        I = {"n": n, "team": inn["team"], "runs": 0, "wkts": 0, "legal": 0, "bat": OrderedDict(), "bowl": OrderedDict(),
             "fow": [], "moments": [], "parts": [], "part": [0, 0], "target": (inn.get("target") or {}).get("runs"),
             "declared": inn.get("declared", False)}
        for o in inn.get("overs") or []:
            ball = 0
            for b in o.get("deliveries") or []:
                ex = b.get("extras") or {}
                legal = not ({"wides", "noballs"} & set(ex))
                if legal:
                    ball += 1
                ov = f"{o['over']}.{ball if legal else ball + 1}"
                r = b["runs"]
                I["runs"] += r["total"]; I["part"][0] += r["total"]
                if legal:
                    I["legal"] += 1; I["part"][1] += 1
                bt = I["bat"].setdefault(b["batter"], {"r": 0, "b": 0, "4": 0, "6": 0, "out": "not out"})
                before = bt["r"]
                bt["r"] += r["batter"]
                if "wides" not in ex:
                    bt["b"] += 1
                if r["batter"] == 4 and not r.get("non_boundary"):
                    bt["4"] += 1
                if r["batter"] == 6:
                    bt["6"] += 1
                bw = I["bowl"].setdefault(b["bowler"], {"balls": 0, "r": 0, "w": 0})
                if legal:
                    bw["balls"] += 1
                bw["r"] += r["batter"] + ex.get("wides", 0) + ex.get("noballs", 0)
                if r["batter"] == 6:
                    I["moments"].append(f"{ov} SIX: {b['batter']} off {b['bowler']}")
                for mark in (50, 100, 150, 200):
                    if before < mark <= bt["r"]:
                        I["moments"].append(f"{ov} MILESTONE: {b['batter']} reaches {mark} off {bt['b']} balls")
                for w in b.get("wickets") or []:
                    I["wkts"] += 1
                    who = w.get("player_out", b["batter"])
                    how = _how(w, b["bowler"])
                    if who in I["bat"]:
                        I["bat"][who]["out"] = how
                    else:
                        I["bat"][who] = {"r": 0, "b": 0, "4": 0, "6": 0, "out": how}
                    if w.get("kind") not in ("run out", "retired hurt", "retired out", "obstructing the field"):
                        bw["w"] += 1
                    sc = f"{I['runs']}/{I['wkts']}"
                    I["fow"].append(f"{sc} ({who}, {ov} ov)")
                    I["moments"].append(f"{ov} WICKET: {who} {I['bat'][who]['r']}({I['bat'][who]['b']}) – {how} – at {sc}")
                    if I["part"][0] >= 50:
                        I["parts"].append(f"{I['part'][0]} runs off {I['part'][1]} balls, ended at {sc}")
                    I["part"] = [0, 0]
        if I["part"][0] >= 50:
            I["parts"].append(f"{I['part'][0]} runs off {I['part'][1]} balls (unbroken)")
        I["last"] = (I["moments"][-1] if I["moments"] else "")
        cards.append(I)
    return cards


def _ov(legal: int) -> str:
    return f"{legal // 6}.{legal % 6}" if legal % 6 else str(legal // 6)


def _match_lines(d: dict, full: bool = True) -> list[str]:
    i = d["info"]
    ev = i.get("event") or {}
    out = [f"MATCH: {' vs '.join(i['teams'])}",
           f"Event: {ev.get('name') or '?'}{' · ' + str(ev.get('stage')) if ev.get('stage') else ''}{' · match ' + str(ev['match_number']) if ev.get('match_number') else ''} · format {i.get('match_type')}",
           f"Date: {', '.join(i.get('dates') or [])} · Venue: {i.get('venue') or '?'}{', ' + i['city'] if i.get('city') and i['city'] not in (i.get('venue') or '') else ''}",
           f"Toss: {(i.get('toss') or {}).get('winner', '?')} chose to {(i.get('toss') or {}).get('decision', '?')}",
           f"Result: {_result(i)}" + (f" · Player of the match: {', '.join(i['player_of_match'])}" if i.get("player_of_match") else "")]
    for I in _cards(d):
        out.append("")
        out.append(f"=== Innings {I['n']}: {I['team']} {I['runs']}/{I['wkts']} ({_ov(I['legal'])} ov){' dec' if I['declared'] else ''}"
                   + (f" · target {I['target']}" if I["target"] else ""))
        bats = sorted(I["bat"].items(), key=lambda kv: -kv[1]["r"])
        out.append("Batting: " + "; ".join(f"{n} {v['r']}({v['b']}) 4s:{v['4']} 6s:{v['6']} [{v['out']}]" for n, v in (bats if full else bats[:4])))
        bowls = sorted(I["bowl"].items(), key=lambda kv: (-kv[1]["w"], kv[1]["r"]))
        out.append("Bowling: " + "; ".join(f"{n} {_ov(v['balls'])}-{v['r']}-{v['w']}" for n, v in (bowls if full else bowls[:3])))
        if full:
            if I["fow"]:
                out.append("Fall of wickets: " + ", ".join(I["fow"]))
            if I["parts"]:
                out.append("Partnerships of 50+: " + "; ".join(I["parts"]))
            out.append("KEY MOMENTS (over · what happened):")
            out += [f"- {m}" for m in I["moments"]]
        else:
            ms = [m for m in I["moments"] if "MILESTONE" in m and ("100" in m or "150" in m)] + I["moments"][-3:]
            out += [f"- {m}" for m in dict.fromkeys(ms)]
    return out


_NOTE = ("NOTES FOR THE WRITER: this is a match from history (data: Cricsheet.org, ball by ball, no commentary text, so shot "
         "directions and fielding positions are not known: give wicket scenes only when the dismissal itself says where, "
         "otherwise use scoreboard / player / situation scenes). Player names are Cricsheet's (initials + surname); you may "
         "write the commonly known full name only when you are certain who it is (e.g. SR Tendulkar = Sachin Tendulkar). "
         f"End the YouTube description with the line: {CREDIT}")


def facts(match_id: str) -> tuple[str, str]:
    from .story import slug
    d = _load(match_id)
    i = d["info"]
    ev = i.get("event") or {}
    name = slug(f"{' vs '.join(i['teams'])} {ev.get('stage') or ''} {(i.get('dates') or [''])[0][:4]} {ev.get('name') or ''}", 60)
    return name, "\n".join([_NOTE, ""] + _match_lines(d)) + "\n"


def story_facts(team: str, event: str, season: str) -> tuple[str, str]:
    """All of a team's matches in one tournament or series, oldest first, with the totals across them."""
    from .story import slug
    t = _team(team)
    rows = sorted((r for r in _index() if t in r["teams"] and r["event"] == event and r["season"] == season), key=lambda r: r["date"])
    if not rows:
        raise SystemExit(f"No {t} matches in {event} {season}.")
    runs: dict[str, int] = {}
    wkts: dict[str, int] = {}          # the team's bowlers take wickets when the other side bats
    parts = []
    for r in rows:
        d = _load(r["id"])
        for I in _cards(d):
            if I["team"] == t.removesuffix(" Women"):      # the raw data names women's sides without "Women"
                for n, v in I["bat"].items():
                    runs[n] = runs.get(n, 0) + v["r"]
            else:
                for n, v in I["bowl"].items():
                    wkts[n] = wkts.get(n, 0) + v["w"]
        opp = next((x for x in r["teams"] if x != t), "?")
        parts += ["", f"##### {r['stage'] or ('Match ' + str(r['no']) if r.get('no') else 'Match')} vs {opp} ({r['date']})"] + _match_lines(d, full=r["stage"].lower() in ("final", "semi final"))
    won = sum(1 for r in rows if r["result"].startswith(f"{t} won"))
    final = rows[-1]
    head = [_NOTE,
            "THIS VIDEO IS A TOURNAMENT STORY, NOT ONE MATCH: tell the team's journey in order (one scoreboard or player scene "
            "per important match, the stage in the kicker, e.g. 'QUARTER-FINAL vs AUSTRALIA'), building to the last match. "
            "Use the teams list for the team and its main opponents.",
            "",
            f"STORY: {t} at the {event} {season}",
            f"Matches: {len(rows)} · won {won} · last: {final['stage'] or 'last match'} – {final['result']}",
            f"Path: " + " → ".join(f"{(r['stage'] or 'group')} vs {next((x for x in r['teams'] if x != t), '?')}: {r['result']}" for r in rows),
            f"{t} top run-scorers in the tournament: " + ", ".join(f"{n} {v}" for n, v in sorted(runs.items(), key=lambda kv: -kv[1])[:5]),
            f"{t} top wicket-takers in the tournament: " + ", ".join(f"{n} {v}" for n, v in sorted(wkts.items(), key=lambda kv: -kv[1])[:5]),
            ]
    name = slug(f"{t} {event} {season} story", 60)
    return name, "\n".join(head + parts) + "\n"


# ---------------------------------------------------------------- balls for the Shorts page (Top knocks / spells / moments)
CODES = {"India": "IND", "Sri Lanka": "SL", "Australia": "AUS", "England": "ENG", "Pakistan": "PAK", "South Africa": "SA",
         "New Zealand": "NZ", "West Indies": "WI", "Bangladesh": "BAN", "Afghanistan": "AFG", "Zimbabwe": "ZIM",
         "Ireland": "IRE", "Netherlands": "NED", "Scotland": "SCO", "Kenya": "KEN", "Canada": "CAN",
         "United Arab Emirates": "UAE", "Nepal": "NEP", "Oman": "OMA", "Namibia": "NAM", "United States of America": "USA",
         "Chennai Super Kings": "CSK", "Mumbai Indians": "MI", "Royal Challengers Bangalore": "RCB",
         "Royal Challengers Bengaluru": "RCB", "Kolkata Knight Riders": "KKR", "Sunrisers Hyderabad": "SRH",
         "Delhi Capitals": "DC", "Delhi Daredevils": "DD", "Rajasthan Royals": "RR", "Punjab Kings": "PBKS",
         "Kings XI Punjab": "KXIP", "Gujarat Titans": "GT", "Lucknow Super Giants": "LSG", "Deccan Chargers": "DCH"}


def _code(name: str) -> str:
    return CODES.get(name) or ("".join(w[0] for w in name.split()).upper()[:4] if len(name.split()) > 1 else name[:3].upper())


def page_data(match_id: str, channel: str = "RZOO LIVE", handle: str = "") -> dict:
    """A match from history -> the same JSON the Shorts page draws recent matches from (no shot directions)."""
    from .cricket_thumb import colours
    d = _load(match_id)
    i = d["info"]
    ev = i.get("event") or {}
    teams, code_of = {}, {}
    for t in i["teams"]:
        c = _code(t)
        c1, c2 = colours(c)
        teams[c] = {"short": c, "name": t, "c1": c1, "c2": c2}
        code_of[t] = c
    balls, order = [], []
    for n, inn in enumerate(d.get("innings") or [], 1):
        if inn.get("super_over"):
            continue
        order.append(n)
        bat = code_of.get(inn["team"], _code(inn["team"]))
        bowl = next((c for c in teams if c != bat), "")
        runs = wk = legal = 0
        score: dict = {}
        for o in inn.get("overs") or []:
            for b in o.get("deliveries") or []:
                ex = b.get("extras") or {}
                before = (f"{runs}/{wk}", f"{legal // 6}.{legal % 6}")
                is_legal = not ({"wides", "noballs"} & set(ex))
                r = b["runs"]
                runs += r["total"]
                if is_legal:
                    legal += 1
                s = score.setdefault(b["batter"], [0, 0])
                s[0] += r["batter"]
                if "wides" not in ex:
                    s[1] += 1
                wks = b.get("wickets") or []
                wk += len(wks)
                det = ""
                if wks:
                    w = wks[0]
                    who = w.get("player_out", b["batter"])
                    ws = score.get(who, [0, 0])
                    det = f"out {who} {_how(w, b['bowler'])} {ws[0]}({ws[1]})"
                who_out = (wks[0].get("player_out") if wks else None) or b["batter"]
                if who_out != b["batter"]:                   # the non-striker was out: show the ball for them
                    s = score.setdefault(who_out, [0, 0])
                balls.append({"inn": n, "bat": bat, "bowl": bowl, "ball_number": float(f"{o['over']}.{(legal - 1) % 6 + 1 if is_legal else legal % 6 + 1}"),
                              "batsman": who_out, "bowler": b["bowler"], "runs": r["batter"],
                              "extras": {k: v for k, v in {"wide": ex.get("wides"), "noball": ex.get("noballs"),
                                                           "legbyes": ex.get("legbyes"), "byes": ex.get("byes")}.items() if v} or None,
                              "is_wicket": bool(wks), "details": det, "before": list(before),
                              "after": [f"{runs}/{wk}", f"{legal // 6}.{legal % 6}"], "bat_score": list(s), "dir": None})
    fmt = i.get("match_type") or ""
    overs = i.get("overs")
    stage = str(ev.get("stage") or (f"Match {ev['match_number']}" if ev.get("match_number") else ""))
    return {"teams": teams, "order": order, "status": _result(i), "desc": f"{stage} {(i.get('dates') or [''])[0][:4]}".strip(),
            "series": ev.get("name") or "", "format": fmt, "channel": channel, "handle": handle,
            "maxb": 0 if fmt.upper() in ("TEST", "MDM") else int(overs or (50 if fmt.upper() == "ODI" else 20)) * 6, "balls": balls}
