"""Live score from a Cricbuzz match page (parser adapted from Stream Desk's cricket service).

fetch(url) -> dict with score, status, batsmen, bowlers, the last ~12 balls, and every innings total.
"""
from __future__ import annotations

import json
import re

import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0"}


def _delivery_commentary(runs, extras, is_wicket):
    if is_wicket:
        return "Wicket"
    if extras:
        return f"{next(iter(extras))}"
    return f"{runs} run(s)"


def _parse_cricbuzz_notes(soup, limit=12):
    """Commentary lines between the balls (reviews, appeals, "THATS OUT!!", a new batter), newest first.
    Each gets the ball it follows ("after": the older ball below it on the page) and its place among the
    lines after that ball counted from the oldest, so a line keeps its key while Cricbuzz edits its text."""
    items = None
    for marker in soup.find_all(string=True):
        if not re.fullmatch(r'\s*\d{1,2}\.\d\s*', str(marker)):
            continue
        row = marker.parent.parent.parent
        if re.match(r'^\d{1,2}\.\d\s+(?:(?:W|4|6)\s+)?.+?\s+to\s+', row.get_text(' ', strip=True)) and row.parent is not None:
            items = [c for c in row.parent.parent.children if getattr(c, 'name', None)]
            break
    if not items:
        return []
    notes, pending = [], []
    for it in items[:40]:
        t = re.sub(r'\s+', ' ', it.get_text(' ', strip=True))
        m = re.match(r'^(\d{1,2})\.(\d)\s', t)
        if m:
            after = float(f'{m.group(1)}.{m.group(2)}')
            for i, text in enumerate(reversed(pending)):
                notes.append({'text': text[:500], 'after': after, 'idx': i})
            pending = []
        elif t and not re.match(r'^Over \d+\b', t):
            pending.append(t)
    return notes[:limit]


def _parse_cricbuzz_balls(soup, limit=12):
    balls = []
    seen = set()

    for marker in soup.find_all(string=True):
        ball_match = re.fullmatch(r'\s*(\d{1,2})\.(\d)\s*', str(marker))
        if not ball_match:
            continue

        row = marker.parent.parent.parent
        if id(row) in seen:
            continue
        seen.add(id(row))

        row_text = row.get_text(' ', strip=True)
        row_match = re.match(r'^(\d{1,2})\.(\d)\s+(?:(W|4|6)\s+)?(.+)$', row_text)
        if not row_match:
            continue

        event_marker = row_match.group(3)
        delivery = re.match(r'^(.+?)\s+to\s+(.+?),\s*(.+)$', row_match.group(4))
        if not delivery:
            continue

        bowler, batsman, details = delivery.groups()
        outcome = details.split(',', 1)[0].strip()
        lower_outcome = outcome.lower()
        is_wicket = event_marker == 'W' or lower_outcome.startswith('out')
        runs = int(event_marker) if event_marker in {'4', '6'} else 0
        extras = {}
        display = 'W' if is_wicket else str(runs)

        if not is_wicket:
            extra_match = re.search(r'(?:(\d+)\s+)?(wide|no[- ]?ball|leg[- ]byes?|byes?)\b', lower_outcome)
            if extra_match:
                amount = int(extra_match.group(1) or 1)
                extra_type = extra_match.group(2).replace('-', ' ').replace(' ', '')
                if extra_type.startswith('noball'):
                    extra_type = 'noball'
                    display = 'Nb'
                elif extra_type.startswith('legbye'):
                    extra_type = 'legbyes'
                    display = 'Lb'
                elif extra_type.startswith('bye'):
                    extra_type = 'byes'
                    display = 'B'
                else:
                    extra_type = 'wide'
                    display = 'Wd'
                extras[extra_type] = amount
            elif event_marker == '6' or re.search(r'\bsix\b', lower_outcome):
                runs = 6
                display = '6'
            elif event_marker == '4' or re.search(r'\bfour\b', lower_outcome):
                runs = 4
                display = '4'
            else:
                run_match = re.match(r'(\d+)\s+run', lower_outcome)
                if run_match:
                    runs = int(run_match.group(1))
                    display = str(runs)

        over_number = int(row_match.group(1))
        ball_in_over = int(row_match.group(2))
        balls.append({
            'ball_number': float(f'{over_number}.{ball_in_over}'),
            'over_number': over_number,
            'batsman': batsman.strip().rstrip('*').strip(),
            'bowler': bowler.strip(),
            'runs': runs,
            'extras': extras or None,
            'is_wicket': is_wicket,
            'display': display,
            'commentary': _delivery_commentary(runs, extras, is_wicket),
            'details': details.strip()[:700],  # raw text, e.g. "out Caught by Blundell!! ..." (used by VideoLab recaps)
        })

    balls.sort(key=lambda ball: ball['ball_number'], reverse=True)
    return balls[:limit]


