"""Facts for a match you didn't stream, for the Shorts & Reels writer: from a Cricbuzz link, Cricbuzz's match info plus
Cricinfo's full ball-by-ball (scorecards, fall of wickets, every wicket and six, milestones, partnerships).

For a Test, scope="day" keeps only the latest day's play (by Cricinfo's ball timestamps), with the match so far as
context.
"""
from __future__ import annotations

import datetime as dt
import html
import re
from collections import OrderedDict


def _over_str(balls: int) -> str:
    return f"{balls // 6}.{balls % 6}" if balls % 6 else str(balls // 6)


def _day(it: dict) -> str | None:
    ts = it.get("bbbTimestamp")
    try:
        return dt.datetime.fromtimestamp(int(ts) / 1000).date().isoformat() if ts else None
    except (TypeError, ValueError):
        return None


def _innings_cards(items: list[dict], espn_ball) -> list[dict]:
    """Per innings: team, total, batting card, bowling card, fall of wickets, key moments."""
    inns: "OrderedDict[int, dict]" = OrderedDict()
    for it in items:
        b = espn_ball(it)
        p = b.get("period")
        if not p:
            continue
        team = ((it.get("team") or {}).get("abbreviation")) or ""
        I = inns.setdefault(p, {"period": p, "team": team, "runs": 0, "wkts": 0, "legal": 0, "bat": OrderedDict(),
                                "bowl": OrderedDict(), "fow": [], "moments": [], "part": [0, 0], "parts": []})
        ex = b.get("extras") or {}
        total = (b.get("runs") or 0) + sum(ex.values())
        legal = not ({"wide", "noball"} & set(ex))
        I["runs"] += total
        I["part"][0] += total
        if legal:
            I["legal"] += 1
            I["part"][1] += 1
        bat = I["bat"].setdefault(b["batsman"], {"r": 0, "b": 0, "4": 0, "6": 0, "out": "not out"})
        before = bat["r"]
        bat["r"] += b.get("runs") or 0
        if "wide" not in ex:
            bat["b"] += 1
        if b.get("runs") == 4 and not ex:
            bat["4"] += 1
        if b.get("runs") == 6 and not ex:
            bat["6"] += 1
        bw = I["bowl"].setdefault(b["bowler"], {"balls": 0, "r": 0, "w": 0})
        if legal:
            bw["balls"] += 1
        bw["r"] += (b.get("runs") or 0) + ex.get("wide", 0) + ex.get("noball", 0)
        ov = b["ball_number"]
        if b.get("runs") == 6 and not ex:
            I["moments"].append(f"{ov} SIX: {b['batsman']} off {b['bowler']} ({b['details'][:160]})")
        for mark in (50, 100, 150, 200):
            if before < mark <= bat["r"]:
                I["moments"].append(f"{ov} MILESTONE: {b['batsman']} reaches {mark} off {bat['b']} balls")
        if b.get("is_wicket"):
            I["wkts"] += 1
            d = (it.get("dismissal") or {})
            out_name = ((d.get("batsman") or {}).get("athlete") or {}).get("displayName") or b["batsman"]
            how = html.unescape(re.sub(r"<[^>]+>", "", d.get("text") or "")).replace("†", "").strip() or "out"
            if out_name in I["bat"]:
                I["bat"][out_name]["out"] = how
            if d.get("bowled") is not False and not re.search(r"run out", how, re.I):
                bw["w"] += 1
            score = f"{I['runs']}/{I['wkts']}"
            I["fow"].append(f"{score} ({out_name}, {ov} ov)")
            r = I["bat"].get(out_name, {}).get("r", "?")
            I["moments"].append(f"{ov} WICKET: {out_name} {r} – {how} – at {score} ({html.unescape(b['details'])[:200]})")
            if I["part"][0] >= 50:
                I["parts"].append(f"{I['part'][0]} runs off {I['part'][1]} balls, ended at {score}")
            I["part"] = [0, 0]
    for I in inns.values():
        if I["part"][0] >= 50:
            I["parts"].append(f"{I['part'][0]} runs off {I['part'][1]} balls (unbroken)")
    return list(inns.values())


def _ov_fix(ov) -> str:
    """Cricbuzz sometimes writes a finished over as "8.6": show it as 9."""
    try:
        o, b = (str(ov).split(".") + ["0"])[:2]
        return str(int(o) + 1) if b == "6" else str(ov)
    except ValueError:
        return str(ov)


def match_text(url: str, scope: str = "match", log=print) -> tuple[str, str]:
    """(name, facts text) for a Cricbuzz match link. scope: "match" (everything) or "day" (latest day of a Test)."""
    from .live import cricbuzz, espn
    from .story import slug
    snap = cricbuzz.fetch(url)
    info = snap.get("info") or {}
    teams = info.get("teams") or {}
    names = list(teams.values())
    title = snap.get("match_title") or " vs ".join(names)
    from .cricket_replay import _items
    items, _src = _items(url, names, info, espn, cricbuzz)
    days = sorted({d for d in (_day(i) for i in items) if d})
    day_label = None
    focus = items
    if scope == "day" and days:
        last = days[-1]
        focus = [i for i in items if _day(i) == last]
        day_label = f"Day {len(days)}"
    cards = _innings_cards(items, espn._ball)
    official = snap.get("innings") or []                # Cricbuzz's totals are the official ones
    for I, o in zip(cards, official):
        if o.get("runs") is not None:
            I["official"] = f"{o['runs']}/{o.get('wickets', 0)} ({_ov_fix(o.get('overs'))} ov){' dec' if o.get('declared') else ''}"
    focus_ids = {id(i) for i in focus}
    focus_periods = {i.get("period") for i in focus}

    out = [f"MATCH: {title}", f"Series: {info.get('series') or '?'} · {info.get('desc') or ''} · format {info.get('format') or '?'}",
           f"Venue: {info.get('venue') or '?'}{', ' + info['city'] if info.get('city') else ''}",
           f"Status now: {snap.get('status') or '?'}"]
    if day_label:
        out.append(f"THIS VIDEO COVERS: {day_label} only ({days[-1]}). Earlier days are context.")
    out.append("")
    for I in cards:
        out.append(f"=== Innings {I['period']}: {teams.get(I['team'], I['team'])} "
                   f"{I.get('official') or str(I['runs']) + '/' + str(I['wkts']) + ' (' + _over_str(I['legal']) + ' ov)'}{'  <- played on the covered day' if I['period'] in focus_periods and day_label else ''}")
        bats = sorted(I["bat"].items(), key=lambda kv: -kv[1]["r"])
        out.append("(Batting figures below are counted from ball-by-ball and can be a run off; the dismissal text has the official score.)")
        out.append("Batting: " + "; ".join(f"{n} {v['r']}({v['b']}) 4s:{v['4']} 6s:{v['6']} [{v['out']}]" for n, v in bats if v["b"] or v["r"]))
        bowls = sorted(I["bowl"].items(), key=lambda kv: (-kv[1]["w"], kv[1]["r"]))
        out.append("Bowling: " + "; ".join(f"{n} {_over_str(v['balls'])}-{v['r']}-{v['w']}" for n, v in bowls))
        if I["fow"]:
            out.append("Fall of wickets: " + ", ".join(I["fow"]))
        if I["parts"]:
            out.append("Partnerships of 50+: " + "; ".join(I["parts"]))
        out.append("")
    # key moments in order (only the covered day for a Test day)
    out.append("KEY MOMENTS (over · what happened):")
    for I in cards:
        if day_label and I["period"] not in focus_periods:
            continue
        out += [f"- inn {I['period']} {I['team']} {m}" for m in I["moments"]]
    name = slug(f"{title} {info.get('desc') or ''} {day_label or ''}", 60) + "-shorts"
    log(f"  facts: {len(items)} balls, {len(cards)} innings{', ' + day_label if day_label else ''}")
    return name, html.unescape("\n".join(out)).replace("†", "")
