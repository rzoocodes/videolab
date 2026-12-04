"""Built-in commentary lines in English, for a commentator set to speak English (cricket.live_languages, e.g.
{swara: en}) when no AI writer is available. Same events and facts as the Hinglish lines in hinglish.py.
Numbers stay digits ("82 for 2"); they are shown and spoken as written.
"""
from __future__ import annotations

import random
import re

from .hinglish import _fresh, _int, detail   # detail: the descriptive part of Cricbuzz's own English text


def _overs(o) -> str:
    whole, _, b = str(o or "0").partition(".")
    w, b = int(whole or 0), int(b or 0)
    if w and b:
        return f"{w} point {b} overs"
    return f"{w} {'over' if w == 1 else 'overs'}" if w else f"{b} {'ball' if b == 1 else 'balls'}"


def score_line(snap: dict, parse_score) -> str:
    s = parse_score(snap.get("score"))
    if not s:
        return ""
    team = snap.get("batting_team") or snap.get("batting_team_short_name") or "They"
    return f"{team} {s[0]} for {s[1]}, after {_overs(s[2])}."


def chase(snap: dict) -> str:
    need = snap.get("runs_required")
    m = re.search(r"(\d+)\s+balls?", str(snap.get("status") or ""))
    if not need:
        return ""
    return f"{int(need)} needed to win" + (f", from {m.group(1)} balls." if m else ".")


def head(b: dict) -> str:
    _, n = divmod(round(float(b.get("ball_number") or 0) * 10), 10)
    bw = b.get("bowler") or ""
    if n == 1:
        return f"New over, {bw} to bowl. First ball"
    return _fresh("en_head", ["{bw} in", "{bw} again", "Next from {bw}", "{bw} runs in", "Here's {bw}",
                              "{bw} to bowl", "In comes {bw}"]).format(bw=bw)


def ball(e: dict, snap: dict, parse_score) -> str:
    k, b = e["kind"], e.get("ball") or {}
    bat, bw = b.get("batsman") or "", b.get("bowler") or ""
    h, d = head(b), detail(b)
    dd = f", {d}" if d else ""
    n = b.get("runs") or 0
    if k == "four":
        line = _fresh("en_four", [f"FOUR! {h}{dd}, and that races away to the rope!",
                                  f"Lovely shot! {h}{dd}, and {bat} finds the boundary.",
                                  f"{h}{dd}... through the gap, and that's FOUR!",
                                  f"Four more! {h}{dd}. The fielder had no chance.",
                                  f"{h}{dd}, and {bat} times that beautifully for four.",
                                  f"What timing! {h}{dd}, all the way to the fence."])
    elif k == "six":
        line = _fresh("en_six", [f"SIX! {h}{dd}, and that's gone into the stands!",
                                 f"Massive! {h}{dd}, and {bat} sends it miles!",
                                 f"{h}{dd}... that is HUGE! What a hit from {bat}!",
                                 f"Six! {h}{dd}. The crowd are on their feet!",
                                 f"{h}{dd}, and that's out of here! Big six from {bat}."])
    elif k == "extra":
        t = next(iter(b.get("extras") or {"wide": 1}))
        line = f"{h}. " + {"wide": "Wide called, one extra.", "noball": "No ball! An extra run, and a free hit to come.",
                           "legbyes": "Leg byes taken.", "byes": "Byes taken."}.get(t, "An extra run.")
    elif k == "runs":
        done = _fresh("en_runs2", [f"they come back for {n}.", f"good running, {n} runs.", f"{n} more to the total.",
                                   f"they hurry through for {n}."]) if n > 1 else \
            _fresh("en_runs1", ["a single.", "one run, and the strike changes.", "they pick up a single.",
                                "an easy single.", "just the one.", "a quick single to keep things moving."])
        line = f"{h}{dd}, {done}"
    else:
        line = f"{h}{dd}. " + _fresh("en_dot", ["No run.", "Dot ball.", "No run there.", f"Good ball from {bw}, no run.",
                                                "Nothing doing.", "Another dot, the pressure builds.", "Defended, no run.",
                                                "No gap found.", "Tight bowling."])
    s = parse_score(snap.get("score"))
    if s and e.get("say_score", random.random() < 0.5):
        line += " " + _fresh("en_score", ["{r} for {w}.", "That's {r} for {w}.", "The score, {r} for {w}."]).format(r=s[0], w=s[1])
    return re.sub(r"\s+", " ", line).strip()


