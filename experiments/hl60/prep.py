"""Punjab vs Mumbai -> data.json for the 60-second highlights page (experiment, 2026-12-03)."""
import json
import re
import time
from pathlib import Path

from videolab.cricket_thumb import colours

H = Path(__file__).parent
m = json.loads((H / "match.json").read_text())
info, order = m["info"], m["order"]
card = {c["innings"]: c for c in m["card"]}


def how_of(txt):
    t = (txt or "").replace("(sub)", "").strip()
    if t.startswith("c and b") or t.startswith("c & b"):
        return {"how": "caught", "fielder": t.split(" b ")[-1].split()[-1]}
    if t.startswith("c "):
        f = re.sub(r"^c\s+", "", t).split(" b ")[0].strip()
        return {"how": "caught", "fielder": f.split()[-1]}
    if t.startswith("st "):
        return {"how": "stumped", "fielder": t[3:].split(" b ")[0].split()[-1]}
    if t.startswith("lbw"):
        return {"how": "lbw"}
    if t.startswith("b "):
        return {"how": "bowled"}
    if "run out" in t:
        return {"how": "run out"}
    return {"how": "out"}


hows = {(c["innings"], b["name"]): how_of(b["how"]) for c in m["card"] for b in c["bat"] if b.get("out")}
balls = []
for b in m["balls"]:
    inn = int(b["inn"])
    d = b.get("dir") or {}
    x = {"inn": inn, "over": int(b["over_number"]), "ball": b["ball_number"], "runs": int(b["runs"] or 0),
         "bat": b["batsman"], "bowl": b["bowler"], "after": b["after"], "angle": d.get("angle"), "deep": bool(d.get("deep")),
         "extra": bool(b.get("extras"))}
    if b["is_wicket"]:
        x["wicket"] = hows.get((inn, b["batsman"]), {"how": "out"})
    balls.append(x)


def score_after(inn, over):
    last = [b for b in balls if b["inn"] == inn and b["over"] <= over]
    return last[-1]["after"][0] if last else "0/0"


def worm(inn):
    pts, tot = [0], 0
    for o in range(1, 21):
        s = score_after(inn, o)
        pts.append(int(s.split("/")[0]))
    return pts


def top_bat(inn):
    return max(card[inn]["bat"], key=lambda b: int(b["r"]))


def top_bowl(inn):
    return sorted(card[inn]["bowl"], key=lambda b: (-int(b["w"]), int(b["r"])))[0]


def parts(inn):
    best, cur, last = (0, ""), 0, None
    for b in balls:
        if b["inn"] != inn:
            continue
        cur += b["runs"] + (1 if b["extra"] and not b["runs"] else 0)
        if b.get("wicket"):
            best = max(best, (cur, b["bat"]))
            cur = 0
    return best[0]


teams = {}
for code, name in m["teams"].items():
    c1, c2 = colours(code)
    teams[code] = {"name": name, "c1": c1, "c2": c2}
xi = {"PUN": ["Prabhsimran Singh (wk)", "Abhishek Sharma (c)", "Naman Dhir", "Uday Saharan", "Ramandeep Singh", "Salil Arora",
              "Anmolpreet Singh", "Krish Bhagat", "Emanjot Singh Chahal", "Sukhdeep Bajwa", "Umesh Yadav"],
      "MUM": ["Angkrish Raghuvanshi (wk)", "Musheer Khan", "Shreyas Iyer", "Suryakumar Yadav (c)", "Sarfaraz Khan", "Shivam Dube",
              "Suryansh Shedge", "Shardul Thakur", "Tushar Deshpande", "Atharva Ankolekar", "Mohit Avasthi"]}
fours = sum(1 for b in balls if b["runs"] == 4)
sixes = sum(1 for b in balls if b["runs"] == 6)
inn = {i: m["innings"][str(i)] for i in (1, 2)}
data = {
    "series": "Syed Mushtaq Ali Trophy 2026", "stage": info["desc"], "venue": "VCA Stadium, Jamtha", "city": info["city"],
    "date": time.strftime("%-d %b %Y", time.localtime(info["start"])), "teams": teams, "order": order,
    "toss": {"won": "MUM", "chose": "bowl"}, "xi": xi,
    "totals": {i: {"bat": inn[i]["bat"], "runs": inn[i]["runs"], "wkts": inn[i]["wkts"],
                   "overs": ("20" if inn[i]["legal"] >= 120 else f"{inn[i]['legal'] // 6}.{inn[i]['legal'] % 6}")} for i in (1, 2)},
    "phase": {i: {"pp": score_after(i, 6), "mid": score_after(i, 15), "end": score_after(i, 20)} for i in (1, 2)},
    "topbat": {i: top_bat(i) for i in (1, 2)}, "topbowl": {i: top_bowl(i) for i in (1, 2)},
    "worm": {i: worm(i) for i in (1, 2)},
    "stats": {"fours": fours, "sixes": sixes, "runs": inn[1]["runs"] + inn[2]["runs"], "best_part": max(parts(1), parts(2))},
    "mom": {"name": "Abhishek Sharma", "team": "PUN", "bat": "140 (52)", "bowl": "2/44", "f": 12, "s": 11},
    "result": "Punjab won by 70 runs", "balls": balls,
}
(H / "data.json").write_text(json.dumps(data, ensure_ascii=False))
print({k: data[k] for k in ("totals", "phase", "stats")})
print("topbat", {i: (b["name"], b["r"], b["b"]) for i, b in data["topbat"].items()})
print("topbowl", {i: (b["name"], b["w"], b["r"], b["o"]) for i, b in data["topbowl"].items()})
