"""What the commentators talk about between balls.

Every topic is built only from real data (the score feed, the balls seen, Cricinfo's full ball-by-ball history) and
carries the facts the writer may use. A topic that was just used rests for a few minutes, so the talk keeps moving:
chase maths, this innings against the other one at the same stage, pressure (dot balls, boundary droughts), the
phase of the innings, partnerships, milestones close, the bowler's spell, projected score, momentum, match context.

Each topic also has several built-in Hinglish wordings for when no AI writer is available.
"""
from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass, field


@dataclass
class Topic:
    key: str                 # e.g. "chase", "drought"; the cooldown is per key
    about: str               # what to talk about, in words, for the writer
    facts: dict
    weight: float            # how interesting right now (higher = more likely)
    lines: list[str] = field(default_factory=list)   # built-in Hinglish wordings, already filled in


COOLDOWN = {"chase": 150, "compare": 300, "drought": 240, "dots": 200, "phase": 360, "partnership": 240,
            "milestone": 180, "bowler": 200, "projected": 300, "momentum": 300, "context": 900, "new_batter": 400,
            "batters": 300, "score": 420}


def _i(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def balls_of(overs) -> int:
    w, _, b = str(overs or "0").partition(".")
    return int(w or 0) * 6 + int(b or 0)


def overs_txt(balls: int) -> str:
    return f"{balls // 6}" + (f".{balls % 6}" if balls % 6 else "")


def total_balls(fmt: str | None) -> int | None:
    return {"T20": 120, "T20I": 120, "ODI": 300, "T10": 60, "HUNDRED": 100}.get(str(fmt or "").upper())


def phase(fmt: str | None, over_no: int) -> tuple[str, int, int]:
    """(name, first over, last over) of the phase this over (1-based) is in."""
    if str(fmt).upper() == "ODI":
        return ("powerplay", 1, 10) if over_no <= 10 else ("middle overs", 11, 40) if over_no <= 40 else ("death overs", 41, 50)
    return ("powerplay", 1, 6) if over_no <= 6 else ("middle overs", 7, 15) if over_no <= 15 else ("death overs", 16, 20)


def intensity(snap: dict, fmt: str | None) -> float:
    """0 (quiet middle overs) .. 1 (last overs of a close chase). Sets the pace of the talk."""
    from .engine import parse_score
    s = parse_score(snap.get("score"))
    if not s:
        return 0.3
    tot = total_balls(fmt)
    done = balls_of(s[2])
    level = 0.3
    if tot:
        left = tot - done
        name, _, _ = phase(fmt, done // 6 + 1)
        level = {"powerplay": 0.45, "middle overs": 0.25, "death overs": 0.7}[name]
        need = _i(snap.get("runs_required"))
        if need and left > 0:
            rrr = need * 6 / left
            if left <= 36 and 6 <= rrr <= 15:
                level = max(level, 0.95)
            elif left <= 60 and 5 <= rrr <= 13:
                level = max(level, 0.75)
    if s[1] >= 7:
        level = max(level, 0.6)
    return level


def candidates(snap: dict, cur: list[dict], *, fmt: str | None, history: dict | None, info: dict) -> list[Topic]:
    """Topics that real data supports right now. `cur` = this innings' balls seen, oldest first."""
    from .engine import parse_score
    out: list[Topic] = []
    s = parse_score(snap.get("score"))
    if not s:
        return out
    runs, wkts, ov = s
    done = balls_of(ov)
    team = snap.get("batting_team") or snap.get("batting_team_short_name") or "batting team"
    tot = total_balls(fmt)
    crr = runs * 6 / done if done else None
    bats = [p for p in snap.get("batsmen") or [] if p.get("name") not in (None, "unknown")][:2]

    # chase maths
    need = _i(snap.get("runs_required"))
    if need and tot and tot > done:
        left = tot - done
        rrr = need * 6 / left
        f = {"runs_needed": need, "balls_left": left, "overs_left": overs_txt(left), "required_rate": round(rrr, 2),
             "current_rate": round(crr, 2) if crr else None, "wickets_in_hand": 10 - wkts,
             "per_over_needed": round(rrr, 1)}
        w = 1.2 + (1.0 if left <= 60 else 0) + (0.6 if abs(rrr - (crr or rrr)) > 1.5 else 0)
        L = [f"{team} ko {need} runs chahiye, {left} balls mein. Matlab har over lagbhag {rrr:.1f} ka, aur haath mein {10 - wkts} wickets hain.",
             f"Required rate {rrr:.2f} ka hai, {overs_txt(left)} overs bache hain. Ek bada over aur saara hisaab badal jayega.",
             f"Ab equation simple hai: {need} runs, {left} balls. {10 - wkts} wickets bache hain, to {'jaldi nahi karni' if rrr < 6 else 'risk lena padega'}."]
        out.append(Topic("chase", "the chase maths: runs needed, balls left, required rate vs current rate", f, w, L))

    # this innings against the other one at the same stage
    if history and len(history) >= 2:
        cur_inn = snap.get("current_innings") or max(history)
        other = history.get(cur_inn - 1) if isinstance(cur_inn, int) else None
        if other and done >= 12:
            at = next((r for r in reversed(other) if balls_of(f"{r[0]:.1f}") <= done), None)
            if at:
                diff = runs - at[1]
                f = {"this_innings": f"{runs}/{wkts} after {ov} overs", "other_innings_same_stage": f"{at[1]}/{at[2]}",
                     "difference_runs": diff}
                ahead = "aage" if diff > 0 else "peeche"
                L = [f"Comparison dekhiye: pehli innings mein is stage par score tha {at[1]} for {at[2]}. Abhi {runs} for {wkts}, yaani {abs(diff)} runs {ahead}.",
                     f"Isi point par pehli innings {at[1]} for {at[2]} thi. {team} {abs(diff)} runs {ahead} chal rahi hai." if diff else
                     f"Bilkul barabari! Pehli innings mein bhi is stage par {at[1]} for {at[2]} tha."]
                out.append(Topic("compare", "how this innings compares with the other innings at the same stage", f, 1.4, L))

    # pressure: boundary drought, dot balls
    legal = [b for b in cur if not b.get("extras")]
    if legal:
        since = 0
        for b in reversed(cur):
            if b.get("runs") in (4, 6):
                break
            since += 0 if b.get("extras") else 1
        if since >= 12:
            f = {"balls_without_boundary": since}
            L = [f"{since} balls ho gaye, ek bhi boundary nahi aayi. Bowlers ne shikanja kas diya hai.",
                 f"Boundary ka sookha chal raha hai, pichhli {since} balls mein koi four ya six nahi.",
                 f"Batters ko boundary ki talaash hai. {since} balls se ek bhi boundary nahi, pressure badh raha hai."]
            out.append(Topic("drought", "a boundary drought and the pressure it builds", f, 1.0 + min(since, 30) / 20, L))
        last12 = legal[-12:]
        dots = sum(1 for b in last12 if not b.get("runs") and not b.get("is_wicket"))
        if len(last12) >= 10 and dots >= 7:
            f = {"dot_balls_in_last_12": dots}
            L = [f"Pichhli 12 mein se {dots} dot balls. Ye pressure hi wicket dilata hai.",
                 f"Dot balls ka dher lag raha hai, {dots} pichhli 12 balls mein. Strike rotate karna zaroori hai."]
            out.append(Topic("dots", "pressure from dot balls", f, 1.3, L))

    # phase of the innings
    if tot:
        name, a, b = phase(fmt, done // 6 + 1)
        in_phase = [x for x in cur if a - 1 <= int(float(x["ball_number"])) <= b - 1]
        pr = sum((x.get("runs") or 0) + sum((x.get("extras") or {}).values()) for x in in_phase)
        pw = sum(1 for x in in_phase if x.get("is_wicket"))
        if in_phase and in_phase[0]["ball_number"] < a - 1 + 0.2:
            f = {"phase": name, "overs": f"{a}-{b}", "runs_in_phase": pr, "wickets_in_phase": pw}
            L = [f"Ye {name} ka daur hai. Is phase mein ab tak {pr} runs aaye hain, {pw} {'wicket' if pw == 1 else 'wickets'} gire.",
                 f"{name.capitalize()} chal rahe hain, overs {a} se {b}. Abhi tak is phase mein {pr} for {pw}."]
            out.append(Topic("phase", "the phase of the innings and how it is going", f, 0.8, L))

    # partnership
    part = snap.get("partnership") or {}
    pr, pb = _i(part.get("runs")), _i(part.get("balls"))
    if pr is not None and pb and (pr >= 20 or pb >= 30) and len(bats) == 2:
        f = {"partnership_runs": pr, "partnership_balls": pb, "batters": [p["name"] for p in bats]}
        L = [f"Is jodi ne {pb} balls mein {pr} runs jod diye hain. Achhi samajh dikh rahi hai dono mein.",
             f"Partnership {pr} runs ki ho gayi hai, {pb} balls mein. Bowling team ko ab wicket ki sakht zaroorat hai."]
        out.append(Topic("partnership", "the current partnership", f, 1.0 + pr / 40, L))

    # milestones close
    for p in bats:
        r = _i(p.get("score"))
        if r is None:
            continue
        for mark in (50, 100, 150, 200):
            if 0 < mark - r <= 9:
                f = {"batter": p["name"], "runs": r, "balls": _i(p.get("balls")), "milestone": mark, "runs_short": mark - r}
                word = "fifty" if mark == 50 else "century" if mark == 100 else f"{mark}"
                L = [f"{p['name']} {r} par hain, apni {word} se sirf {mark - r} runs door.",
                     f"Nazar rakhiye {p['name']} par, {word} bas {mark - r} runs door hai."]
                out.append(Topic("milestone", "a batter close to a milestone", f, 1.6, L))
                break

    # new batter just in
    for p in bats:
        bl = _i(p.get("balls"))
        if bl is not None and bl <= 6 and wkts > 0:
            f = {"batter": p["name"], "runs": _i(p.get("score")), "balls": bl}
            L = [f"Naye batter {p['name']} abhi settle ho rahe hain, {bl} balls khele hain. Shuruaat mein wicket ka sabse zyada khatra.",
                 f"{p['name']} ko abhi crease par time chahiye. Bowler ke paas yahi mauka hai."]
            out.append(Topic("new_batter", "a new batter settling in", f, 1.1, L))
            break

    # the bowler's spell
    bw = next((p for p in snap.get("bowlers") or [] if p.get("name") not in (None, "unknown")), None)
    if bw and _i(bw.get("runs")) is not None:
        bo = balls_of(bw.get("overs"))
        quota = {"T20": 24, "T20I": 24, "ODI": 60, "T10": 12}.get(str(fmt or "").upper())
        econ = _i(bw.get("runs")) * 6 / bo if bo else None
        f = {"bowler": bw["name"], "overs": bw.get("overs"), "runs": _i(bw.get("runs")), "wickets": _i(bw.get("wicket")),
             "economy": round(econ, 2) if econ else None,
             "overs_left_in_quota": overs_txt(max(0, quota - bo)) if quota else None}
        w_ = _i(bw.get("wicket")) or 0
        L = [f"{bw['name']} ke figures: {bw.get('overs')} overs, {_i(bw.get('runs'))} runs, {w_} {'wicket' if w_ == 1 else 'wickets'}." +
             (f" Economy {econ:.1f} ki." if econ else ""),
             f"{bw['name']} ne ab tak {_i(bw.get('runs'))} runs diye hain {bw.get('overs')} overs mein" +
             (f", aur {overs_txt(max(0, quota - bo))} overs abhi baaki hain." if quota and quota > bo else ".")]
        out.append(Topic("bowler", "the current bowler's spell", f, 0.9 + (0.5 if w_ >= 2 or (econ and econ < 5) else 0), L))

    # projected score (first innings of a limited-overs game)
    if tot and not need and crr and done >= 18 and (snap.get("current_innings") in (1, None)):
        left = tot - done
        p1, p2 = round(runs + crr * left / 6), round(runs + (crr + 2) * left / 6)
        f = {"projected_at_current_rate": p1, "projected_if_two_more_per_over": p2, "current_rate": round(crr, 2)}
        L = [f"Is run rate se {team} lagbhag {p1} tak pahunchegi. Agar har over 2 run zyada aaye, to {p2}.",
             f"Projected score {p1} ka ban raha hai. Death overs mein tezi aayi to {p2} bhi ho sakta hai."]
        out.append(Topic("projected", "the projected score", f, 1.0, L))

    # momentum: last 5 overs against the 5 before
    per: dict[int, int] = {}
    for x in cur:
        o = int(float(x["ball_number"]))
        per[o] = per.get(o, 0) + (x.get("runs") or 0) + sum((x.get("extras") or {}).values())
    full = sorted(o for o in per if o < done // 6)
    if len(full) >= 10:
        a5, b5 = sum(per[o] for o in full[-5:]), sum(per[o] for o in full[-10:-5])
        if abs(a5 - b5) >= 10:
            f = {"runs_last_5_overs": a5, "runs_previous_5_overs": b5}
            L = [f"Momentum dekhiye: pichhle 5 overs mein {a5} runs, usse pehle ke 5 mein {b5}. " +
                 ("Batting team ne gear badal diya hai." if a5 > b5 else "Bowlers ne raftaar rok di hai."),
                 f"Pichhle 5 overs se {a5} runs aaye hain. " + ("Tezi saaf dikh rahi hai." if a5 > b5 else "Run flow kaafi dheema pad gaya hai.")]
            out.append(Topic("momentum", "momentum over the last overs", f, 1.2, L))

    # the batters at the crease
    if len(bats) == 2:
        f = {"batters": [{"name": p["name"], "runs": _i(p.get("score")), "balls": _i(p.get("balls")),
                          "fours": _i(p.get("fours")), "sixes": _i(p.get("sixes"))} for p in bats]}
        a, b = bats
        L = [f"Crease par {a['name']} {a.get('score')} aur {b['name']} {b.get('score')} par hain.",
             f"{a['name']} ne {a.get('balls')} balls mein {a.get('score')} banaye hain, saath mein {b['name']} {b.get('score')} par."]
        out.append(Topic("batters", "the two batters at the crease", f, 0.6, L))

    # match context (facts only)
    ctx = {k: v for k, v in (("series", info.get("series")), ("match", info.get("desc")), ("venue", info.get("venue"))) if v}
    if ctx:
        L = [f"Aapko bata dein, ye {ctx.get('series', 'series')} ka {ctx.get('match', 'match')} hai" + (f", {ctx['venue']} mein." if ctx.get("venue") else ".")]
        out.append(Topic("context", "the match context: series, stage, venue (only these facts)", ctx, 0.4, L))

    # plain score, always possible
    L = [f"{team} {runs} for {wkts}, {ov} overs ke baad.", f"Score ho gaya hai {runs} for {wkts}."]
    out.append(Topic("score", "the score", {"score": f"{runs}/{wkts}", "overs": ov}, 0.2, L))
    return out


class Picker:
    """Chooses the next topic: interesting first, never one that was used recently."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.used: dict[str, float] = {}
        self.line_used: dict[str, float] = {}

    def pick(self, topics: list[Topic]) -> Topic | None:
        now = self.clock()
        fresh = [t for t in topics if now - self.used.get(t.key, -1e9) >= COOLDOWN.get(t.key, 240)]
        if not fresh:
            return None
        # weighted choice so the same strong topic doesn't always win
        total = sum(t.weight for t in fresh)
        r, acc = random.random() * total, 0.0
        for t in fresh:
            acc += t.weight
            if r <= acc:
                break
        self.used[t.key] = now
        return t

    def builtin(self, t: Topic) -> str:
        """A built-in wording for the topic that hasn't been said recently."""
        now = self.clock()
        opts = sorted(t.lines, key=lambda x: self.line_used.get(re.sub(r"\d+", "#", x), 0))
        if not opts:
            return ""
        line = opts[0] if now - self.line_used.get(re.sub(r"\d+", "#", opts[0]), -1e9) > 600 else random.choice(opts)
        self.line_used[re.sub(r"\d+", "#", line)] = now
        return line