def wicket(e: dict, snap: dict, parse_score) -> str:
    b = e.get("ball") or {}
    bat, bw = b.get("batsman") or "", b.get("bowler") or ""
    d = detail(b)
    det = str(b.get("details") or "")
    how = ""
    m = re.search(r"caught by ([A-Za-z .'-]+?)(?:!|$|\s{2})", det, re.I)
    if m:
        how = f"Taken by {m.group(1).strip()}."
    elif re.search(r"\bbowled\b", det, re.I):
        how = "Bowled him! Stumps all over the place."
    elif re.search(r"\blbw\b", det, re.I):
        how = "LBW! The finger goes up."
    elif re.search(r"run out", det, re.I):
        how = "Run out!"
    elif re.search(r"stumped", det, re.I):
        how = "Stumped!"
    first = random.choice([f"OUT! {head(b)}{', ' + d if d else ''}... and {bat} has to go!",
                           f"Wicket! Big blow, {bat} is out. {bw} strikes.",
                           f"Gone! {bw} gets rid of {bat}."])
    return re.sub(r"\s+", " ", f"{first} {how} {score_line(snap, parse_score)}").strip()


def line(eng, e: dict, snap: dict) -> str:
    from .engine import parse_score

    k = e["kind"]
    if k in ("four", "six", "dot", "runs", "extra"):
        return ball(e, snap, parse_score)
    if k == "wicket":
        return wicket(e, snap, parse_score)
    sc, ch = score_line(snap, parse_score), chase(snap)
    if k == "milestone":
        what = "fifty" if e["mark"] == 50 else "hundred" if e["mark"] == 100 else f"{e['mark']}"
        balls = f", from just {e['balls']} balls" if e.get("balls") else ""
        return f"That's the {what} for {e['name']}{balls}! What an innings this is."
    if k == "over":
        runs = sum((x.get("runs") or 0) + sum((x.get("extras") or {}).values()) for x in eng.balls.values()
                   if x.get("innings") == snap.get("current_innings") and int(float(x["ball_number"])) == e["over"] - 1)
        return f"End of the over, {runs} {'run' if runs == 1 else 'runs'} from it. {sc} {ch}".strip()
    if k == "innings":
        return f"That's the end of the innings. {sc} {ch}".strip()
    if k == "result":
        st = re.sub(r"\bwkts?\b", "wickets", e.get("status") or "")
        return f"And that's the match! {st}. Thanks for watching, and do subscribe to the channel."
    if k == "status":
        return f"Play has stopped for now. {sc}".strip()
    if k == "welcome":
        return f"Hello and welcome to live cricket! {sc} {ch}".strip()
    if k == "summary":
        bats = [p for p in snap.get("batsmen") or [] if p.get("name") not in (None, "unknown")][:2]
        who = " and ".join(f"{p['name']} on {_int(p.get('score')) or 0}" for p in bats)
        return f"{sc} {ch} At the crease, {who}.".strip() if who else sc
    return ""


def check(e: dict, name: str) -> str:
    if e["kind"] == "check":
        return random.choice([f"Hold on! Did that carry? The umpires are checking, and {name} waits.",
                              f"Big appeal! The fielders are confident, it's going upstairs. {name} waits.",
                              "This is close! The decision goes to the third umpire, all eyes on the screen."])
    return random.choice([f"Not out! {name} survives.", f"Not out! The replays are clear, {name} stays.",
                          f"The decision is in: not out! {name} carries on."])


