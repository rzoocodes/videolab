"""Cricbuzz and Cricinfo (via ESPN) polled together; the engine sees one merged snapshot with the newest ball."""
from __future__ import annotations

import concurrent.futures as cf
import difflib
import time

from . import cricbuzz, espn


def fill_team(snap: dict, ci: dict | None) -> dict:
    """Some Cricbuzz pages leave out the batting team and innings number (a blank name and badge on the stream,
    2026-12-04): take them from Cricinfo, matched by team name so the Cricbuzz code (badge, colours) stays the same."""
    ci = ci or {}
    if not snap.get("current_innings") and ci.get("period"):
        snap["current_innings"] = ci["period"]
    if snap.get("batting_team_short_name"):
        return snap
    teams = (snap.get("info") or {}).get("teams") or {}
    name = str(ci.get("batting_team") or "").strip()
    code = next((k for k, v in teams.items() if name and str(v).strip().lower() == name.lower()), None)
    if not code and name and teams:                    # spelt a little differently: the closest of the two teams
        near = difflib.get_close_matches(name.lower(), [str(v).lower() for v in teams.values()], 1, 0.5)
        code = next((k for k, v in teams.items() if near and str(v).lower() == near[0]), None)
    if not code and not name:                          # no Cricinfo: the innings Cricbuzz lists for now
        code = next((i.get("team") for i in snap.get("innings") or [] if i.get("id") == snap.get("current_innings")), None)
    if code or name:
        snap["batting_team_short_name"] = code or ci.get("batting_team_short_name")
        snap["batting_team"] = teams.get(code) or name or code
    return snap


class Combined:
    def __init__(self, url: str, log=print):
        self.url, self.log = url, log
        self.pool = cf.ThreadPoolExecutor(2, thread_name_prefix="feed")
        self.espn: espn.Espn | None = None
        self.next_lookup = 0.0
        self.last_ci: dict | None = None
        self.fail = {"cricbuzz": 0, "cricinfo": 0}
        self.stats = {"cricbuzz": 0, "cricinfo": 0}
        self.roster: dict = {}
        self.roster_at = 0.0
        self.roster_job = None
        # every ball of both innings from Cricinfo, refreshed each minute on its own thread (overs chart, comparisons)
        self.hist_pool = cf.ThreadPoolExecutor(1, thread_name_prefix="history")
        self.hist_job = None
        self.hist_at = 0.0
        # full batting/bowling cards from Cricbuzz's scorecard page, each minute (shown between overs, 2026-12-02)
        self.card, self.card_at, self.card_job = [], 0.0, None
        self.card_over, self.card_again = None, 0.0   # refetch the moment an over ends, and once more 20s later
        self.over_hist: dict = {}
        self.history: dict = {}

    def _find(self, cb: dict | None) -> None:
        if self.espn or time.time() < self.next_lookup or not cb:
            return
        teams = list(((cb.get("info") or {}).get("teams") or {}).values())
        self.next_lookup = time.time() + 60
        if len(teams) < 2:
            return
        try:
            ev = espn.find_event(teams[0], teams[1])
        except Exception as e:  # noqa: BLE001
            self.log(f"  ! Cricinfo lookup failed: {e}")
            return
        if ev:
            self.espn = espn.Espn(*ev)
            self.log(f"  Cricinfo match found (ESPN league {ev[0]}, event {ev[1]})")
        else:
            self.log("  Cricinfo: this match isn't on ESPN's live panel yet, retrying in a minute")

    def _get(self, name, fn):
        try:
            out = fn()
            if self.fail[name]:
                self.log(f"  {name} is back")
            self.fail[name] = 0
            return out
        except Exception as e:  # noqa: BLE001
            self.fail[name] += 1
            if self.fail[name] in (1, 10) or self.fail[name] % 60 == 0:
                self.log(f"  ! {name} fetch failed ({self.fail[name]}x): {str(e)[:120]}")
            return None

    def _history(self):
        items = self.espn.all_items()
        return espn.per_over(items), espn.history(items)

    def __call__(self) -> dict:
        f_cb = self.pool.submit(self._get, "cricbuzz", lambda: cricbuzz.fetch(self.url, timeout=8))
        f_ci = self.pool.submit(self._get, "cricinfo", self.espn.fetch) if self.espn else None
        # team lists (batting hand, bowling style) for the likely field: refreshed every 15 minutes in the background
        if self.espn and time.time() - self.roster_at > 900 and not (self.roster_job and not self.roster_job.done()):
            self.roster_at = time.time()
            self.roster_job = self.pool.submit(self._get, "cricinfo", self.espn.roster)
        if self.roster_job and self.roster_job.done():
            r = self.roster_job.result()
            if r:
                if not self.roster:
                    self.log(f"  Cricinfo team lists: {len(r)} players (batting hands, bowling styles)")
                self.roster = r
            else:
                self.roster_at = time.time() - 840  # failed: try again in a minute
            self.roster_job = None
        if self.espn and time.time() - self.hist_at > 60 and not (self.hist_job and not self.hist_job.done()):
            self.hist_at = time.time()
            self.hist_job = self.hist_pool.submit(self._get, "cricinfo", self._history)
        if self.hist_job and self.hist_job.done():
            r = self.hist_job.result()
            if r:
                if not self.over_hist:
                    self.log(f"  Cricinfo full ball-by-ball: {sum(len(v) for v in r[0].values())} overs so far")
                self.over_hist, self.history = r
            self.hist_job = None
        if self.card_again and time.time() >= self.card_again:
            self.card_again, self.card_at = 0.0, 0.0
        if time.time() - self.card_at > 60 and not (self.card_job and not self.card_job.done()):
            self.card_at = time.time()
            self.card_job = self.hist_pool.submit(self._get, "cricbuzz", lambda: cricbuzz.scorecard(self.url))
        if self.card_job and self.card_job.done():
            r = self.card_job.result()
            if r:
                self.card = r
            self.card_job = None
        cb = f_cb.result()
        ci = f_ci.result() if f_ci else None
        self._find(cb)
        self.last_ci = ci or self.last_ci                 # a missed fetch must not blank the name for a moment
        snap = fill_team(espn.merge(cb, ci, self.log), self.last_ci)
        snap["roster"] = self.roster
        snap["over_history"] = self.over_hist
        snap["history"] = self.history
        snap["scorecard"] = self.card
        try:  # an over just ended (its 6th ball arrived): fetch the full card now so the break shows it
            ov = float((((snap.get("balls") or [{}])[0]).get("over") or {}).get("overs") or 0)
            key = ((snap.get("balls") or [{}])[0].get("period"), int(ov + 0.45))
            if self.card_over is not None and key != self.card_over:
                self.card_at, self.card_again = 0.0, time.time() + 20
            self.card_over = key
        except (TypeError, ValueError):
            pass
        top = (snap.get("balls") or [{}])[0]
        self.stats[top.get("source", "cricbuzz")] += 1
        return snap
