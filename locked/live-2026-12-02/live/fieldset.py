"""A likely field setting, since no free feed publishes the real one.

Built only from facts: the fielding restrictions for the over and format, the bowler's style and the striker's hand
(Cricinfo's team lists), and positions the ball-by-ball commentary says are manned ("slip posted", "picks out long-on",
"caught by Banton at long-on"). The stream labels it as a likely field.

Angles are the stream page's (see shots.py), for a right-hander: 0 square leg, pi/2 straight, pi point, -pi/2 behind.
The page mirrors them for a left-hander.
"""
from __future__ import annotations

import math
import re

PI = math.pi

# key: (angle, kind) with kind "close" (catching), "ring" (inside the circle) or "deep" (on the boundary)
SPOTS = {
    "slip1": (-PI / 2 - 0.32, "close"), "slip2": (-PI / 2 - 0.45, "close"), "gully": (PI + 0.7, "close"),
    "shortleg": (-0.1, "close"), "sillypoint": (PI - 0.12, "close"), "legslip": (-PI / 2 + 0.3, "close"),
    "point": (PI + 0.05, "ring"), "backpoint": (PI + 0.3, "ring"), "cover": (PI - 0.55, "ring"),
    "extracover": (PI / 2 + 0.75, "ring"), "midoff": (PI / 2 + 0.35, "ring"), "midon": (PI / 2 - 0.35, "ring"),
    "midwicket": (0.45, "ring"), "squareleg": (-0.15, "ring"), "backsquare": (-0.45, "ring"),
    "shortfine": (-PI / 2 + 0.45, "ring"), "shortthird": (PI + 0.95, "ring"),
    "thirdman": (PI + 0.95, "deep"), "fineleg": (-PI / 2 + 0.45, "deep"), "deepsquare": (-0.15, "deep"),
    "deepbacksquare": (-0.45, "deep"), "deepmid": (0.45, "deep"), "cowcorner": (0.75, "deep"),
    "longon": (PI / 2 - 0.25, "deep"), "longoff": (PI / 2 + 0.25, "deep"), "deepextra": (PI / 2 + 0.75, "deep"),
    "deepcover": (PI - 0.55, "deep"), "deeppoint": (PI + 0.05, "deep"),
}
NAMES = {"slip1": "Slip", "slip2": "2nd slip", "gully": "Gully", "shortleg": "Short leg", "sillypoint": "Silly point",
         "legslip": "Leg slip", "point": "Point", "backpoint": "Backward point", "cover": "Cover",
         "extracover": "Extra cover", "midoff": "Mid-off", "midon": "Mid-on", "midwicket": "Midwicket",
         "squareleg": "Square leg", "backsquare": "Backward square", "shortfine": "Short fine leg",
         "shortthird": "Short third", "thirdman": "Third man", "fineleg": "Fine leg", "deepsquare": "Deep square leg",
         "deepbacksquare": "Deep backward square", "deepmid": "Deep midwicket", "cowcorner": "Cow corner",
         "longon": "Long-on", "longoff": "Long-off", "deepextra": "Deep extra cover", "deepcover": "Deep cover",
         "deeppoint": "Deep point"}

# typical fields for a right-hander: nine fielders besides the bowler and keeper
TEMPLATES = {
    ("pp", "pace"): ["slip1", "point", "cover", "midoff", "midon", "midwicket", "squareleg", "thirdman", "fineleg"],
    ("pp", "spin"): ["point", "cover", "extracover", "midoff", "midon", "midwicket", "shortfine", "deepmid", "longon"],
    ("mid", "pace"): ["point", "cover", "midoff", "midon", "midwicket", "thirdman", "fineleg", "deepmid", "deepcover"],
    ("mid", "spin"): ["point", "cover", "midwicket", "shortfine", "deepcover", "longoff", "longon", "deepmid", "deepsquare"],
    ("death", "pace"): ["point", "cover", "midoff", "squareleg", "thirdman", "fineleg", "deeppoint", "longon", "deepmid"],
    ("death", "spin"): ["point", "midoff", "midwicket", "shortfine", "deepcover", "longoff", "longon", "deepmid", "deepsquare"],
    ("test", "pace"): ["slip1", "slip2", "gully", "point", "cover", "midoff", "midon", "squareleg", "fineleg"],
    ("test", "spin"): ["slip1", "shortleg", "sillypoint", "point", "cover", "midoff", "midon", "midwicket", "deepsquare"],
}

