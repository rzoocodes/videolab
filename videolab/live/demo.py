"""A simulated T20 chase that returns snapshots in the same shape as cricbuzz.fetch(), one ball per call.
For previewing the stream page and voice without a live match. The page shows a DEMO badge."""
from __future__ import annotations

import random

BAT = ["Rohit Sharma", "Shubman Gill", "Virat Kohli", "Suryakumar Yadav", "Hardik Pandya", "Rishabh Pant",
       "Ravindra Jadeja", "Axar Patel", "Kuldeep Yadav", "Jasprit Bumrah", "Mohammed Siraj"]
BOWL = ["Mitchell Starc", "Josh Hazlewood", "Pat Cummins", "Adam Zampa", "Glenn Maxwell"]
FIELD = ["Steve Smith", "Travis Head", "Glenn Maxwell", "Josh Inglis", "Cameron Green", "Mitchell Marsh"]
TEXT = {  # Cricbuzz-style wording, so the demo exercises the same shot/position parsing as a real match
    "0": ["good length outside off, left alone", "full on off, defended back to the bowler", "short of a length, beaten outside off",
          "tossed up, pushed to cover", "on the pads, tucked to short fine leg", "yorker, dug out to mid-on"],
    "1": ["full, driven to long-off", "short, pulled to deep square leg", "dabbed down to third man", "flicked to deep midwicket",
          "pushed to mid-on for a quick single", "worked off the pads to square leg"],
    "2": ["driven through the gap at deep cover", "pulled to deep midwicket", "flicked to deep backward square leg"],
    "3": ["driven to deep extra cover, they come back for the third"],
    "4": ["full and wide, driven through extra cover", "short, pulled to deep midwicket", "edged past slip to third man",
          "on the pads, flicked to fine leg", "short and wide, cut past point", "full, driven straight down the ground"],
    "6": ["tossed up, lofted over long-on", "short, pulled over deep square leg", "slog swept to cow corner",
          "full, launched over long-off"],
}
CATCH = ["edged to the keeper", "edged to first slip", "lofted to long-off", "top edge, taken at short fine leg",
         "pulled straight to deep midwicket", "driven to cover"]
OUTCOMES = [("0", .34), ("1", .33), ("2", .08), ("3", .01), ("4", .11), ("6", .065), ("W", .045), ("wd", .02)]