def topic(t) -> str:
    """An English line for a filler topic (topics.Topic), from its facts."""
    f, k = t.facts or {}, t.key
    if k == "chase":
        return random.choice([f"{f['runs_needed']} needed from {f['balls_left']} balls, about {f['per_over_needed']} an over, with {f['wickets_in_hand']} wickets in hand.",
                              f"The required rate is {f['required_rate']}, with {f['overs_left']} overs left. One big over changes everything."])
    if k == "compare":
        d = f.get("difference_runs") or 0
        return (f"At this stage of the first innings it was {f['other_innings_same_stage']}. They're {abs(d)} runs {'ahead' if d > 0 else 'behind'}."
                if d else f"Dead level! The first innings was also {f['other_innings_same_stage']} at this stage.")
    if k == "drought":
        return random.choice([f"{f['balls_without_boundary']} balls without a boundary now. The bowlers have tightened the screws.",
                              f"No four or six in the last {f['balls_without_boundary']} balls. The pressure is building."])
    if k == "dots":
        return f"{f['dot_balls_in_last_12']} dot balls in the last 12. That's the kind of pressure that brings wickets."
    if k == "phase":
        w = f['wickets_in_phase']
        return f"We're in the {f['phase']}, overs {f['overs']}. {f['runs_in_phase']} runs and {w} {'wicket' if w == 1 else 'wickets'} in this phase so far."
    if k == "partnership":
        return random.choice([f"This pair have added {f['partnership_runs']} from {f['partnership_balls']} balls. They're reading each other well.",
                              f"The partnership is worth {f['partnership_runs']} now, from {f['partnership_balls']} balls. The bowling side need a wicket."])
    if k == "milestone":
        word = "fifty" if f["milestone"] == 50 else "hundred" if f["milestone"] == 100 else str(f["milestone"])
        return f"{f['batter']} is on {f['runs']}, just {f['runs_short']} away from a {word}."
    if k == "new_batter":
        return random.choice([f"{f['batter']} is still settling in, {f['balls']} balls faced. The most dangerous time to bowl at him.",
                              f"{f['batter']} needs a little time out there. This is the bowler's chance."])
    if k == "bowler":
        w = f.get("wickets") or 0
        econ = f" An economy of {f['economy']:.1f}." if f.get("economy") else ""
        return f"{f['bowler']}'s figures: {f['overs']} overs, {f['runs']} runs, {w} {'wicket' if w == 1 else 'wickets'}.{econ}"
    if k == "projected":
        return random.choice([f"At this rate they're heading for about {f['projected_at_current_rate']}. Two more an over and it's {f['projected_if_two_more_per_over']}.",
                              f"The projected score is around {f['projected_at_current_rate']}, and {f['projected_if_two_more_per_over']} if they cut loose at the death."])
    if k == "momentum":
        a, b = f["runs_last_5_overs"], f["runs_previous_5_overs"]
        return f"{a} runs in the last 5 overs, against {b} in the 5 before. " + \
            ("The batting side have shifted gears." if a > b else "The bowlers have slowed things right down.")
    if k == "batters":
        bs = f.get("batters") or []
        if len(bs) == 2:
            a, b = bs
            return f"At the crease, {a['name']} on {a.get('runs')} and {b['name']} on {b.get('runs')}."
        return ""
    if k == "context":
        return f"Just to remind you, this is the {f.get('match', 'match')} of the {f.get('series', 'series')}" + \
            (f", at {f['venue']}." if f.get("venue") else ".")
    if k == "score":
        sc = str(f.get("score") or "").replace("/", " for ")
        return f"The score, {sc}" + (f", after {_overs(f.get('overs'))}." if f.get("overs") else ".")
    return ""


REACT = {
    "over": ["That over belonged to the bowler, a really tight line.", "Good rotation of the strike there, no pressure allowed to build.",
             "The captain might want to think about a field change now.", "Let's see if the batting side shift gears next over.",
             "A decent over, but that one loose ball cost them.", "Overs like that are how the balance of a match shifts."],
    "dots": ["The dots are piling up. Expect the batter to try something different.", "Dot after dot! They need to find a way to rotate the strike.",
             "The bowler has found the line, runs are hard to come by.", "This is when mistakes happen, the fielders need to be alert."],
    "six": ["What a shot! Hit with everything, that ball might still be in the air.", "Shots like that change the course of a match.",
            "Look at the timing! Right out of the middle."],
    "four": ["Beautiful shot, read the gap perfectly.", "The fielder had absolutely no chance.", "A really important boundary for the run rate."],
    "wicket": ["That's a big wicket! The new batter is under pressure now.", "The bowler set that up beautifully, top bowling.",
               "This wicket could turn the match."],
    "milestone": ["A superb innings! Patience and aggression, both on show.", "Take a bow! What batting this is."],
    "welcome": ["Thank you! A thrilling contest under way, let's enjoy every ball."],
}


def reaction(e: dict) -> str:
    return random.choice(REACT.get(e.get("about"), REACT["four"]))


def agree() -> str:
    return random.choice(["Good point, and one more thing. ", "Absolutely. ", "Yes, and here's another thing. ", "I agree. "])