# commentary phrase -> spot key (most specific first)
_TEXT = [(re.compile(p, re.I), k) for p, k in [
    (r"deep backward square(?:[- ]leg)?", "deepbacksquare"), (r"deep square(?:[- ]leg)?", "deepsquare"),
    (r"deep mid[- ]?wicket", "deepmid"), (r"cow[- ]corner", "cowcorner"), (r"long[- ]on", "longon"),
    (r"long[- ]off", "longoff"), (r"deep extra[- ]cover", "deepextra"),
    (r"deep cover|sweeper cover|cover sweeper|the sweeper|sweeper\b", "deepcover"),
    (r"deep (?:backward )?point", "deeppoint"), (r"short third(?: man)?", "shortthird"), (r"third[- ]man", "thirdman"),
    (r"short fine(?:[- ]leg)?|fine leg (?:is )?up", "shortfine"), (r"leg slip", "legslip"), (r"fine[- ]leg", "fineleg"),
    (r"(?:second|2nd) slip|two slips", "slip2"), (r"\bslips?\b|first slip", "slip1"), (r"\bgully\b", "gully"),
    (r"short leg|bat[- ]pad", "shortleg"), (r"silly point", "sillypoint"), (r"backward point", "backpoint"),
    (r"\bpoint\b", "point"), (r"extra[- ]cover", "extracover"), (r"\bcover\b", "cover"),
    (r"mid[- ]off", "midoff"), (r"mid[- ]on", "midon"), (r"mid[- ]?wicket", "midwicket"),
    (r"backward square(?:[- ]leg)?", "backsquare"), (r"square[- ]leg", "squareleg"),
]]
# the phrase only means a fielder stands there when the ball went TO him, not past or over him
_MANNED_BEFORE = re.compile(r"(?:\bto|\bat|picks out|finds|straight to|in the|posted|comes? (?:up|in|around)|from|by|"
                            r"a man at|man at|fielder at|keeps? .{0,10} at|put in a|brings? in a|moves?|stationed at)\s+"
                            r"(?:the\s+|a\s+|his\s+)?(?:fielder at\s+)?$", re.I)
_NOT_MANNED_BEFORE = re.compile(r"(?:over|past|beats?|beating|between|wide of|bisects?|through|clears?|evades?|"
                                r"short of|either side of|in front of)\s+(?:the\s+)?(?:\w+\s+)?$", re.I)
_PACE = re.compile(r"fast|medium|seam", re.I)
_SPIN = re.compile(r"spin|break|orthodox|googly|wrist|chinaman", re.I)


def _manned(text: str, boundary: bool) -> list[str]:
    out = []
    used = []
    for rx, key in _TEXT:
        for m in rx.finditer(text):
            if any(a <= m.start() < b for a, b in used):
                continue
            used.append((m.start(), m.end()))
            before = text[max(0, m.start() - 40):m.start()]
            if _NOT_MANNED_BEFORE.search(before):
                continue
            if boundary and not re.search(r"posted|stationed|man at|fielder at", before, re.I):
                continue  # "four to long-on": the ball beat him, or nobody was there
            if _MANNED_BEFORE.search(before) or re.search(r"\b(?:posted|in place|stationed|comes up|goes back)\b",
                                                          text[m.end():m.end() + 20], re.I):
                out.append(key)
    return out


def _catcher(text: str) -> str | None:
    m = re.search(r"\bc\s+(?:†\s*)?([A-Z][\w'.-]*(?:\s+[A-Z][\w'.-]*){0,2})\s+b\s", text)
    if m and not m.group(1).startswith("&"):
        return m.group(1)
    m = re.search(r"\bcaught by\s+([A-Z][\w'.-]*(?:\s+[A-Z][\w'.-]*){0,2})", text)
    return m.group(1) if m else None


def _key(name: str) -> tuple[str, str]:
    w = re.sub(r"[^A-Za-z ]", " ", name or "").split()
    return ((w[0][0].lower() if len(w) > 1 else ""), (w[-1].lower() if w else ""))


