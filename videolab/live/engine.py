"""Live engine: poll a score source, turn changes into events (four, six, wicket, milestone, over, innings, result),
write a Hindi commentary line for each and voice it, and push everything to the stream page."""
from __future__ import annotations

import hashlib
import math
import random
import re
import threading
import time
from pathlib import Path
from typing import Callable

from . import fieldset, hindi, shots, topics as tp


def _text(b: dict) -> str:
    """A ball's commentary from both sources (Cricbuzz first, then Cricinfo's), for shot directions."""
    return " ".join(x for x in (b.get("details"), b.get("cricinfo")) if x)

# an appeal or a check upstairs, and its outcome, from the ball's text (it grows while the umpires look at it)
APPEAL = re.compile(r"did (?:that|it|he|she) carry|third umpire|tv umpire|upstairs|referr|soft signal|under review|"
                    r"\bdrs\b|\breview|was there an? (?:inside |outside |faint )?edge|big appeal|loud appeal|"
                    r"huge appeal|appeal|close call|did (?:that|it) hit|clean catch|grassed", re.IGNORECASE)
NOT_OUT = re.compile(r"\bnot out\b|\bsurvives?\b|bump ball|overturned|bat first|\bmissing\b|turned down|"
                     r"umpire says no|stays not out|hit the ground", re.IGNORECASE)
# Cricbuzz's lines between the balls: a review or appeal there, and the on-field call that isn't the verdict yet
NOTE_APPEAL = re.compile(r"\bstumping\b|\breviews?\b|\breferr|appeal|third umpire|tv umpire|upstairs|\bdrs\b", re.IGNORECASE)
ONFIELD = re.compile(r"(?:original|on[- ]field)\s+(?:decision|call)\s+(?:is|was|of)\s+not(?:\s+out)?", re.IGNORECASE)
# the stream screen's layout ("" = current, "dark" = field + R1 dark panel, "light" = field + R2 light panel)
LAYOUT_FILE = Path(__file__).resolve().parents[2] / "projects" / "cricket" / "live" / "layout.txt"
RESULT = re.compile(r"\b(won|drawn|tied|abandoned|no result)\b", re.IGNORECASE)
BREAK = re.compile(r"\b(innings break|stumps|lunch|tea|drinks|rain|bad light|delayed|toss)\b", re.IGNORECASE)
PRIORITY = {"result": 9, "wicket": 8, "check": 7, "decision": 7, "milestone": 7, "innings": 7, "six": 6, "four": 5, "over": 4, "status": 4,
            "welcome": 4, "extra": 2, "runs": 1, "dot": 0, "summary": 3}

LINES = {
    "four": ["चौका! {bat} ने शानदार शॉट लगाया, गेंद सीधी बाउंड्री के पार।", "{bat} का बल्ला बोला, चार रन!",
             "क्या शॉट है! {bat} को मिला चौका।", "गैप ढूँढ लिया {bat} ने, और ये रहा चौका!",
             "चार रन! {bowler} की गेंद पर {bat} ने कोई गलती नहीं की।"],
    "six": ["छक्का! {bat} ने गेंद को स्टैंड्स में भेज दिया!", "बड़ा शॉट... और ये छह रन! {bat}!",
            "आसमान छूता छक्का! {bat} पूरी लय में हैं।", "{bowler} की गेंद पर {bat} का ज़ोरदार छक्का!"],
    "wicket": ["आउट! {bat} पवेलियन लौट गए। {bowler} को मिला विकेट।", "विकेट! बड़ा झटका, {bat} आउट।",
               "और ये गया! {bowler} ने {bat} को चलता किया।"],
    "dot": ["डॉट बॉल।", "अच्छी गेंद, कोई रन नहीं।", "{bowler} की कसी हुई गेंद।"],
    "runs": ["{bat} ने {runs} रन लिए।", "{runs} रन और जुड़े।"],
    "wide": ["वाइड बॉल, एक अतिरिक्त रन।"],
    "noball": ["नो बॉल! अतिरिक्त रन मिला।"],
    "legbyes": ["लेग बाई के रन।"],
    "byes": ["बाई के रन।"],
}
HOW = [(r"caught by ([A-Za-z .'-]+?)(?:!|$|\s{2})", "{f} ने कैच पकड़ा।"), (r"\bbowled\b", "बोल्ड! गिल्लियाँ बिखर गईं।"),
       (r"\blbw\b", "एलबीडब्ल्यू! अंपायर ने उंगली उठा दी।"), (r"run out", "रन आउट!"), (r"stumped", "स्टंप आउट!")]


def parse_score(s: str | None) -> tuple[int, int, str] | None:
    m = re.match(r"\s*(\d+)(?:/(\d+))?\s*\(([\d.]+)", str(s or ""))
    if not m:
        return None
    ov = m.group(3)
    whole, _, balls = ov.partition(".")
    if balls == "6":  # Cricbuzz writes a finished over as 19.6
        ov = str(int(whole) + 1)
    return int(m.group(1)), int(m.group(2) or 0), ov


def _int(v) -> int | None:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


