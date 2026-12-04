"""Experiment (2026-12-03): the suggested 60-second running order for PUN vs MUM, built from the cricket templates
(the NZ vs IND recap look plus the new toss / XI / race / stats templates) and rendered as one 9:16 Short."""
import json
import math
import sys
from pathlib import Path

from videolab import projects
from videolab.config import load_config
from videolab.cricket import _voice_cfg
from videolab.story import FPS, render_video

H = Path(__file__).parent
D = json.loads((H / "data.json").read_text())
M = json.loads((H / "match.json").read_text())
B = D["balls"]
T = {c: {"short": c, "name": t["name"], "color": t["c1"], "accent": t["c2"]} for c, t in D["teams"].items()}
t1, t2 = D["totals"]["1"]["bat"], D["totals"]["2"]["bat"]


def nm(n):
    p = n.split()
    return f"{p[0][0]} {' '.join(p[1:])}" if len(p) > 1 else n


def pos(a, deep):
    if a is None:
        return "mid-on"
    zones = [(-3.2, -2.2, "third man"), (-2.2, -1.75, "first slip"), (-1.75, -1.35, "keeper"), (-1.35, -0.4, "fine leg"),
             (-0.4, 0.25, "square leg"), (0.25, 0.95, "midwicket"), (0.95, 1.5, "mid-on"), (1.5, 1.65, "bowler"),
             (1.65, 2.2, "mid-off"), (2.2, 2.75, "cover"), (2.75, 3.3, "point")]
    while a > math.pi:
        a -= 2 * math.pi
    return next((z for lo, hi, z in zones if lo <= a < hi), "point")


# milestones (50s, 100s) and wickets on the team score, from the raw ball list
raw = M["balls"]


def marks(inn, lo, hi):
    out = []
    for b in raw:
        if int(b["inn"]) != inn:
            continue
        sc = int(b["after"][0].split("/")[0])
        if not (lo < sc <= hi):
            continue
        bs = b.get("bat_score") or [0, 0]
        before = bs[0] - (b["runs"] or 0)
        for m in (50, 100):
            if before < m <= bs[0]:
                out.append({"score": sc, "kind": "milestone", "label": f"{nm(b['batsman'])} {m}", "sub": f"{bs[1]} balls"})
        if b["is_wicket"]:
            out.append({"score": sc, "kind": "wicket", "label": f"{nm(b['batsman'])} {bs[0]}", "sub": b["after"][0]})
    return out


def wkt(inn, f):
    b = next(x for x in B if x["inn"] == inn and x.get("wicket") and f(x))
    raw_b = next(r for r in raw if int(r["inn"]) == inn and r["batsman"] == b["bat"] and r["is_wicket"])
    w = b["wicket"]
    how = {"caught": "caught", "stumped": "stumped", "lbw": "lbw", "bowled": "bowled"}.get(w["how"], "caught")
    card = next(c for c in M["card"] if c["innings"] == inn)
    bat = next(x for x in card["bat"] if x["name"] == b["bat"])
    return {"batter": b["bat"], "runs": f"{bat['r']} ({bat['b']})", "how": how, "fielder": w.get("fielder"),
            "position": "keeper" if how == "stumped" else pos(b["angle"], b["deep"]) if how == "caught" else None,
            "bowler": b["bowl"], "at": raw_b["after"][0], "batting": D["totals"][str(inn)]["bat"],
            "bowling": t2 if inn == 1 else t1, "detail": bat["how"].replace("(sub)", "")}


def bowl_rows(inn, best):
    card = next(c for c in M["card"] if c["innings"] == inn)
    return [{"name": r["name"], "o": r["o"], "m": int(r["m"]), "r": int(r["r"]), "w": int(r["w"]), "highlight": r["name"] == best}
            for r in sorted(card["bowl"], key=lambda r: (-int(r["w"]), int(r["r"])))[:5]]