def _parse_cricbuzz_html(page_html, expected_match_id=None):
    cleaned_html = page_html.replace('\\"', '"').replace('\\/', '/')
    score = 'unknown'
    match_title = None
    match_status = None
    batting_team = None
    batting_team_short_name = None
    current_innings_number = None
    innings_overs = None
    decoder = json.JSONDecoder()
    for marker in re.finditer(r'"match"\s*:\s*\{', cleaned_html):
        match_start = cleaned_html.find('{', marker.start())
        try:
            match_data, _ = decoder.raw_decode(cleaned_html[match_start:])
        except (json.JSONDecodeError, ValueError):
            continue

        match_info = match_data.get('matchInfo', {})
        if expected_match_id and str(match_info.get('matchId')) != str(expected_match_id):
            continue

        team1 = match_info.get('team1', {}).get('teamName')
        team2 = match_info.get('team2', {}).get('teamName')
        if team1 and team2:
            match_title = f'{team1} vs {team2}'
        match_status = match_info.get('status') or match_info.get('shortStatus')
        match_score = match_data.get('matchScore', {})
        team_scores = []
        for team_number in (1, 2):
            team = match_info.get(f'team{team_number}', {})
            innings = match_score.get(f'team{team_number}Score', {})
            innings_scores = [
                entry for entry in innings.values()
                if isinstance(entry, dict) and 'runs' in entry and 'overs' in entry
            ]
            team_scores.extend((entry, team) for entry in innings_scores)

        if team_scores:
            current_innings, current_team = max(
                team_scores,
                key=lambda team_score: team_score[0].get('inningsId', 0),
            )
            runs = current_innings['runs']
            wickets = current_innings.get('wickets', 0)
            overs = current_innings['overs']
            innings_overs = overs
            try:
                current_innings_number = int(current_innings.get('inningsId'))
            except (TypeError, ValueError):
                current_innings_number = None
            score = f'{runs}/{wickets} ({overs} ov)'
            batting_team = current_team.get('teamName')
            batting_team_short_name = current_team.get('teamSName')
        if score != 'unknown':
            break

    crr_match = re.search(r'CRR[^0-9]*([0-9]+(?:\.[0-9]+)?)', cleaned_html, re.IGNORECASE)
    crr = crr_match.group(1) if crr_match else 'unknown'

    status_match = None
    if expected_match_id:                 # the page also lists other matches (a ticker): use the status next to this match's id
        for mm in re.finditer(r'"matchId":%s\b' % re.escape(str(expected_match_id)), cleaned_html):
            status_match = re.compile(r'"status":"([^"]+)"').search(cleaned_html, mm.end(), mm.end() + 3000)
            if status_match:
                break
    status_match = status_match or re.search(r'"status":"([^"]+)"', cleaned_html)
    status = match_status or (status_match.group(1) if status_match else 'unknown')
    chase_match = re.search(
        r'\b(?:need|needs|require|requires)\s+([\d,]+)\s+runs?'
        r'(?:\s+(?:in|from)\s+([\d,]+)\s+balls?)?',
        status,
        re.IGNORECASE,
    )
    runs_required = int(chase_match.group(1).replace(',', '')) if chase_match else None
    target = runs + runs_required if chase_match and score != 'unknown' else None
    required_run_rate_match = re.search(
        r'(?:REQ(?:UIRED)?\s*\.?\s*(?:RUN\s*)?RR|REQUIRED\s+RUN\s+RATE|REQUIRED\s+RATE)'
        r'[^0-9]*([0-9]+(?:\.[0-9]+)?)',
        cleaned_html,
        re.IGNORECASE,
    )
    required_run_rate = float(required_run_rate_match.group(1)) if required_run_rate_match else None
    if required_run_rate is None and chase_match and chase_match.group(2):
        balls_remaining = int(chase_match.group(2).replace(',', ''))
        if balls_remaining > 0:
            required_run_rate = runs_required * 6 / balls_remaining

    soup = BeautifulSoup(page_html, 'html.parser')
    balls = _parse_cricbuzz_balls(soup)
    try:
        notes = _parse_cricbuzz_notes(soup)
    except Exception:  # noqa: BLE001 - the extra lines must never break the score
        notes = []
    rows = soup.select('div.grid.scorecard-bat-grid')
    batsmen = []
    bowlers = []
    section = None

    for row in rows:
        row_text = row.get_text(' | ', strip=True)
        if row_text.startswith('Batter |'):
            section = 'batsmen'
            continue
        if row_text.startswith('Bowler |'):
            section = 'bowlers'
            continue
        if row_text.startswith('Key Stats'):
            break

        cells = row.find_all(recursive=False)
        if len(cells) != 6:
            continue

        name_cell = cells[0].get_text(' ', strip=True)
        is_striker = '*' in name_cell
        name = re.sub(r'View match performance|View profile|\*', '', name_cell)
        name = re.sub(r'\s+', ' ', name).strip(' |')
        if not name or name in {'Batter', 'Bowler'}:
            continue

        values = [cell.get_text(' ', strip=True) for cell in cells[1:]]
        if section == 'batsmen':
            batsmen.append({
                'name': name,
                'is_striker': is_striker,
                'score': values[0] if len(values) > 0 else 'unknown',
                'balls': values[1] if len(values) > 1 else 'unknown',
                'fours': values[2] if len(values) > 2 else 'unknown',
                'sixes': values[3] if len(values) > 3 else 'unknown',
                'sr': values[4] if len(values) > 4 else 'unknown',
            })
        elif section == 'bowlers':
            bowlers.append({
                'name': name,
                'overs': values[0] if len(values) > 0 else 'unknown',
                'maidens': values[1] if len(values) > 1 else 'unknown',
                'runs': values[2] if len(values) > 2 else 'unknown',
                'wicket': values[3] if len(values) > 3 else 'unknown',
                'eco': values[4] if len(values) > 4 else 'unknown',
            })

    return {
        'score': score,
        'match_title': match_title,
        'batting_team': batting_team,
        'batting_team_short_name': batting_team_short_name,
        'current_innings': current_innings_number or (2 if runs_required is not None else None),
        'target': target,
        'runs_required': runs_required,
        'required_run_rate': required_run_rate,
        'crr': crr,
        'status': status,
        'balls': balls,
        'notes': notes,
        'batsmen': batsmen[:2] if batsmen else [{'name': 'unknown', 'score': 'unknown', 'balls': 'unknown'}, {'name': 'unknown', 'score': 'unknown', 'balls': 'unknown'}],
        'bowlers': bowlers[:2] if bowlers else [{'name': 'unknown', 'wicket': 'unknown', 'runs': 'unknown'}, {'name': 'unknown', 'wicket': 'unknown', 'runs': 'unknown'}],
    }