class Demo:
    def __init__(self, target: int = 186, seed: int | None = None):
        self.r = random.Random(seed)
        self.target = target
        self.runs = self.wkts = self.balls = 0
        self.bat = {n: {"r": 0, "b": 0, "4": 0, "6": 0} for n in BAT}
        self.order = 2
        self.striker, self.other = BAT[0], BAT[1]
        self.bowl = {n: {"b": 0, "m": 0, "r": 0, "w": 0} for n in BOWL}
        self.bowler = BOWL[0]
        self.recent: list[dict] = []
        self.over_bowler: list[str] = []
        self.done = None

    def _status(self) -> str:
        if self.done:
            return self.done
        return f"India need {self.target - self.runs} runs in {120 - self.balls} balls"

    def __call__(self) -> dict:
        if not self.done:
            self._ball()
        o = f"{self.balls // 6}.{self.balls % 6}" if self.balls % 6 else f"{self.balls // 6}"
        bats = [{"name": n, "is_striker": n == self.striker, "score": str(self.bat[n]["r"]), "balls": str(self.bat[n]["b"]),
                 "fours": str(self.bat[n]["4"]), "sixes": str(self.bat[n]["6"]),
                 "sr": f"{100 * self.bat[n]['r'] / max(1, self.bat[n]['b']):.1f}"} for n in (self.striker, self.other)]
        bw = self.bowl[self.bowler]
        bowlers = [{"name": self.bowler, "overs": f"{bw['b'] // 6}.{bw['b'] % 6}" if bw['b'] % 6 else str(bw['b'] // 6),
                    "maidens": str(bw["m"]), "runs": str(bw["r"]), "wicket": str(bw["w"]),
                    "eco": f"{6 * bw['r'] / max(1, bw['b']):.2f}"}]
        need = None if self.done else self.target - self.runs
        left = 120 - self.balls
        return {
            "demo": True, "match_title": "India vs Australia", "batting_team": "India", "batting_team_short_name": "IND",
            "current_innings": 2, "score": f"{self.runs}/{self.wkts} ({o} ov)", "crr": f"{6 * self.runs / max(1, self.balls):.2f}",
            "status": self._status(), "target": self.target, "runs_required": need,
            "required_run_rate": round(6 * need / left, 2) if need and left else None,
            "balls": list(reversed(self.recent[-12:])), "batsmen": bats, "bowlers": bowlers,
            "innings": [{"team": "AUS", "id": 1, "runs": self.target - 1, "wickets": 6, "overs": 20},
                        {"team": "IND", "id": 2, "runs": self.runs, "wickets": self.wkts, "overs": o}],
            "info": {"teams": {"IND": "India", "AUS": "Australia"}, "series": "Demo Series", "format": "T20",
                     "desc": "Demo match", "venue": "Demo Stadium"},
        }

    def _ball(self) -> None:
        if self.balls % 6 == 0 and (not self.over_bowler or len(self.over_bowler) * 6 == self.balls):
            choices = [b for b in BOWL if not self.over_bowler or b != self.over_bowler[-1]]
            self.bowler = self.r.choice(choices)
            self.over_bowler.append(self.bowler)
        out = self.r.choices([o for o, _ in OUTCOMES], [w for _, w in OUTCOMES])[0]
        bw, st = self.bowl[self.bowler], self.bat[self.striker]
        ball_no = f"{self.balls // 6}.{self.balls % 6 + 1}"
        rec = {"ball_number": float(ball_no), "over_number": self.balls // 6, "batsman": self.striker,
               "bowler": self.bowler, "runs": 0, "extras": None, "is_wicket": False, "display": out, "details": ""}
        pre = f"{self.bowler.split()[-1]} to {self.striker.split()[-1]}, "
        if out == "wd":
            self.runs += 1
            bw["r"] += 1
            rec.update(extras={"wide": 1}, display="Wd", details=pre + "wide, down the leg side")
            self.recent.append(rec)
            return self._check()
        self.balls += 1
        bw["b"] += 1
        st["b"] += 1
        if out == "W":
            self.wkts += 1
            bw["w"] += 1
            how = self.r.choice(["caught", "caught", "bowled", "lbw"])
            rec.update(is_wicket=True, display="W", details=pre + {
                "caught": f"out Caught by {self.r.choice(FIELD)}!! {self.r.choice(CATCH)}",
                "bowled": "out Bowled!! full and straight, misses the drive", "lbw": "out Lbw!! on the pads, missed the flick"}[how])
            if self.order < len(BAT):
                self.striker = BAT[self.order]
                self.order += 1
        else:
            r = int(out)
            self.runs += r
            bw["r"] += r
            st["r"] += r
            if r == 4:
                st["4"] += 1
            if r == 6:
                st["6"] += 1
            word = {0: "no run", 1: "1 run", 4: "FOUR", 6: "SIX"}.get(r, f"{r} runs")
            rec.update(runs=r, display=out, details=f"{pre}{word}, {self.r.choice(TEXT[out])}")
            if r % 2:
                self.striker, self.other = self.other, self.striker
        if self.balls % 6 == 0:
            self.striker, self.other = self.other, self.striker
        self.recent.append(rec)
        self._check()

    def _check(self) -> None:
        if self.runs >= self.target:
            self.done = f"India won by {10 - self.wkts} wkts"
        elif self.wkts >= 10 or self.balls >= 120:
            self.done = f"Australia won by {self.target - 1 - self.runs} runs"