tb1, tb2, tw1, tw2 = D["topbat"]["1"], D["topbat"]["2"], D["topbowl"]["1"], D["topbowl"]["2"]
ph1, ph2 = D["phase"]["1"], D["phase"]["2"]
r = lambda s: int(s.split("/")[0])
w = lambda s: int(s.split("/")[1])
first6 = next(b for b in B if b["inn"] == 1 and b["runs"] == 6)
scenes = [
    (3.0, {"type": "intro", "kicker": "SMAT 2026 · SUPER LEAGUE", "headline": "VCA Stadium, Nagpur", "sub": D["date"]}),
    (2.8, {"type": "toss", "kicker": "TOSS", "toss": {"won": "MUM", "chose": "bowl"}, "headline": "Mumbai won the toss", "sub": "and chose to bowl"}),
    (3.6, {"type": "xi", "kicker": "PLAYING XI", "xi": [{"team": c, "players": D["xi"][c]} for c in (t1, t2)]}),
    (2.4, {"type": "note", "icon": "🏏", "kicker": "THE START", "headline": f"{first6['bat'].split()[0]} hits a six in over 1", "sub": f"off {first6['bowl']}"}),
    (3.0, {"type": "progress", "kicker": "POWERPLAY · OVERS 1–6", "headline": f"{ph1['pp']} after 6", "progress": {"team": t1, "startScore": 0, "startWkts": 0, "endScore": r(ph1["pp"]), "marks": marks(1, 0, r(ph1["pp"]))}}),
    (3.2, {"type": "progress", "kicker": "MIDDLE OVERS · 7–15", "headline": f"{ph1['mid']} after 15", "progress": {"team": t1, "startScore": r(ph1["pp"]), "startWkts": w(ph1["pp"]), "endScore": r(ph1["mid"]), "marks": marks(1, r(ph1["pp"]), r(ph1["mid"]))}}),
    (4.0, {"type": "wicket", "kicker": "THE BIG WICKET", "wicket": wkt(1, lambda x: x["bat"] == tb1["name"])}),
    (3.0, {"type": "progress", "kicker": "DEATH OVERS · 16–20", "headline": f"{T[t1]['name']} {D['totals']['1']['runs']}/{D['totals']['1']['wkts']}", "progress": {"team": t1, "startScore": r(ph1["mid"]), "startWkts": w(ph1["mid"]), "endScore": D["totals"]["1"]["runs"], "marks": marks(1, r(ph1["mid"]), 999)}}),
    (3.2, {"type": "player", "kicker": f"TOP BATTER · {t1}", "player": {"name": tb1["name"], "team": t1, "value": int(tb1["r"]), "unit": "RUNS", "facts": [f"{tb1['b']} balls", f"{tb1['f']} fours", f"{tb1['s']} sixes"], "bars": []}}),
    (3.0, {"type": "bowling", "kicker": f"TOP BOWLER · {t2}", "bowling": {"team": t2, "rows": bowl_rows(1, tw1["name"])}}),
    (3.6, {"type": "progress", "kicker": f"THE CHASE · TARGET {D['totals']['1']['runs'] + 1}", "headline": f"{T[t2]['name']} {D['totals']['2']['runs']} all out", "progress": {"team": t2, "startScore": 0, "startWkts": 0, "endScore": D["totals"]["2"]["runs"], "marks": [m for m in marks(2, 0, 999) if m["kind"] == "milestone" or m["score"] > 150]}}),
    (4.0, {"type": "wicket", "kicker": "CHASE OVER", "wicket": wkt(2, lambda x: x["bat"] == tb2["name"])}),
    (3.2, {"type": "player", "kicker": f"TOP BATTER · {t2}", "player": {"name": tb2["name"], "team": t2, "value": int(tb2["r"]), "unit": "RUNS", "facts": [f"{tb2['b']} balls", f"{tb2['f']} fours", f"{tb2['s']} sixes"], "bars": []}}),
    (3.0, {"type": "bowling", "kicker": f"TOP BOWLER · {t1}", "bowling": {"team": t1, "rows": bowl_rows(2, tw2["name"])}}),
    (3.4, {"type": "worm", "kicker": "THE RACE", "headline": "Over by over", "worm": {"lines": [{"team": t1, "points": D["worm"]["1"]}, {"team": t2, "points": D["worm"]["2"][:21]}]}}),
    (2.8, {"type": "stats", "kicker": "MATCH STATS", "headline": f"{D['stats']['runs']} runs in one game", "stats": [{"value": D["stats"]["sixes"], "label": "sixes"}, {"value": D["stats"]["fours"], "label": "fours"}, {"value": D["stats"]["best_part"], "label": "best stand"}, {"value": D["totals"]["1"]["runs"] - D["totals"]["2"]["runs"], "label": "run margin"}]}),
    (3.0, {"type": "player", "kicker": "PLAYER OF THE MATCH", "player": {"name": D["mom"]["name"], "team": D["mom"]["team"], "value": 140, "unit": "RUNS", "facts": ["52 balls", "11 sixes", f"and {D['mom']['bowl']} with the ball"], "bars": []}}),
    (3.2, {"type": "situation", "kicker": "RESULT", "big": {"value": 70, "label": "RUNS · PUNJAB WIN"}, "tiles": [{"value": "326/7", "label": "Punjab", "icon": "🏏"}, {"value": "256", "label": "Mumbai, 19.2 overs", "icon": "🎯"}], "question": "Abhishek's 140 or 45 sixes: what was bigger?"}),
]
t, out_sc = 0, []
for secs, sc in scenes:
    d = int(secs * FPS)
    out_sc.append({**sc, "from": t, "duration": d})
    t += d
props = {"lang": "en", "vertical": True, "durationInFrames": t + int(0.4 * FPS), "header": "PUN vs MUM · SMAT 2026",
         "handle": None, "accent": "#facc15", "teams": T, "look": "navy", "scenes": out_sc, "narration": [], "sfx": [],
         "music": None, "captions": [], "showCaptions": False}
print(f"{len(out_sc)} scenes, {t / FPS:.1f}s")
if "--dry" in sys.argv:
    print(json.dumps([s["wicket"] for s in out_sc if s["type"] == "wicket"], indent=1))
    sys.exit()
cfg = load_config(projects.PROJECTS / "cricket" / "config.yaml")
work = H / "work"
(work / "public").mkdir(parents=True, exist_ok=True)
render_video(props, Path(sys.argv[1]), work, _voice_cfg(cfg), "builder", print, comp="Cricket", scale4k=False)