def _innings(page_html: str, expected_match_id=None) -> tuple[list[dict], dict]:
    """Every innings total from the page's embedded match JSON + team names (short -> full)."""
    cleaned = page_html.replace('\\"', '"').replace('\\/', '/')
    decoder = json.JSONDecoder()
    # the match sits in an object starting {"matchInfo": ... (sometimes wrapped as "match": {...}, sometimes not)
    starts = [m.start() for m in re.finditer(r'\{\s*"matchInfo"\s*:', cleaned)]
    starts += [cleaned.find("{", m.start()) for m in re.finditer(r'"match"\s*:\s*\{', cleaned)]
    for start in starts:
        try:
            data, _ = decoder.raw_decode(cleaned[start:])
        except (json.JSONDecodeError, ValueError):
            continue
        info = data.get("matchInfo", {})
        if expected_match_id and str(info.get("matchId")) != str(expected_match_id):
            continue
        score = data.get("matchScore", {})
        teams, out = {}, []
        for n in (1, 2):
            team = info.get(f"team{n}", {})
            teams[team.get("teamSName") or team.get("teamName")] = team.get("teamName")
            for entry in (score.get(f"team{n}Score") or {}).values():
                if isinstance(entry, dict) and "runs" in entry:
                    out.append({"team": team.get("teamSName") or team.get("teamName"), "id": entry.get("inningsId"),
                                "runs": entry.get("runs"), "wickets": entry.get("wickets", 0),
                                "overs": entry.get("overs"), "declared": bool(entry.get("isDeclared"))})
        if out or teams:
            extra = {"series": (info.get("seriesName") or ""), "format": info.get("matchFormat") or "",
                     "desc": info.get("matchDesc") or "", "venue": (info.get("venueInfo") or {}).get("ground"),
                     "city": (info.get("venueInfo") or {}).get("city"),
                     "start": int(info["startDate"]) // 1000 if str(info.get("startDate") or "").isdigit() else None}
            return sorted(out, key=lambda i: i.get("id") or 0), {"teams": teams, **extra}
    return [], {}


def fetch(url: str, timeout: float = 20) -> dict:
    m = re.search(r"/live-cricket-scores/(\d+)", url)
    mid = m.group(1) if m else None
    r = requests.get(url, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    state = _parse_cricbuzz_html(r.text, mid)
    innings, info = _innings(r.text, mid)
    state["innings"] = innings
    state["info"] = info
    if not state.get("match_title") and len(info.get("teams") or {}) == 2:
        state["match_title"] = " vs ".join(info["teams"].values())
    # Cricbuzz's own key stats: the current partnership and the last wicket
    clean = r.text.replace('\\"', '"')
    m = re.search(r'"partnerShip"\s*:\s*\{\s*"balls"\s*:\s*(\d+)\s*,\s*"runs"\s*:\s*(\d+)', clean)
    if m:
        state["partnership"] = {"runs": int(m.group(2)), "balls": int(m.group(1))}
    m = re.search(r'"lastWicket"\s*:\s*"([^"]+)"', clean)
    if m:
        state["last_wicket"] = re.sub(r"\s+", " ", m.group(1)).strip()
    return state


def matches(timeout: float = 20, recent: bool = False) -> list[dict]:
    """Live and upcoming matches from Cricbuzz's lists (recent=True: live and recently finished instead):
    title, series, desc, state, start (unix), link."""
    out, seen = [], set()
    pages = ("https://www.cricbuzz.com/cricket-match/live-scores",
             "https://www.cricbuzz.com/cricket-match/live-scores/recent-matches") if recent else \
        ("https://www.cricbuzz.com/cricket-match/live-scores",
         "https://www.cricbuzz.com/cricket-match/live-scores/upcoming-matches")
    for page in pages:
        try:
            html = requests.get(page, headers=HEADERS, timeout=timeout).text
        except requests.RequestException:
            continue
        clean = html.replace('\\"', '"').replace('\\/', '/')
        slugs = {m.group(1): m.group(0) for m in re.finditer(r'/live-cricket-scores/(\d+)/[a-z0-9-]+', clean)}
        dec = json.JSONDecoder()
        for m in re.finditer(r'\{\s*"matchInfo"\s*:', clean):
            try:
                data, _ = dec.raw_decode(clean[m.start():])
            except (json.JSONDecodeError, ValueError):
                continue
            i = data.get("matchInfo") or {}
            mid = str(i.get("matchId") or "")
            done = str(i.get("state", "")).lower() in ("complete", "abandon")
            if not mid or mid in seen or mid not in slugs or (done and not recent) or (recent and str(i.get("state", "")).lower() in ("preview", "upcoming")):
                continue
            seen.add(mid)
            t1, t2 = (i.get("team1") or {}).get("teamName"), (i.get("team2") or {}).get("teamName")
            start = int(i["startDate"]) // 1000 if str(i.get("startDate") or "").isdigit() else None
            end = int(i["endDate"]) // 1000 if str(i.get("endDate") or "").isdigit() else None
            out.append({"id": mid, "title": f"{t1} vs {t2}", "series": i.get("seriesName") or "",
                        "desc": i.get("matchDesc") or "", "format": i.get("matchFormat") or "",
                        "state": i.get("state") or "", "status": i.get("status") or "", "start": start, "end": end,
                        "url": "https://www.cricbuzz.com" + slugs[mid]})
    if recent:
        return sorted(out, key=lambda x: -(x["start"] or 0))
    return sorted(out, key=lambda x: (x["state"].lower() not in ("in progress", "innings break", "stumps", "toss"), x["start"] or 0))


# ---------------------------------------------------------------- full ball-by-ball (fallback when Cricinfo doesn't cover a match)
def _fill(e: dict) -> str:
    """Cricbuzz writes 'B0$' placeholders in the text and keeps the words in commentaryFormats."""
    t = e.get("commText") or ""
    for fmt in (e.get("commentaryFormats") or {}).values():
        for k, v in zip(fmt.get("formatId") or [], fmt.get("formatValue") or []):
            t = t.replace(k, v)
    return re.sub(r"<[^>]+>", "", t).strip()


def full_items(url: str, timeout: float = 20) -> list[dict]:
    """Every ball of the match from Cricbuzz's full commentary, in the same shape as Cricinfo's plays
    (so espn._ball and everything after it works unchanged). Oldest first."""
    m = re.search(r"/(\d{4,})(?:/|$)", url)
    if not m:
        return []
    mid, out, seq = m.group(1), [], 0
    for inn in range(1, 7):
        try:
            r = requests.get(f"https://www.cricbuzz.com/api/mcenter/{mid}/full-commentary/{inn}", headers=HEADERS, timeout=timeout)
            r.raise_for_status()
            com = (r.json().get("commentary") or [])
        except (requests.RequestException, ValueError):
            break
        rows = [e for c in com if c.get("inningsId") == inn for e in c.get("commentaryList") or [] if e.get("ballNbr")]
        if not rows:
            break
        seen = set()
        for e in sorted(rows, key=lambda e: e["timestamp"]):
            if e["timestamp"] in seen:
                continue
            seen.add(e["timestamp"])
            text = _fill(e)
            words = [v.lower() for f in (e.get("commentaryFormats") or {}).values() for v in f.get("formatValue") or []]
            low = text.lower()
            ev = (e.get("event") or "").upper()
            wicket = "WICKET" in ev
            pt = ("wide" if "wide" in words or re.search(r"\bwides?\b", low) else "no ball" if "no ball" in words or "no ball" in low
                  else "leg bye" if "leg bye" in low else "bye" if re.search(r"\bbyes?\b", low) else
                  "four" if "FOUR" in ev or "four" in words else "six" if "SIX" in ev or "six" in words else
                  "out" if wicket else "run")
            bat = (e.get("batsmanStriker") or {}).get("batName") or ""
            bowl = (e.get("bowlerStriker") or {}).get("bowlName") or ""
            dis = next((v for f in (e.get("commentaryFormats") or {}).values() for v in f.get("formatValue") or []
                        if wicket and re.search(r"\d+\(\d+\)", v)), "")
            if wicket and dis:                      # the batter who is out (a run out can be the non-striker)
                bat_out = re.split(r"\s+(?:c |b |lbw|st |run out|hit wicket|c and b)", dis)[0].strip()
            else:
                bat_out = ""
            seq += 1
            out.append({"period": inn, "sequence": seq, "bbbTimestamp": e["timestamp"],
                        "over": {"overs": e.get("overNumber") or 0, "number": int(float(e.get("overNumber") or 0)) + 1},
                        "playType": {"description": pt}, "scoreValue": int(e.get("totalRuns") or 0),
                        "dismissal": {"dismissal": True, "text": dis.replace(" c and b ", " c & b ")} if wicket else {},
                        "shortText": f"{bowl} to {bat_out or bat}, {'OUT' if wicket else pt}", "text": text.split(",", 1)[-1].strip(),
                        "batsman": {"athlete": {"displayName": bat_out or bat}}, "bowler": {"athlete": {"displayName": bowl}},
                        "team": {"abbreviation": e.get("batTeamName") or ""}, "teamScore": e.get("batTeamScore")})
    return out


def _scard_rows(box, kind: str) -> list[list[str]]:
    out = []
    for row in box.select(f"div.grid.scorecard-{kind}-grid"):
        cells = [c.get_text(" ", strip=True) for c in row.find_all(recursive=False)]
        if cells and cells[0] not in ("Batter", "Bowler"):
            out.append(cells)
    return out


def scorecard(url: str, timeout: float = 15) -> list[dict]:
    """Full batting and bowling cards of every innings, from Cricbuzz's scorecard page (2026-12-02).
    [{innings: 1, bat: [{name, how, r, b, f, s, sr, out}], bowl: [{name, o, m, r, w, eco}]}, ...]"""
    u = re.sub(r"/live-cricket-scores/", "/live-cricket-scorecard/", url)
    r = requests.get(u, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    out = []
    for box in soup.select('div[id^="scard-team-"]'):
        m = re.search(r"innings-(\d+)", box.get("id", ""))
        bat, bowl = [], []
        for c in _scard_rows(box, "bat"):
            if len(c) < 6:
                continue
            name, _, how = re.sub(r"\s+", " ", c[0]).partition("View match performance")
            how = re.sub(r"^\s*View profile\s*", "", how).strip()
            name = re.sub(r"\((?:c|wk|c & wk)\)", "", name).strip()
            bat.append({"name": name, "how": how or "not out", "r": c[1], "b": c[2], "f": c[3], "s": c[4], "sr": c[5],
                        "out": bool(how) and how.lower() not in ("not out", "batting")})
        for c in _scard_rows(box, "bowl"):
            if len(c) < 8:
                continue
            name = re.sub(r"\s+", " ", c[0]).split("View match performance")[0].strip()
            bowl.append({"name": name, "o": c[1], "m": c[2], "r": c[3], "w": c[4], "eco": c[7]})
        yet = []  # "Yet to Bat" / "Did not Bat": the rest of the XI, so the card can show all eleven
        lab = box.find(lambda t: t.name == "div" and not t.find("div")
                       and re.fullmatch(r"(?i)\s*(yet to bat|did not bat)\s*", t.get_text() or ""))
        if lab and lab.find_next_sibling("div"):
            yet = [a.get_text(" ", strip=True) for a in lab.find_next_sibling("div").find_all("a")]
        if bat or bowl:
            out.append({"innings": int(m.group(1)) if m else len(out) + 1, "bat": bat, "bowl": bowl, "yet": yet})
    return sorted(out, key=lambda x: x["innings"])