class Engine:
    def __init__(self, source: Callable[[], dict], names: hindi.Names, *, voice: Callable[[str], tuple[str, float]] | None,
                 interval: float = 10, idle_summary: float = 75, chatter: float | None = 3, writer=None, log=print):
        self.source, self.names, self.voice, self.interval, self.idle, self.log = source, names, voice, interval, idle_summary, log
        # commentators: `voice` may be {name: voice} for a two-person box; the first name is the lead (calls the
        # balls), the last is the expert (reacts and analyses between balls)
        self.cast = list(voice) if isinstance(voice, dict) else []
        self.lead = self.cast[0] if self.cast else None
        self.expert = self.cast[-1] if len(self.cast) > 1 else None
        self.langs: dict = {}        # commentator -> "en" for an English speaker (default: Hindi/Hinglish)
        self.fill_n = 0
        self._claude_line = False
        self.writer = writer  # Claude line writer (writer.Writer) or None for the built-in lines
        self.topics = ["the match situation", "the two batters", "the bowler's spell", "the partnership",
                       "momentum in the last few overs", "the required rate or the lead"]
        self.chatter = chatter  # seconds of quiet before the commentator fills in (score, batters, rates); None = off
        self.busy_until = 0.0
        self.prep = 3.5
        self.last_filler = ""  # seconds it takes to write + voice a line (measured as we go)  # when the page should be done playing what we already sent
        self.fill_i = 0
        self.state: dict = {"mode": "soon", "score": None}
        self.prev: dict | None = None
        self.seen: set[str] = set()
        self.balls: dict[str, dict] = {}  # every ball seen this session (feed only shows ~12)
        self.listeners: list[Callable[[dict], None]] = []
        self.events: list[dict] = []
        self.eid = 0
        self.last_spoke = time.time()
        self.manual: dict = {}  # mode override + message from the control page
        self.muted = False
        self._stop = threading.Event()
        # live: chatter (fillers, the partner's replies) is written and voiced on the side so the feed keeps being
        # checked; a ball that arrives meanwhile goes first and the stale chatter is dropped. Replays stay in line.
        self.background = True
        self.ball_gen = 0
        self._talks: list[threading.Thread] = []
        self._behind = 0
        # clock: real time live; a replay swaps in a virtual clock (now / sleep / spent)
        self.now, self.sleep, self.spent = time.time, self._stop.wait, (lambda dt: None)
        self.last_spoke = self.now()
        # pacing: after a ball the crowd gets a few seconds; filler lines need a real gap between them
        self.breath_until = 0.0
        self.next_filler_at = 0.0
        self.picker = tp.Picker(clock=lambda: self.now())
        # match memory for the writer, and a record of every line for the scorecard
        self.said: list[str] = []
        self.story: list[str] = []
        self.since_score = 0
        self.lines: list[dict] = []
        self.started = self.now()
        self.resumed = False

    # ------------------------------------------------------------------ plumbing
    def subscribe(self, fn: Callable[[dict], None]) -> Callable[[], None]:
        self.listeners.append(fn)
        return lambda: self.listeners.remove(fn) if fn in self.listeners else None

    def _push(self, msg: dict) -> None:
        for fn in list(self.listeners):
            try:
                fn(msg)
            except Exception:
                pass

    def control(self, mode: str | None = None, message: str | None = None, muted: bool | None = None,
                layout: str | None = None) -> dict:
        if layout is not None and re.fullmatch(r"[a-z ]{0,40}", layout):
            self.manual["layout"] = layout
            try:                                   # remembered across restarts
                LAYOUT_FILE.parent.mkdir(parents=True, exist_ok=True)
                LAYOUT_FILE.write_text(layout)
            except OSError:
                pass
        if mode is not None:
            self.manual["mode"] = mode or None
        if message is not None:
            self.manual["message"] = message
        if muted is not None:
            self.muted = muted
        self.state = self._public(self.prev or {})
        self._push({"type": "state", "state": self.state})
        return self.state

    def _layout(self) -> str:
        if "layout" not in self.manual:
            try:
                v = LAYOUT_FILE.read_text().strip()
            except OSError:
                v = ""
            self.manual["layout"] = v if re.fullmatch(r"[a-z ]{0,40}", v) else ""
        return self.manual["layout"]

    def run(self) -> None:
        while not self._stop.is_set():
            self.run_once()

    def run_once(self) -> None:
        """One step: poll when due, else maybe a filler line; then wait half a second (virtual in a replay)."""
        now = self.now()
        try:
            if now >= getattr(self, "_next_poll", 0.0):
                self._next_poll = now + self.interval
                self.tick()
            elif (self.chatter is not None and self.prev and not self.muted and self.state.get("mode") == "live"
                  and now >= max(self.busy_until, self.breath_until) and now >= self.next_filler_at
                  and not self._ball_due(now) and not self._talking()):
                # talk less, say more: a filler only after the crowd has had its moment, and never two close together
                gen, snap0 = self.ball_gen, self.prev

                def chat():
                    ev = {"kind": "filler"}
                    speech, caption = self._compose(ev, snap0)
                    if speech and self._emit(ev, speech, caption, gen=gen):
                        # a real box: the partner often picks up the point (always answers a question)
                        if self.expert and (ev.get("ask") or random.random() < 0.5) and not self._ball_due(self.now(), 8):
                            self._reply(ev, "filler", snap0, gen=gen)
                self._side(chat)
                hot = self._intensity()
                self.next_filler_at = self.now() + random.uniform(*((16, 24) if hot > .7 else (26, 38) if hot > .4 else (32, 48)))
        except Exception as e:  # keep streaming through network blips
            self.log(f"  feed error: {e}")
        self.sleep(0.5)

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------------ one poll
    def _ball_innings(self, snap: dict, b: dict):
        inn = snap.get("current_innings")
        s = parse_score(snap.get("score"))
        try:
            if inn and s and float(b.get("ball_number") or 0) > float(s[2]) + 0.05:
                return inn - 1
        except (TypeError, ValueError):
            pass
        return inn

    def tick(self) -> None:
        snap = self.source()
        # Cricbuzz's servers sometimes hand back an older copy for a few seconds: never step the board backwards
        p, q = self._progress(snap), self._progress(self.prev) if self.prev else None
        if p is not None and q is not None and 0 < q - p <= 6:
            self._behind += 1
            if self._behind < 5:          # five stale copies in a row = a real correction by the scorers
                return
        self._behind = 0
        first = self.prev is None
        events = [] if first else self._diff(self.prev, snap)
        # one entry per delivery: innings | ball number | n-th delivery with that number (wides share it).
        # The latest snapshot always wins, so a ball the scorers correct (2 -> 4) replaces the old version.
        groups: dict[tuple, list] = {}
        for b in reversed(snap.get("balls") or []):    # snapshots are newest first
            groups.setdefault((self._ball_innings(snap, b), round(float(b.get("ball_number") or 0), 1)), []).append(b)
        drama = []
        for (inn, bn), grp in groups.items():
            for i, b in enumerate(grp):
                key = f"{inn}|{bn}|{i}"
                old = self.balls.get(key)
                if old is not None and not first and not b.get("is_wicket"):
                    drama += self._appeal_news(old, b)
                self.balls[key] = {**b, "innings": inn}
            for k in [k for k in self.balls if k.startswith(f"{inn}|{bn}|") and int(k.rsplit("|", 1)[1]) >= len(grp)]:
                del self.balls[k]                       # a delivery the scorers removed
        try:
            drama += self._note_news(snap, first)
        except Exception as ex:  # noqa: BLE001 - never stop the stream over a commentary line
            self.log(f"  ! couldn't read a review line: {ex}")
        self.prev = snap
        for e in events:                  # a new ball whose text already has an appeal in it
            b = e.get("ball") or {}
            if not b.get("is_wicket") and APPEAL.search(str(b.get("details") or "")):
                e["appeal"] = "not out" if NOT_OUT.search(str(b.get("details"))) else "checking"
        events += drama
        if drama:
            self.ball_gen += 1            # chatter written before the appeal is stale
        self.state = self._public(snap)
        new_balls = [e for e in events if e.get("ball")]
        if new_balls:
            self.ball_gen += 1            # chatter written before this ball is now stale
            now = self.now()
            self.ball_seen = (getattr(self, "ball_seen", []) + [now] * len(new_balls))[-12:]
        # "calling": the page keeps the old board until the spoken call for these balls arrives
        self._push({"type": "state", "state": self.state, "calling": len(new_balls)})
        try:
            self._record(snap, events, bool(new_balls))
        except Exception as ex:  # noqa: BLE001 - recording must never stop the stream
            self.log(f"  ! couldn't save the match for the recap: {ex}")
        if first and parse_score(snap.get("score")):
            if self._seen_recently(snap):
                self.resumed = True
                self.log("  resuming this match (welcomed less than 3 hours ago): no welcome line")
            else:
                events.append({"kind": "welcome"})
        if not events and self.chatter is None and self.now() - self.last_spoke > self.idle and parse_score(snap.get("score")) \
                and not RESULT.search(str(snap.get("status") or "")):
            events.append({"kind": "summary"})
        self._announce(events, snap)

    def _diff(self, a: dict, b: dict) -> list[dict]:
        ev = []
        inn = b.get("current_innings")
        new = []
        # same keys as tick(): a delivery is new if its slot is empty, or if the scorers changed it into a
        # boundary or a wicket (a 2 corrected to a 4 still gets its FOUR call)
        count: dict[tuple, int] = {}
        for x in reversed(b.get("balls") or []):
            xi = self._ball_innings(b, x)
            bn = round(float(x.get("ball_number") or 0), 1)
            i = count[(xi, bn)] = count.get((xi, bn), -1) + 1
            if xi != inn:
                continue
            old = self.balls.get(f"{xi}|{bn}|{i}")
            if old is None or (old.get("display") != x.get("display") and x.get("display") in ("4", "6", "W")):
                new.append(x)
        for x in sorted(new, key=lambda x: x["ball_number"]):
            kind = "wicket" if x.get("is_wicket") else "six" if x.get("runs") == 6 else "four" if x.get("runs") == 4 \
                else "extra" if x.get("extras") else "dot" if not x.get("runs") else "runs"
            ev.append({"kind": kind, "ball": x, "dir": shots.direction(shots.parse(_text(x))), "seen": self.now()})
            o, b6 = divmod(round(float(x["ball_number"]) * 10), 10)
            if b6 == 6 and not x.get("extras"):
                ev.append({"kind": "over", "over": o + 1})
        # batter milestones
        before = {p.get("name"): _int(p.get("score")) for p in a.get("batsmen") or []}
        for p in b.get("batsmen") or []:
            r0, r1 = before.get(p.get("name")), _int(p.get("score"))
            if r0 is not None and r1 is not None:
                for mark in (50, 100, 150, 200):
                    if r0 < mark <= r1:
                        ev.append({"kind": "milestone", "name": p.get("name"), "mark": mark, "runs": r1,
                                   "balls": _int(p.get("balls"))})
        if a.get("current_innings") and b.get("current_innings") and a.get("current_innings") != b.get("current_innings"):
            ev.append({"kind": "innings"})
        sa, sb = str(a.get("status") or ""), str(b.get("status") or "")
        if sa != sb and RESULT.search(sb):
            ev.append({"kind": "result", "status": sb})
        elif sa != sb and BREAK.search(sb):
            ev.append({"kind": "status", "status": sb})
        return ev

    # ------------------------------------------------------------------ commentary
    def _chase(self, snap: dict) -> str:
        need = snap.get("runs_required")
        m = re.search(r"(\d+)\s+balls?", str(snap.get("status") or ""))
        if need:
            return f"जीत के लिए {hindi.num(int(need))} रन चाहिए" + (f", {hindi.num(int(m.group(1)))} गेंदों में।" if m else "।")
        return ""

    def _score_line(self, snap: dict) -> str:
        s = parse_score(snap.get("score"))
        if not s:
            return ""
        team = (snap.get("info") or {}).get("teams", {}).get(snap.get("batting_team_short_name")) or snap.get("batting_team") or ""
        team_hi = {"India": "भारत", "New Zealand": "न्यूज़ीलैंड", "Australia": "ऑस्ट्रेलिया", "England": "इंग्लैंड",
                   "Pakistan": "पाकिस्तान", "South Africa": "दक्षिण अफ्रीका", "Sri Lanka": "श्रीलंका",
                   "Bangladesh": "बांग्लादेश", "Afghanistan": "अफ़ग़ानिस्तान", "West Indies": "वेस्टइंडीज़"}.get(team, "")
        return f"{team_hi + ' का ' if team_hi else ''}स्कोर {hindi.score(s[0], s[1])}, {hindi.overs(s[2])} के बाद।"

    def _line(self, e: dict, snap: dict) -> str:
        k = e["kind"]
        b = e.get("ball") or {}
        ctx = {"bat": self.names.hi(b.get("batsman")), "bowler": self.names.hi(b.get("bowler")),
               "runs": hindi.num(b.get("runs") or 0)}
        if k in ("four", "six", "dot", "runs", "extra"):
            return self._ball_line(e, snap, ctx)
        if k == "wicket":
            p = shots.parse(_text(b))
            act = shots.action(p, ctx["bat"])
            line = self._head(b, ctx, p) + (f" {act}... " if act else " ") + random.choice(LINES["wicket"]).format(**ctx)
            for pat, say in HOW:
                m = re.search(pat, str(b.get("details") or ""), re.IGNORECASE)
                if m:
                    line += " " + say.format(f=self.names.hi(m.group(1).strip()) if m.groups() else "")
                    break
            return f"{line} {self._score_line(snap)}"
        if k == "milestone":
            name = self.names.hi(e["name"])
            what = "अर्धशतक" if e["mark"] == 50 else "शतक" if e["mark"] == 100 else f"{hindi.num(e['mark'])} रन"
            balls = f", सिर्फ {hindi.num(e['balls'])} गेंदों में" if e.get("balls") else ""
            return f"{name} का {what} पूरा{balls}! क्या पारी खेली है।"
        if k == "over":
            runs = sum((x.get("runs") or 0) + sum((x.get("extras") or {}).values()) for x in self.balls.values()
                       if x.get("innings") == snap.get("current_innings") and int(float(x["ball_number"])) == e["over"] - 1)
            return f"ओवर खत्म। इस ओवर से {hindi.num(runs)} रन आए। {self._score_line(snap)} {self._chase(snap)}"
        if k == "innings":
            return f"पारी बदल गई है। {self._score_line(snap)} {self._chase(snap)}"
        if k == "result":
            return f"मैच खत्म! {self._result_hi(e['status'])} देखने के लिए शुक्रिया, चैनल को सब्सक्राइब ज़रूर करें।"
        if k == "status":
            return f"खेल अभी रुका हुआ है। {self._score_line(snap)}"
        if k == "welcome":
            return f"नमस्कार, लाइव क्रिकेट में आपका स्वागत है। {self._score_line(snap)} {self._chase(snap)}"
        if k == "summary":
            bats = [p for p in snap.get("batsmen") or [] if p.get("name") not in (None, "unknown")]
            who = " और ".join(f"{self.names.hi(p['name'])} {hindi.num(_int(p.get('score')) or 0)}" for p in bats[:2])
            return f"{self._score_line(snap)} {self._chase(snap)} क्रीज़ पर हैं {who}।" if who else self._score_line(snap)
        return ""

    # ---- ball by ball, the way Hindi live commentators read it
    def _head(self, b: dict, ctx: dict, p: dict) -> str:
        _, n = divmod(round(float(b.get("ball_number") or 0) * 10), 10)
        new_over = f"नया ओवर, गेंदबाज़ी पर {ctx['bowler']}। " if n == 1 else ""
        intro = random.choice(["{bw} की गेंद", "{bw} ने गेंद डाली", "गेंद डालेंगे {bw}", "{bw} की अगली गेंद"])
        if new_over:
            intro = "पहली गेंद"
        deliv = p.get("delivery")
        return new_over + intro.format(bw=ctx["bowler"]) + (f", {deliv}" if deliv else "") + "।"

    def _ball_line(self, e: dict, snap: dict, ctx: dict) -> str:
        k, b = e["kind"], e.get("ball") or {}
        p = shots.parse(_text(b))
        act = shots.action(p, ctx["bat"])
        head = self._head(b, ctx, p)
        a = f" {act}," if act else ""
        n = b.get("runs") or 0
        if k == "four":
            line = f"चौका! {head}{a} गेंद सीमा रेखा के पार, चार रन!"
        elif k == "six":
            line = f"छक्का! {head}{a} गेंद सीधे दर्शकों के बीच, छह रन!"
        elif k == "extra":
            t = next(iter(b.get("extras") or {"wide": 1}))
            line = f"{head} " + random.choice(LINES.get(t, LINES["wide"]))
        elif k == "runs":
            done = random.choice(["{n} रन मिलेंगे।", "दौड़कर {n} रन पूरे किए।", "{n} रन और जुड़ गए।"]) if n > 1 else \
                random.choice(["एक रन मिलेगा।", "एक रन लेकर स्ट्राइक बदल ली।", "एक रन, स्ट्राइक बदल जाएगी।"])
            line = f"{head}{a} {done.format(n=hindi.num(n))}"
        else:
            line = f"{head}{(' ' + act + '।') if act else ''} " + random.choice(
                ["कोई रन नहीं।", "रन बनाने का कोई मौका नहीं।", "डॉट बॉल।", "कोई रन नहीं मिलेगा।"])
        s = parse_score(snap.get("score"))
        if s and random.random() < 0.7:
            line += f" स्कोर {hindi.score(s[0], s[1])}।"
        return re.sub(r"\s+", " ", line).replace(",,", ",").strip()

    # ---- filling the quiet between balls, like a TV/radio commentator
    def _filler(self, snap: dict) -> str:
        makers = [self._f_score, self._f_batters, self._f_target, self._f_bowler, self._f_partnership, self._f_rate]
        for _ in range(len(makers)):
            fn = makers[self.fill_i % len(makers)]
            self.fill_i += 1
            text = fn(snap)
            if text:
                self.last_filler = fn.__name__
                return text
        return ""

    def _f_score(self, snap: dict) -> str:
        s = parse_score(snap.get("score"))
        return random.choice(["अगर स्कोर की बात करें तो ", "एक नज़र स्कोर पर, ", ""]) + self._score_line(snap) if s else ""

    def _f_batters(self, snap: dict) -> str:
        bats = [p for p in snap.get("batsmen") or [] if p.get("name") not in (None, "unknown")][:2]
        if not bats:
            return ""
        parts = []
        for p in bats:
            r, bl = _int(p.get("score")), _int(p.get("balls"))
            if r is None:
                continue
            made = "एक रन बनाया है" if r == 1 else f"{hindi.num(r)} रन बनाए हैं"
            faced = "एक गेंद का सामना किया है" if bl == 1 else f"{hindi.num(bl)} गेंदों का सामना किया है"
            parts.append(f"{self.names.hi(p['name'])} ने {made}" + (f", {faced}" if bl else ""))
        return ("क्रीज़ पर मौजूद बल्लेबाज़ों की बात करें, तो " + "। और ".join(parts) + "।") if parts else ""

    def _f_target(self, snap: dict) -> str:
        chase = self._chase(snap)
        if chase:
            rrr = snap.get("required_run_rate")
            return chase + (f" आस्किंग रेट {hindi.dec(rrr)} का।" if rrr else "")
        inns = snap.get("innings") or []
        bat = snap.get("batting_team_short_name")
        if len(inns) < 2 or not bat:
            return ""
        mine = sum(_int(i.get("runs")) or 0 for i in inns if i.get("team") == bat)
        theirs = sum(_int(i.get("runs")) or 0 for i in inns if i.get("team") != bat)
        d = mine - theirs
        if d == 0:
            return "दोनों टीमें अभी बराबरी पर हैं।"
        return f"कुल बढ़त अब {hindi.num(d)} रनों की हो चुकी है।" if d > 0 else f"अभी भी {hindi.num(-d)} रन पीछे हैं।"

    def _f_bowler(self, snap: dict) -> str:
        bw = [p for p in snap.get("bowlers") or [] if p.get("name") not in (None, "unknown")]
        if not bw:
            return ""
        p = bw[0]
        r, w = _int(p.get("runs")), _int(p.get("wicket"))
        if r is None:
            return ""
        figs = f"{hindi.overs(p.get('overs') or 0)} में {hindi.num(r)} रन देकर " + \
            (f"{hindi.num(w)} विकेट" if w else "अभी तक कोई विकेट नहीं")
        return f"गेंदबाज़ी कर रहे हैं {self.names.hi(p['name'])}, {figs}।"

    def _f_partnership(self, snap: dict) -> str:
        inn = snap.get("current_innings")
        cur = [self.balls[k] for k in sorted((k for k, x in self.balls.items() if x.get("innings") == inn),
                                             key=lambda k: (float(k.split("|")[1]), int(k.split("|")[2])))]
        last = max((i for i, x in enumerate(cur) if x.get("is_wicket")), default=None)
        if last is None:
            return ""
        after = cur[last + 1:]
        runs = sum((x.get("runs") or 0) + sum((x.get("extras") or {}).values()) for x in after)
        legal = sum(1 for x in after if not x.get("extras"))
        if legal < 6:
            return ""
        return f"इस साझेदारी में अब तक {hindi.num(runs)} रन जुड़ चुके हैं, {hindi.num(legal)} गेंदों में।"

    def _f_rate(self, snap: dict) -> str:
        crr = snap.get("crr")
        try:
            float(crr)
        except (TypeError, ValueError):
            return ""
        return f"मौजूदा रन रेट {hindi.dec(crr)} का चल रहा है।"

    def _result_hi(self, status: str) -> str:
        m = re.match(r"(.+?) won by (\d+) (runs?|wkts?|wickets?)", status, re.IGNORECASE)
        if not m:
            return ""
        team = {"India": "भारत", "New Zealand": "न्यूज़ीलैंड", "Australia": "ऑस्ट्रेलिया", "England": "इंग्लैंड",
                "Pakistan": "पाकिस्तान", "South Africa": "दक्षिण अफ्रीका"}.get(m.group(1).strip(), self.names.hi(m.group(1)))
        unit = "रन" if m.group(3).lower().startswith("run") else "विकेट"
        return f"{team} ने {hindi.num(int(m.group(2)))} {unit} से मैच जीत लिया।"

    def _announce(self, events: list[dict], snap: dict) -> None:
        if not events:
            return
        # every ball is voiced; after a feed gap with many balls at once, animate them all but voice the top two
        if len(events) > 3:
            ranked = sorted(events, key=lambda e: PRIORITY.get(e["kind"], 0), reverse=True)
            voiced = {id(e) for e in ranked[:2]}
        else:
            voiced = {id(e) for e in events}
        hot = self._intensity()
        for e in events:
            self._story(e, snap)
            if e.get("ball"):
                self.since_score += 1
                e["say_score"] = e["kind"] in ("four", "six", "wicket") or self.since_score >= 4
                if e["say_score"]:
                    self.since_score = 0
            speak = id(e) in voiced and not self.muted
            if speak and e["kind"] == "over" and any(x.get("ball") for x in events) and random.random() < 0.5:
                speak = False  # the ball line already gave the score; skip the over summary half the time
            if speak:
                self._emit(e, *self._compose(e, snap))
                # the expert reacts only to moments that matter
                about = None
                if self.expert and (e["kind"] in ("wicket", "milestone", "welcome")
                                    or (e["kind"] == "six" and random.random() < 0.7)
                                    or (e["kind"] == "four" and random.random() < (0.5 if hot > .7 else 0.3))):
                    about = e["kind"]
                elif self.expert and e["kind"] == "over" and random.random() < 0.55:
                    about = "over"                        # the expert sums up the over
                elif self.expert and e["kind"] == "dot" and self._dots_in_row(snap) in (3, 5) and random.random() < 0.6:
                    about = "dots"                        # pressure building
                if about:
                    g = self.ball_gen
                    self._side(lambda e=e, about=about, g=g: self._reply(e, about, snap, gen=g))
            else:
                self._emit(e, "", "")
            if e.get("ball"):
                # after each ball the crowd gets 5-12 s (less in a tense finish) before anyone fills in
                self.breath_until = max(self.busy_until, self.now()) + random.uniform(*((3, 6) if hot > .7 else (5, 12)))

    def _who(self, e: dict) -> str | None:
        """Lead calls balls and match moments; between balls the expert talks two times out of three."""
        if e.get("speaker") or not self.cast:
            return e.get("speaker")
        if e["kind"] == "filler" and self.expert:
            self.fill_n += 1
            # analysis is shared: either can start it (Swara a little more often), never the same voice 3 times running
            last = [x.get("who") for x in self.lines[-2:]]
            if last == [self.expert, self.expert]:
                e["speaker"] = self.lead
            elif last == [self.lead, self.lead]:
                e["speaker"] = self.expert
            else:
                e["speaker"] = self.expert if random.random() < 0.55 else self.lead
            if random.random() < 0.35:
                e["ask"] = True          # puts a question to the partner, who answers next
        elif self.expert and e.get("ball"):
            # ball calls are shared: the two swap every 2 overs, like a TV box
            ov = int(float(e["ball"].get("ball_number") or 0))
            e["speaker"] = self.lead if (ov // 2) % 2 == 0 else self.expert
        else:
            e["speaker"] = self.lead
        return e["speaker"]

    # ---- what to say: Claude writes it from the real commentary; built-in lines if Claude is unavailable
    # ------------------------------------------------------------------ match record for the after-match recap
    record_root: Path | None = None          # set by the server: projects/<p>/inbox

    def _record(self, snap: dict, events: list[dict], new_balls: bool) -> None:
        """Keep inbox/<match>/ up to date in the recorded-feed format the recap writer reads (feed.jsonl +
        balls.json), and at the result add the stream's highlights (stream.md) and match_over.json, which tells
        VideoLab to make the recap and Shorts."""
        import datetime as _dt
        import json as _json
        if self.record_root is None or snap.get("demo") or not snap.get("match_title"):
            return
        if getattr(self, "_rec_dir", None) is None:
            from videolab.story import slug
            self._rec_dir = Path(self.record_root) / f"{slug(snap['match_title'], 50)}-{_dt.date.today():%Y-%m-%d}"
            self._rec_dir.mkdir(parents=True, exist_ok=True)
            self._rec_key = None
        d = self._rec_dir
        from videolab.cricket_feed import _key
        k = _key(snap)
        if k != self._rec_key:
            self._rec_key = k
            row = {"t": _dt.datetime.now().isoformat(timespec="seconds"),
                   **{f: snap.get(f) for f in ("match_title", "current_innings", "batting_team_short_name", "score",
                                               "status", "batsmen", "bowlers", "innings", "info", "target",
                                               "runs_required", "partnership", "last_wicket")}}
            with open(d / "feed.jsonl", "a", encoding="utf-8") as fh:
                fh.write(_json.dumps(row, ensure_ascii=False) + "\n")
        if new_balls or not (d / "balls.json").exists():
            teams = {}
            for x in snap.get("innings") or []:
                teams.setdefault(x.get("id"), x.get("team"))
            balls = {key: {**b, "team": b.get("team") or teams.get(b.get("innings"))} for key, b in self.balls.items()}
            tmp = d / "balls.json.tmp"
            tmp.write_text(_json.dumps(balls, ensure_ascii=False), encoding="utf-8")
            tmp.replace(d / "balls.json")
        # highlights: the timed moments, and a marker at each day's close (Tests) and at the result
        stumps = next((e for e in events if e.get("kind") == "status" and re.search(r"\bstumps\b", str(e.get("status")), re.I)), None)
        result = next((e for e in events if e.get("kind") == "result"), None)
        if stumps or result:
            moments = [{k: l.get(k) for k in ("t", "kind", "dur", "text", "who")} for l in self.lines]
            (d / "moments.json").write_text(_json.dumps(moments, ensure_ascii=False), encoding="utf-8")
            prev = sorted(d.glob("day_over-*.json"))
            start = _json.loads(prev[-1].read_text(encoding="utf-8")).get("end") if prev else None
        if stumps:
            today = _dt.date.today().isoformat()
            mk = d / f"day_over-{today}.json"
            if not mk.exists():
                m = re.search(r"\bday\s*(\d+)", str(stumps.get("status")), re.I)
                mk.write_text(_json.dumps({"title": snap["match_title"], "status": stumps.get("status"),
                                           "label": f"Day {m.group(1)}" if m else None, "start": start,
                                           "end": self.now(), "at": _dt.datetime.now().isoformat(timespec="seconds")}),
                              encoding="utf-8")
                self.log(f"  close of play: marked {mk.name} for the day's highlights")
        if result and not (d / "match_over.json").exists():
            info = snap.get("info") or {}
            (d / "match_over.json").write_text(_json.dumps({"title": snap["match_title"], "status": result.get("status"),
                                                            "start": start, "end": self.now(),
                                                            "at": _dt.datetime.now().isoformat(timespec="seconds")}),
                                              encoding="utf-8")
            self.log(f"  match over: saved {d.name} for the highlights")

    def _compose(self, e: dict, snap: dict) -> tuple[str, str]:
        t0 = time.perf_counter()
        try:
            speech, caption = self._compose_now(e, snap)
            return self._polish(e, snap, speech, caption)
        finally:
            self.spent(time.perf_counter() - t0)   # a replay's virtual clock moves on by the real writing time

    # agreeing openers the writers lean on ("Bilkul sahi kaha," / "Sahi baat hai,"); dropped when one was used lately
    OPEN_RO = re.compile(r"^\s*(?:(?:haan|ji haan|ji),?\s+)?(?:bilkul(?:\s+sahi)?(?:\s+(?:baat|kaha|kahaa|farmaya))?(?:\s+(?:hai|aapne))?"
                         r"|sahi\s+(?:baat|kaha|kahaa|farmaya)(?:\s+(?:hai|aapne))?|sach(?:\s+mein)?|sachi\s+baat\s+hai|haan|ji haan"
                         r"|main\s+maant[ia]\s+hoon(?:\s+ki)?|aapne\s+sahi\s+kaha|ekdum\s+sahi)\s*[,!.]+\s*", re.IGNORECASE)
    OPEN_HI = re.compile(r"^\s*(?:(?:हाँ|जी हाँ|जी),?\s+)?(?:बिल्कुल(?:\s+सही)?(?:\s+(?:बात|कहा|फरमाया))?(?:\s+(?:है|आपने))?"
                         r"|सही\s+(?:बात|कहा|फरमाया)(?:\s+(?:है|आपने))?|सच(?:\s+में)?|सच्ची\s+बात\s+है|हाँ|जी हाँ"
                         r"|मैं\s+मान(?:ती|ता)\s+हूँ(?:\s+कि)?|आपने\s+सही\s+कहा|एकदम\s+सही)\s*[,!.।]+\s*")

    def _polish(self, e: dict, snap: dict, speech: str, caption: str) -> tuple[str, str]:
        """Last touches on every line: split Hindi particles stuck onto player names ("Randhawane" -> "Randhawa ne"),
        and drop a stock agreeing opener when one was used in the last few lines."""
        if not speech:
            return speech, caption
        names = set()
        for p in (snap.get("batsmen") or []) + (snap.get("bowlers") or []) + list((snap.get("roster") or {}).values() if isinstance(snap.get("roster"), dict) else snap.get("roster") or []):
            n = p.get("name") if isinstance(p, dict) else p
            for w in str(n or "").split():
                if len(w) >= 4 and w[0].isupper():
                    names.add(w)
        def unglue(t: str) -> str:
            for w in names:
                t = re.sub(rf"\b({re.escape(w)})(ne|ka|ki|ke|ko|se|par)\b", r"\1 \2", t)
            return t
        caption = unglue(caption or "")
        if not re.search(r"[\u0900-\u097F]", speech):
            speech = unglue(speech)
        recent = [x["text"] for x in self.lines[-8:]]
        if any(self.OPEN_RO.match(x) for x in recent) and (self.OPEN_RO.match(caption) or self.OPEN_HI.match(speech)):
            def cut(rx, t):
                m = rx.match(t)
                if not m or len(t) - m.end() < 15:
                    return t
                rest = t[m.end():]
                return rest[0].upper() + rest[1:]
            caption, speech = cut(self.OPEN_RO, caption), cut(self.OPEN_HI, cut(self.OPEN_RO, speech))
        return speech, caption

    def _english(self, e: dict, snap: dict) -> str:
        from . import english
        k = e["kind"]
        if k in ("check", "decision"):
            n = self.names.short(e.get("name")) if hasattr(self.names, "short") else (e.get("name") or "the batter")
            return english.check(e, n)
        if k == "filler":
            return english.topic(e["topic"]) if e.get("topic") else ""
        if k == "reaction" and e.get("about") == "filler":
            t = self._topic(snap)
            line = english.topic(t) if t else ""
            if not line:
                return ""
            return english.agree() + line
        if k == "reaction":
            return english.reaction(e)
        try:
            return english.line(self, e, snap)
        except Exception as err:  # never lose a line over a wording bug
            self.log(f"  english line failed: {err}")
            return ""

    def _compose_now(self, e: dict, snap: dict) -> tuple[str, str]:
        who = self._who(e)
        if e["kind"] == "filler":
            e["topic"] = self._topic(snap)
            if e["topic"] is None:
                return "", ""                        # nothing fresh to say: let the crowd have it
        if self.writer:
            line = self.writer.line(self._context(e, snap))
            if line and line.speech.strip():
                e["hinglish"] = e["claude"] = True  # caption is spoken Hinglish, so Indian-English voices can read it
                e["by"] = getattr(self.writer, "last_provider", None) or "ai"
                if self.langs.get(who) == "en":            # an English commentator says the English line, always
                    from .writer import _HINDI
                    cap = line.caption.strip()
                    if len(_HINDI.findall(cap)) < 2 and not re.search(r"[\u0900-\u097F]", cap):
                        return cap, cap
                    # the writer slipped into Hinglish (it copies a Hindi partner): her English built-in line instead
                    e["by"] = "built-in"
                    text = self._english(e, snap)
                    e["hinglish"] = True
                    return text, text
                return line.speech.strip(), line.caption.strip()
        e["by"] = "built-in"
        from . import hinglish
        if self.langs.get(who) == "en":                 # an English commentator: the English built-in lines
            text = self._english(e, snap)
            e["hinglish"] = True                         # (the caption is the spoken line)
            return text, text

        if e["kind"] in ("check", "decision"):
            n = self.names.short(e.get("name")) if hasattr(self.names, "short") else (e.get("name") or "batter")
            roman = random.choice([f"Ruko ruko! Kya catch carry hua? Umpires check kar rahe hain, {n} ki saans atki hui hai.",
                                   f"Big appeal! Fielders confident hain, ab third umpire dekhenge. {n} wait kar rahe hain.",
                                   f"Yeh close hai! Decision upstairs jaayega, sab ki nazar screen par."]) \
                if e["kind"] == "check" else random.choice([f"Not out! {n} bach gaye.",
                                                            f"Not out! Replay mein saaf hai, {n} survive karte hain.",
                                                            f"Decision aa gaya: not out! {n} crease par bane rahenge."])
            e["hinglish"] = True
            return roman, roman

        if e["kind"] == "filler":
            roman = self.picker.builtin(e["topic"])
            e["hinglish"] = True
            if roman and self.expert and random.random() < 0.35:
                roman = random.choice(["Haan, ", "Bilkul, ", "Aur dekhiye, ", "Sahi baat hai, "]) + roman
            return roman, roman

        if e["kind"] == "reaction" and e.get("about") == "filler":
            t = self._topic(snap)                     # built-in: agree, then add a fresh point
            if not t:
                return "", ""
            roman = random.choice(["Sahi kaha, aur ek baat. ", "Bilkul. Saath hi, ", "Haan, aur dekhiye, ", "Main maanti hoon. "]) + self.picker.builtin(t)
            e["hinglish"] = True
            return roman, roman
        if e["kind"] == "reaction":
            speech, roman = hinglish.reaction(e, self.lead)
            e["hinglish"] = True
            return speech, roman
        speech = self._filler(snap) if e["kind"] == "filler" else self._line(e, snap)
        try:
            roman = hinglish.filler(self, self.last_filler, snap) if e["kind"] == "filler" else hinglish.line(self, e, snap)
            if speech and roman and self.expert:
                speech, roman = hinglish.address(e, who, self.lead, self.expert, speech, roman)
        except Exception as err:  # never lose a line over a wording bug
            self.log(f"  hinglish line failed: {err}")
            roman = ""
        if speech and roman:
            e["hinglish"] = True  # caption is Hinglish (Roman), so the Indian-English voices can read it
            return speech, roman
        return speech, self._caption(e, snap)

    def _context(self, e: dict, snap: dict) -> dict:
        s = parse_score(snap.get("score"))
        info = snap.get("info") or {}
        inn = snap.get("current_innings")
        cur = [self.balls[k] for k in sorted((k for k, x in self.balls.items() if x.get("innings") == inn),
                                             key=lambda k: (float(k.split("|")[1]), int(k.split("|")[2])))]
        m = re.search(r"(\d+)\s+balls?", str(snap.get("status") or ""))
        ctx: dict = {
            "event": e["kind"], "match": snap.get("match_title"), "format": info.get("format"),
            "series": info.get("series"), "venue": info.get("venue"), "batting_team": snap.get("batting_team"),
            "score": f"{s[0]}/{s[1]}" if s else None, "overs": s[2] if s else None, "status": snap.get("status"),
            "target": snap.get("target"), "runs_needed": snap.get("runs_required"),
            "balls_left": int(m.group(1)) if m else None, "required_rate": snap.get("required_run_rate"),
            "run_rate": snap.get("crr"), "innings": snap.get("innings"),
            "batters": [{"name": p.get("name"), "runs": p.get("score"), "balls": p.get("balls"), "4s": p.get("fours"),
                         "6s": p.get("sixes"), "on_strike": p.get("is_striker")}
                        for p in snap.get("batsmen") or [] if p.get("name") not in (None, "unknown")],
            "bowler": next(({"name": p.get("name"), "overs": p.get("overs"), "runs": p.get("runs"),
                             "wickets": p.get("wicket"), "maidens": p.get("maidens")}
                            for p in snap.get("bowlers") or [] if p.get("name") not in (None, "unknown")), None),
            "last_balls": [{"ball": x["ball_number"], "result": x.get("display"),
                            "text": str(x.get("details") or "")[:140], **({"cricinfo": x["cricinfo"][:200]} if x.get("cricinfo") else {})} for x in cur[-8:]],
        }
        part = self._f_partnership(snap)
        if part:
            ctx["partnership_note"] = part
        b = e.get("ball")
        if b:
            ctx["ball"] = {"number": b.get("ball_number"), "bowler": b.get("bowler"), "batter": b.get("batsman"),
                           "result": b.get("display"), "runs": b.get("runs"), "extras": b.get("extras"),
                           "wicket": b.get("is_wicket"), "commentary": b.get("details"),
                           **({"cricinfo_commentary": b["cricinfo"]} if b.get("cricinfo") else {})}
        if e["kind"] == "milestone":
            ctx["milestone"] = {"batter": e.get("name"), "runs": e.get("mark"), "balls": e.get("balls")}
        if e["kind"] == "over":
            ctx["over_completed"] = e.get("over")
        if e.get("speaker"):
            en = self.langs.get(e["speaker"]) == "en"
            ctx["speaker"] = ("calling this ball" if e.get("ball") else "commentator") + (
                " (a woman)" if en and e["speaker"] in ("swara", "neerja") else " (a man)" if en
                else " (woman: use feminine verbs, e.g. 'main kahungi', 'dekh rahi hoon')" if e["speaker"] in ("swara", "neerja") else " (man: masculine verbs)")
            ctx["language"] = "english" if en else "hinglish"
        if e["kind"] == "reaction":
            src = e.get("src") or {}
            ctx["reacting_to"] = {"what": e.get("about"), "partner_just_said": (self.events[-1]["text"] if self.events else ""),
                                  "ball": (src.get("ball") or {}).get("details"),
                                  "partner_asked_you": bool(src.get("ask"))}
            if e.get("about") == "filler" and src.get("topic"):
                ctx["facts"] = src["topic"].facts
        if e.get("ask"):
            ctx["end_with_question_to_partner"] = True
        if e["kind"] == "filler" and e.get("topic"):
            ctx["topic"] = e["topic"].about
            ctx["facts"] = e["topic"].facts
        if e.get("ball"):
            ctx["say_score"] = bool(e.get("say_score"))
            if e.get("appeal"):
                ctx["appeal"] = ("the fielders appealed / the umpires are checking it: describe the doubt and the "
                                 "suspense, no verdict yet") if e["appeal"] == "checking" else \
                                ("there was an appeal or check and the batter survived: say so")
        if e["kind"] in ("check", "decision"):
            ctx["appeal"] = {"ball": e.get("ball_no"), "batter": e.get("name"), "bowler": e.get("bowler"),
                             "commentary": e.get("commentary"),
                             "now": "the umpires are checking it (e.g. did the catch carry?): build suspense, NO verdict"
                             if e["kind"] == "check" else f"decision: {str(e.get('verdict')).upper()}! say it first, then why"}
        hot = self._intensity()
        ctx["pace"] = "urgent, quick lines" if hot > .7 else "calm, relaxed analysis" if hot < .35 else "normal"
        ctx["match_story"] = self.story[-10:]
        ctx["recent_lines"] = self.said[-20:]
        avoid = self._overused()
        if avoid:
            ctx["avoid_phrases"] = avoid
        starts = list(dict.fromkeys(" ".join(re.findall(r"[A-Za-z']+", t)[:3]) for t in self.said[-6:]))
        if starts:
            ctx["do_not_start_with"] = [x for x in starts if x]
        if e["kind"] in ("result", "status"):
            ctx["news"] = e.get("status")
        return {k: v for k, v in ctx.items() if v not in (None, [], "")}

    def _caption(self, e: dict, snap: dict) -> str:
        """English caption for the built-in lines (the screen stays English/Hinglish)."""
        k, b = e["kind"], e.get("ball") or {}
        s = parse_score(snap.get("score"))
        team = snap.get("batting_team_short_name") or snap.get("batting_team") or ""
        score = f"{team} {s[0]}/{s[1]} ({s[2]} ov)" if s else ""
        if b:
            res = {"four": "FOUR!", "six": "SIX!", "wicket": "OUT!", "dot": "no run"}.get(k) or \
                (f"{b.get('runs')} run{'s' if (b.get('runs') or 0) > 1 else ''}" if k == "runs" else b.get("display", ""))
            return f"{b.get('ball_number')}  {b.get('bowler')} to {b.get('batsman')}: {res}"
        if k == "milestone":
            return f"{e.get('name')} brings up {e.get('mark')}!"
        if k == "over":
            return f"End of over {e.get('over')}: {score}"
        if k in ("result", "status"):
            return e.get("status") or ""
        if k == "innings":
            return f"Innings change: {score}"
        if k == "welcome":
            return f"Welcome to live commentary! {score}"
        return score

    def _speak(self, text: str, roman: str | None = None, timeout: float = 20, who: str | None = None,
               mood: str = "normal") -> tuple[str | None, float]:
        import concurrent.futures as cf
        if not hasattr(self, "_vpool") or self._vstuck:
            self._vpool, self._vstuck = cf.ThreadPoolExecutor(max_workers=1), False
        fn = self.voice.get(who or self.lead) if isinstance(self.voice, dict) else self.voice
        if roman and getattr(fn, "reads_roman", False):
            args = (text, roman)
        elif roman and not self._claude_line:
            args = (roman,)  # Hindi voice on a built-in line: the Roman version keeps player names right
        else:
            args = (text,)
        fut = self._vpool.submit(fn, *args, mood=mood) if getattr(fn, "moods", False) else self._vpool.submit(fn, *args)
        try:
            return fut.result(timeout=timeout)
        except cf.TimeoutError:
            self._vstuck = True  # leave that worker behind; the next line gets a fresh one
            self.log(f"  voice timed out after {timeout:.0f}s, line shown without voice")
        except Exception as err:
            self.log(f"  voice failed: {err}")
        return None, 0.0

    def _emit(self, e: dict, speech: str, caption: str | None = None, gen: int | None = None) -> bool:
        """Voice a line and send it to the page. With `gen`, it's chatter: dropped (False) if a ball came first."""
        audio, dur = (None, 0.0)
        if gen is not None and gen != self.ball_gen:
            return False
        if speech and self.voice:
            self._claude_line = bool(e.get("claude"))
            audio, dur = self._speak(speech, caption if e.get("hinglish") else None, who=e.get("speaker"), mood=self._mood(e))
        if gen is not None and gen != self.ball_gen:
            self.log(f"  (dropped a {e['kind']} line: a ball came first)")
            return False
        self.eid += 1
        text = (caption if caption is not None else speech) if speech else ""
        msg = {"type": "event", "id": self.eid, "kind": e["kind"], "text": text, "audio": audio, "duration": dur,
               "ball": e.get("ball"), "dir": e.get("dir"), "name": e.get("name"), "mark": e.get("mark"),
               "status": e.get("status"), "speaker": (e.get("speaker") or "").title() if self.expert else None,
               "role": ("expert" if e.get("speaker") == self.expert else "lead") if self.expert else None}
        self.events = (self.events + [msg])[-50:]
        self._push(msg)
        now = self.now()
        start = max(now, self.busy_until)
        if text:
            self.said = (self.said + [text])[-300:]
            self.lines.append({"t": start, "kind": e["kind"], "who": e.get("speaker"), "text": text, "speech": speech, "by": e.get("by"),
                               "dur": dur or len(text) * 0.065, "delay": (start - e["seen"]) if e.get("seen") else None})
        if text or e.get("ball"):
            # the page plays events one after another: ball animation (~4 s) + the burst + the voice
            # the voice now starts together with the ball animation; only big moments hold a burst on screen
            spoken = (dur or len(text) * 0.065) if text else 0
            extra = 2.4 if e["kind"] in ("four", "six", "wicket", "milestone") else 0.3
            if e.get("ball") and not text:
                extra = 3.0
            self.busy_until = max(now, self.busy_until) + spoken + extra
        if text:
            self.last_spoke = now
            self.log(f"  [{e['kind']}]{' ' + e['speaker'].title() + ':' if e.get('speaker') and self.expert else ''} {text}")
            if speech != text:
                self.log(f"      {speech}")
        return True

    # ------------------------------------------------------------------ talk helpers
    def _cur(self, snap: dict) -> list[dict]:
        inn = snap.get("current_innings")
        return [self.balls[k] for k in sorted((k for k, x in self.balls.items() if x.get("innings") == inn),
                                              key=lambda k: (float(k.split("|")[1]), int(k.split("|")[2])))]

    def _intensity(self) -> float:
        snap = self.prev or {}
        return tp.intensity(snap, (snap.get("info") or {}).get("format"))

    def _topic(self, snap: dict):
        info = snap.get("info") or {}
        cands = tp.candidates(snap, self._cur(snap), fmt=info.get("format"), history=snap.get("history"), info=info)
        return self.picker.pick(cands)

    def _story(self, e: dict, snap: dict) -> None:
        """Key moments so far, for the writer's match memory."""
        b, k = e.get("ball") or {}, e["kind"]
        s = parse_score(snap.get("score"))
        sc = f"{s[0]}/{s[1]}" if s else ""
        note = None
        if k == "wicket":
            note = f"{b.get('ball_number')}: WICKET, {b.get('batsman')} out ({str(b.get('details') or '')[:90]}), {sc}"
        elif k == "six":
            note = f"{b.get('ball_number')}: six by {b.get('batsman')} off {b.get('bowler')}"
        elif k == "milestone":
            note = f"{e.get('name')} reached {e.get('mark')}"
        elif k == "innings":
            note = f"innings change, {sc}"
        elif k == "over":
            runs = sum((x.get("runs") or 0) + sum((x.get("extras") or {}).values()) for x in self._cur(snap)
                       if int(float(x["ball_number"])) == e["over"] - 1)
            if runs >= 12 or runs == 0:
                note = f"over {e['over']}: {'maiden' if runs == 0 else str(runs) + ' runs'}, {sc}"
        if note:
            self.story = (self.story + [note])[-30:]

    def _overused(self) -> list[str]:
        """4-word phrases said 3+ times recently: the writer is told to avoid them."""
        from collections import Counter
        c = Counter()
        for t in self.said[-120:]:
            w = re.findall(r"[a-zA-Z']+", t.lower())
            c.update({" ".join(w[i:i + 4]) for i in range(len(w) - 3)})
        return [p for p, n in c.most_common(15) if n >= 3]

    def _seen_recently(self, snap: dict) -> bool:
        import json as _json
        f = Path.home() / ".cache" / "videolab" / "live_seen.json"
        key = str(snap.get("match_title") or "")
        try:
            seen = _json.loads(f.read_text())
        except (OSError, ValueError):
            seen = {}
        recent = key and self.now() - seen.get(key, 0) < 3 * 3600
        if key and getattr(self, "remember_welcome", True):
            seen[key] = self.now()
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(_json.dumps(seen))
            except OSError:
                pass
        return bool(recent)

    def _mood(self, e: dict) -> str:
        """How the line is spoken: excited on big moments, calm on dots and quiet analysis."""
        k = e["kind"]
        if k in ("six", "wicket", "milestone") or (k == "reaction" and (e.get("reacting_to") or {}).get("kind") in ("six", "wicket")):
            return "big"
        if k == "four" or (e.get("ball") and self._intensity() > .7):
            return "up"
        if k in ("dot", "filler") and self._intensity() < .4:
            return "calm"
        return "normal"

    def _ball_due(self, now: float, margin: float = 14.0) -> bool:
        """True when the next ball is probably within `margin` seconds (typical gap between balls so far)."""
        seen = getattr(self, "ball_seen", [])
        if len(seen) < 3:
            return False
        gaps = sorted(b - a for a, b in zip(seen, seen[1:]) if 8 < b - a < 150)
        if not gaps:
            return False
        gap = gaps[len(gaps) // 2]
        since = now - seen[-1]
        return gap - margin < since < gap + 30      # well past the usual gap = a break: talk freely

    def _reply(self, src: dict, about: str, snap: dict, gen: int | None = None) -> None:
        """The other commentator answers the line just spoken (dropped if a new ball arrived meanwhile)."""
        other = self.expert if src.get("speaker") != self.expert else self.lead
        r = {"kind": "reaction", "about": about, "ball": None, "speaker": other, "src": src, "name": src.get("name")}
        if gen is not None and gen != self.ball_gen:
            return
        speech, caption = self._compose(r, snap)
        if speech:
            self._emit(r, speech, caption, gen=gen)

    def _note_news(self, snap: dict, first: bool) -> list[dict]:
        """Reviews and appeals Cricbuzz posts as their own lines between the balls (no ball number):
        CHECKING… when one appears, NOT OUT! when its text gets the verdict. A wicket comes with its ball."""
        seen = self.__dict__.setdefault("notes_seen", {})
        inn = snap.get("current_innings")
        striker = next((b.get("name") for b in snap.get("batsmen") or [] if b.get("is_striker")), None)
        out = []
        for n in snap.get("notes") or []:
            key = f"{inn}|{n.get('after')}|{n.get('idx')}"
            a, b = seen.get(key), str(n.get("text") or "")
            seen[key] = b
            if first or a == b or not NOTE_APPEAL.search(b):
                continue
            m = re.match(r"^(.+?)\s+to\s+(.+?),", b)
            info = {"ball_no": n.get("after"), "name": m.group(2) if m else striker, "bowler": m.group(1) if m else None,
                    "commentary": b, "seen": self.now()}
            verdict = NOT_OUT.search(ONFIELD.sub("", b))
            if verdict and not (a and NOT_OUT.search(ONFIELD.sub("", a))):
                out.append({"kind": "decision", "verdict": "not out", "status": f"{info['name']} survives", **info})
            elif not verdict and not (a and NOTE_APPEAL.search(a)):
                out.append({"kind": "check", "status": f"{info['name'] or 'Batter'} · {'review' if re.search(r'review|drs', b, re.I) else 'appeal'}", **info})
        if len(seen) > 400:                          # keep only recent lines
            for k in list(seen)[:-200]:
                del seen[k]
        return out

    def _appeal_news(self, old: dict, new: dict) -> list[dict]:
        """The scorers keep adding to a ball's text during a review: tell the viewers about the check, then the call."""
        a, b = str(old.get("details") or ""), str(new.get("details") or "")
        if a == b or not APPEAL.search(b):
            return []
        info = {"ball_no": new.get("ball_number"), "name": new.get("batsman"), "bowler": new.get("bowler"),
                "commentary": b, "seen": self.now()}
        if NOT_OUT.search(b) and not NOT_OUT.search(a):
            return [{"kind": "decision", "verdict": "not out", "status": f"{new.get('batsman')} survives", **info}]
        if not APPEAL.search(a):
            return [{"kind": "check", "status": f"{new.get('batsman')} · {new.get('ball_number')}", **info}]
        return []

    def _talking(self) -> bool:
        self._talks = [t for t in self._talks if t.is_alive()]
        return bool(self._talks)

    def _side(self, fn) -> None:
        """Run chatter on its own thread in a live match (in line in a replay, which has a virtual clock)."""
        if not self.background:
            fn()
            return

        def run():
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                self.log(f"  chatter error: {e}")
        t = threading.Thread(target=run, daemon=True, name="chatter")
        self._talks.append(t)
        t.start()

    @staticmethod
    def _progress(snap: dict) -> int | None:
        """Legal balls bowled in the current innings, from the score line ("184/6 (32.6 ov)")."""
        m = re.search(r"\((\d+)(?:\.(\d))?\s*ov", str(snap.get("score") or ""))
        return int(m.group(1)) * 6 + int(m.group(2) or 0) if m else None

    def _dots_in_row(self, snap: dict) -> int:
        n = 0
        for b in reversed(self._cur(snap)):
            if b.get("extras") or b.get("runs") or b.get("is_wicket"):
                break
            n += 1
        return n

    def _talk_stats(self) -> dict:
        """Small summary for the Go live status line: who wrote the lines, variety, fallbacks."""
        from collections import Counter
        L = self.lines[-400:]
        by = Counter(x.get("by") or "?" for x in self.lines)
        norm = {re.sub(r"\d+(\.\d+)?", "#", x["text"].lower()) for x in L}
        tok = getattr(self.writer, "tokens", None) or next((getattr(w, "tokens", None) for w in
                                                            getattr(self.writer, "writers", []) if getattr(w, "tokens", None)), None)
        return {"lines": len(self.lines), "by": dict(by), "distinct": round(len(norm) / len(L), 2) if L else None,
                "writer": getattr(self.writer, "model", None) or ("built-in lines" if not self.writer else "AI"),
                "fallbacks": by.get("built-in", 0) if self.writer else 0,
                "claude_tokens": (tok or {}).get("in", 0) + (tok or {}).get("out", 0) if tok else 0}

    def scorecard(self) -> dict:
        """How the commentary is doing: variety, repetition, talk time, delay, who wrote the lines."""
        from collections import Counter
        L = self.lines
        if not L:
            return {"lines": 0}
        norm = [re.sub(r"\d+(\.\d+)?", "#", x["text"].lower()).strip() for x in L]
        span = max(1.0, (L[-1]["t"] + L[-1]["dur"]) - min(self.started, L[0]["t"]))
        c = Counter()
        for t in norm:
            w = re.findall(r"[a-z#']+", t)
            c.update({" ".join(w[i:i + 4]) for i in range(len(w) - 3)})
        delays = sorted(x["delay"] for x in L if x.get("delay") is not None)
        return {"lines": len(L), "distinct": round(len(set(norm)) / len(L), 3),
                "talk_share": round(min(1.0, sum(x["dur"] for x in L) / span), 3),
                "delay_median": round(delays[len(delays) // 2], 1) if delays else None,
                "delay_max": round(delays[-1], 1) if delays else None,
                "by": dict(Counter(x.get("by") or "?" for x in L)),
                "kinds": dict(Counter(x["kind"] for x in L)),
                "repeated": [(p, n) for p, n in c.most_common(8) if n >= 3]}

    # ------------------------------------------------------------------ what the page shows
    def _public(self, snap: dict) -> dict:
        inn = snap.get("current_innings")
        cur = [self.balls[k] for k in sorted((k for k, x in self.balls.items() if x.get("innings") == inn),
                                             key=lambda k: (float(k.split("|")[1]), int(k.split("|")[2])))]
        s = parse_score(snap.get("score"))
        this_over = []
        if cur:
            last_over = int(float(cur[-1]["ball_number"]))
            done = round(float(cur[-1]["ball_number"]) * 10) % 10 == 6 and not cur[-1].get("extras")
            if not done:
                this_over = [x["display"] for x in cur if int(float(x["ball_number"])) == last_over]
        per_over: dict[int, dict] = {}
        for x in cur:
            o = int(float(x["ball_number"]))
            d = per_over.setdefault(o, {"over": o + 1, "runs": 0, "wickets": 0})
            d["runs"] += (x.get("runs") or 0) + sum((x.get("extras") or {}).values())
            d["wickets"] += 1 if x.get("is_wicket") else 0
        # the feed only reaches back ~30 balls: an over seen from part-way through would show too few runs
        if cur and round(float(cur[0]["ball_number"]) * 10) % 10 != 1:
            per_over.pop(int(float(cur[0]["ball_number"])), None)
        # earlier overs come from Cricinfo's full ball-by-ball (refreshed each minute); the live balls win where both exist
        oh = snap.get("over_history") or {}
        hist = oh.get(inn) or oh.get(str(inn)) or {}
        for o, d in hist.items():
            per_over.setdefault(int(o) - 1, {"over": int(o), "runs": d["runs"], "wickets": d["wickets"]})
        # between overs the card shows the over that just ended
        last_done = None
        if not this_over and s:
            full = int(str(s[2]).split(".")[0] or 0)
            balls = [x["display"] for x in cur if int(float(x["ball_number"])) == full - 1]
            h = hist.get(full) or hist.get(str(full)) or {}
            if h.get("balls") and len(h["balls"]) >= len(balls):
                balls = h["balls"]
            if balls:
                last_done = {"over": full, "balls": balls, "runs": (per_over.get(full - 1) or {}).get("runs"),
                             "bowler": next((x.get("bowler") for x in reversed(cur) if int(float(x["ball_number"])) == full - 1), None)}
        status = str(snap.get("status") or "")
        mode = self.manual.get("mode") or ("soon" if not s else "result" if RESULT.search(status)
                                          else "break" if BREAK.search(status) else "live")
        info = snap.get("info") or {}
        return {
            "mode": mode, "message": self.manual.get("message") or "", "muted": self.muted, "layout": self._layout(),
            "commentary": self._talk_stats(),
            "title": snap.get("match_title") or "Live Cricket", "series": info.get("series"), "desc": info.get("desc"),
            "format": info.get("format"), "venue": info.get("venue"), "teams": info.get("teams") or {},
            "batting": snap.get("batting_team_short_name"), "battingName": snap.get("batting_team"),
            "score": {"runs": s[0], "wickets": s[1], "overs": s[2]} if s else None,
            "crr": snap.get("crr"), "rrr": snap.get("required_run_rate"), "target": snap.get("target"),
            "need": snap.get("runs_required"), "status": status, "innings": snap.get("innings") or [],
            "batsmen": [p for p in snap.get("batsmen") or [] if p.get("name") not in (None, "unknown")],
            "bowlers": [p for p in snap.get("bowlers") or [] if p.get("name") not in (None, "unknown")],
            "thisOver": this_over, "recent": [x["display"] for x in cur[-12:]],
            "overs": sorted(per_over.values(), key=lambda d: d["over"])[-20:], "lastOver": last_done,
            "demo": bool(snap.get("demo")),
            **self._wheel(cur, s[1] if s else 0),
            "card": (snap.get("scorecard") or [None])[-1],  # this innings' full batting and bowling cards
            "cards": snap.get("scorecard") or [],  # every innings (break and result screens cycle them)
            "field": self._field(snap, cur, info, s),
            **self._keystats(snap),
        }

    @staticmethod
    def _keystats(snap: dict) -> dict:
        """Cricbuzz's partnership and last wicket, when the page has them (better than counting from stream start)."""
        out = {}
        p = snap.get("partnership")
        if p and p.get("balls") is not None:
            out["partnership"] = p
        lw = snap.get("last_wicket")
        # "Rohail Nazir  c Janith Liyanage b Garuka Sanketh 37(43)  - 213/9 in 48.3 ov."
        m = re.match(r"(.+?)\s+((?:c|b|lbw|st|run out|hit wicket|retired|obstructing)\b.*?)\s+(\d+)\((\d+)\)\s*-\s*(\d+/\d+)\s+in\s+([\d.]+)", lw or "")
        if m:
            out["lastWicket"] = {"name": m.group(1).strip(), "how": m.group(2).strip(), "runs": int(m.group(3)),
                                 "balls": int(m.group(4)), "score": m.group(5), "over": m.group(6)}
        return out

    def _field(self, snap: dict, cur: list[dict], info: dict, s) -> dict | None:
        """The likely field for the current bowler and striker (see fieldset.py)."""
        try:
            striker = next((p.get("name") for p in snap.get("batsmen") or [] if p.get("is_striker")), None)
            bowler = cur[-1].get("bowler") if cur else ((snap.get("bowlers") or [{}])[0].get("name"))
            if striker is None and cur:
                striker = cur[-1].get("batsman")
            return fieldset.likely(cur, fmt=info.get("format") or "T20", overs=s[2] if s else 0,
                                   bowler=bowler, striker=striker, roster=snap.get("roster"))
        except Exception as e:  # noqa: BLE001  never let the field guess break the scoreboard
            self.log(f"  ! likely field: {e}")
            return None

    # fixed fielding spots on the wagon wheel (angle, as in shots.py)
    _SPOT = {"slip1": math.pi + 1.25, "gully": math.pi + 0.7, "keeper": -math.pi / 2}

    def _wheel(self, cur: list[dict], wickets: int = 0) -> dict:
        """Scoring shots of this innings for the wagon wheel, plus partnership and last wicket."""
        out = []
        for x in cur:
            r = x.get("runs") or 0
            if r <= 0 or x.get("extras"):
                continue
            d = shots.direction(shots.parse(_text(x))) or {}
            a = d.get("angle")
            if a is None and d.get("pos") in self._SPOT:
                a = self._SPOT[d["pos"]]
            out.append({"bat": x.get("batsman"), "bowl": x.get("bowler"), "runs": r, "angle": a, "deep": bool(d.get("deep")),
                        "ball": x.get("ball_number")})
        last = max((i for i, x in enumerate(cur) if x.get("is_wicket")), default=None)
        after = cur[last + 1:] if last is not None else cur
        part = {"runs": sum((x.get("runs") or 0) + sum((x.get("extras") or {}).values()) for x in after),
                "balls": sum(1 for x in after if not x.get("extras"))}
        lw = None
        if last is not None:
            w = cur[last]
            how = str(w.get("details") or "")
            m = re.search(r"(?:out\s+)?(caught by [A-Za-z .'-]+?|bowled|lbw|run out|stumped)(?:!|$|\s{2})", how, re.I)
            lw = {"name": w.get("batsman"), "bowler": w.get("bowler"), "how": (m.group(1) if m else "").strip(),
                  "ball": w.get("ball_number")}
        known = cur and (last is not None or wickets == 0)  # we saw where this partnership started
        # every wicket with how it fell and, for a catch, who took it and where (the spell recap draws these)
        wk = []
        for x in cur:
            if not x.get("is_wicket"):
                continue
            t = _text(x)
            how, fielder = "", None
            if re.search(r"\brun out\b", t, re.I):
                how = "run out"
            elif m := re.search(r"\bc\s*(?:&|and)\s*b\b", t):
                how, fielder = "caught", str(x.get("bowler") or "").split(" ")[-1]
            elif m := re.search(r"\bc\s+†?([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)*?)\s+b\s", t) or re.search(r"caught by ([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)*)", t):
                how, fielder = "caught", m.group(1).split()[-1]
            elif re.search(r"\blbw\b", t, re.I):
                how = "lbw"
            elif re.search(r"\bst\s+†?[A-Z]|\bstumped\b", t):
                how = "stumped"
            elif re.search(r"\bbowled\b|\bb\s+[A-Z]", t):
                how = "bowled"
            d = shots.direction(shots.parse(t)) or {}
            wk.append({"bat": x.get("batsman"), "bowl": x.get("bowler"), "how": how, "fielder": fielder,
                       "angle": d.get("angle"), "deep": bool(d.get("deep")), "ball": x.get("ball_number")})
        return {"shots": out, "partnership": part if known else None, "lastWicket": lw, "wkts": wk}


def edge_voice(cfg: dict, folder: Path, name: str | None = None) -> Callable[[str], tuple[str, float]]:
    """Hindi line -> (file name, seconds) with Microsoft's neural voice through edge-tts (free, online).
    Falls back to the offline Kokoro voice if it fails."""
    import asyncio
    import subprocess

    import numpy as np
    import soundfile as sf

    from ..ff import FFMPEG

    folder.mkdir(parents=True, exist_ok=True)
    c = cfg.get("cricket", {})
    pick = name or c.get("live_edge_voice") or "prabhat"
    voice = VOICES.get(str(pick).lower(), pick)
    rate = c.get("live_edge_rate") or "+10%"
    # Indian-English voices read the Hinglish caption (Roman script); Hindi voices read the Devanagari line.
    # When only a Devanagari line exists (built-in lines, Claude off), a Hindi voice of the same gender reads it.
    roman_voice = voice.startswith("en-")
    hindi_voice = voice if not roman_voice else ("hi-IN-SwaraNeural" if "Neerja" in voice else "hi-IN-MadhurNeural")
    level = float(c.get("live_voice_db", -13))
    backup: list = []

    base = int(str(rate).strip().rstrip("%") or 0)
    # mood -> (extra speed %, pitch Hz, loudness dB): calm on a dot ball, faster and higher on a six or a wicket
    MOODS = {"calm": (-6, -2, -1.0), "normal": (0, 0, 0.0), "up": (6, 4, 0.8), "big": (12, 9, 1.8)}

    def say(text: str, roman: str | None = None, mood: str = "normal") -> tuple[str, float]:
        v = voice if (roman_voice and roman) else hindi_voice
        if v == voice and roman_voice:
            text = roman
        from .hinglish import speak_numbers
        text = speak_numbers(text)                    # numbers are spoken in English by both voices
        dr, dp, dv = MOODS.get(mood, MOODS["normal"])
        r_, p_ = f"{base + dr:+d}%", f"{dp:+d}Hz"
        name = hashlib.md5(f"{v}|{r_}|{p_}|{text}".encode()).hexdigest()[:16] + ".wav"
        out = folder / name
        if out.exists():
            out.touch()  # reused clip: keep it out of the cleanup
        else:
            try:
                import edge_tts

                mp3 = out.with_suffix(".mp3")
                asyncio.run(asyncio.wait_for(edge_tts.Communicate(text, v, rate=r_, pitch=p_).save(str(mp3)), 15))
                pcm = subprocess.run([FFMPEG, "-loglevel", "error", "-i", str(mp3), "-ac", "1", "-ar", "24000",
                                      "-f", "f32le", "-"], capture_output=True, check=True).stdout
                mp3.unlink(missing_ok=True)
                a = np.frombuffer(pcm, np.float32)
                rms = float(np.sqrt(np.mean(a ** 2))) or 1e-6
                a = np.tanh(a * (10 ** ((level + dv) / 20) / rms) * 1.2) / 1.2
                sf.write(str(out), a.astype(np.float32), 24000)
            except Exception:
                if not backup:
                    backup.append(kokoro_voice(cfg, folder))
                return backup[0](text)
        return name, sf.info(str(out)).duration

    say.reads_roman = roman_voice
    say.moods = True
    return say


# shortlisted voices (free, Microsoft): pick one with cricket.live_edge_voice
VOICES = {
    "prabhat": "en-IN-PrabhatNeural",           # male, Indian English, reads the Hinglish line
    "neerja": "en-IN-NeerjaExpressiveNeural",   # female, Indian English, expressive, reads the Hinglish line
    "swara": "hi-IN-SwaraNeural",               # female, Hindi, reads the Devanagari line
    "madhur": "hi-IN-MadhurNeural",             # male, Hindi
}


def kokoro_voice(cfg: dict, folder: Path) -> Callable[[str], tuple[str, float]]:
    """Hindi line -> (file name in `folder`, seconds), using the same offline voice as the recap videos."""
    from ..story import tts

    folder.mkdir(parents=True, exist_ok=True)
    c = cfg.get("cricket", {})
    vcfg = {"story": {"voices": c.get("voices") or {}, "speed": c.get("live_speed", 1.12)}}

    level = float(c.get("live_voice_db", -13))  # loud and even, like TV commentary (recaps use -18)

    def say(text: str) -> tuple[str, float]:
        import numpy as np
        import soundfile as sf

        name = hashlib.md5(text.encode()).hexdigest()[:16] + ".wav"
        out = folder / name
        dur = tts(text, "hi", vcfg, out)
        a, sr = sf.read(str(out), dtype="float32")
        rms = float(np.sqrt(np.mean(a ** 2))) or 1e-6
        if 20 * np.log10(rms) < level - 2:  # fresh clip (cached clips were already raised)
            a = np.tanh(a * (10 ** (level / 20) / rms) * 1.2) / 1.2  # gain, then a soft limiter for the peaks
            sf.write(str(out), a.astype(np.float32), sr)
        return name, dur

    return say