def player(roster: dict, name: str | None) -> dict:
    """Roster entry for a name as either feed spells it ("H Crocombe", "Henry Crocombe")."""
    if not roster or not name:
        return {}
    if name in roster:
        return roster[name]
    i, last = _key(name)
    same = [v for k, v in roster.items() if _key(k)[1] == last]
    exact = [v for k, v in roster.items() if _key(k) == (i, last)]
    return (exact or same or [{}])[0]


def phase(fmt: str, over: int) -> tuple[str, str, int]:
    """(phase key, label, most fielders allowed outside the circle) for the over being bowled (1-based)."""
    f = (fmt or "").upper()
    if "TEST" in f or f in ("FC", "FIRST-CLASS"):
        return "test", "Test field", 9
    if "ODI" in f or "LIST" in f or f == "OD":
        return ("pp", "Powerplay", 2) if over <= 10 else ("mid", "Middle overs", 4) if over <= 40 else ("death", "Death overs", 5)
    return ("pp", "Powerplay", 2) if over <= 6 else ("mid", "Middle overs", 5) if over <= 15 else ("death", "Death overs", 5)


def likely(balls: list[dict], *, fmt: str, overs: str | float | None, bowler: str | None, striker: str | None,
           roster: dict | None) -> dict:
    """The field for the current bowler and striker. `balls` are this innings' balls, oldest first."""
    roster = roster or {}
    try:
        over = int(float(overs or 0)) + 1
    except ValueError:
        over = 1
    ph, label, max_out = phase(fmt, over)
    bw = player(roster, bowler)
    style = "spin" if _SPIN.search(bw.get("bowl", "")) else "pace" if _PACE.search(bw.get("bowl", "")) else None
    mine = [b for b in balls if bowler and _key(b.get("bowler") or "")[1] == _key(bowler)[1]][-24:]
    text_all = " ".join(f"{b.get('details') or ''} {b.get('cricinfo') or ''}" for b in mine)
    if style is None:  # no team list: tell pace from spin by the commentary
        style = "pace" if re.search(r"\d{2,3}\s*(?:kph|km/h|mph)|bouncer|yorker|seam", text_all, re.I) else \
            "spin" if re.search(r"tossed up|flighted|turn(?:s|ing)? |googly|arm ball|carrom|leg[- ]?break|off[- ]?break|"
                                r"drift", text_all, re.I) else "pace"
    seen: dict[str, dict] = {}
    for b in mine:
        text = f"{b.get('details') or ''} {b.get('cricinfo') or ''}"
        boundary = (b.get("runs") or 0) >= 4 and not b.get("extras")
        for k in _manned(text, boundary):
            seen[k] = {"ball": b.get("ball_number")}
        if b.get("is_wicket"):
            who = _catcher(text)
            keys = _manned(text, False)
            if who and keys:
                seen[keys[0]] = {"ball": b.get("ball_number"), "name": who.split()[-1]}
    spots = list(TEMPLATES[(ph, style)])
    locked: set[str] = set()
    # seen positions replace the nearest template spot of the same depth
    for k in sorted(seen, key=lambda k: -(seen[k].get("ball") or 0)):
        if k in spots:
            locked.add(k)
            continue
        a, kind = SPOTS[k]
        group = ("close", "ring") if kind != "deep" else ("deep",)
        cand = [s for s in spots if s not in locked and SPOTS[s][1] in group]
        if not cand:
            continue
        diff = lambda s: abs((SPOTS[s][0] - a + PI) % (2 * PI) - PI)  # noqa: E731
        spots[spots.index(min(cand, key=diff))] = k
        locked.add(k)
    deep = sum(1 for s in spots if SPOTS[s][1] == "deep")
    st = player(roster, striker)
    out = {"phase": label, "maxOut": max_out, "deep": deep, "style": style, "hand": st.get("hand") or "R",
           "fromCommentary": len(locked),
           "spots": [{"key": s, "name": NAMES[s], "angle": round(SPOTS[s][0], 3), "kind": SPOTS[s][1],
                      "seen": s in locked, **({"player": seen[s]["name"]} if seen.get(s, {}).get("name") else {})}
                     for s in spots],
           "hands": {n: v["hand"] for n, v in roster.items() if v.get("hand") == "L"}}
    return out
