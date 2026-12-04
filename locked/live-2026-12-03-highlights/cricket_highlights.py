"""Highlights of a streamed cricket match: the big moments cut from OBS's recording of the stream, as they aired
(field view, scoreboard, the commentators' calls, the crowd).

Input: a marker the live engine writes in inbox/<match>/ (match_over.json, or day_over-<date>.json at a Test's close
of play) next to moments.json (every spoken line with its time) and feed.jsonl. OBS names recordings by their start
time ("2026-11-30 14-05-12.mkv"), so each moment maps to a spot in a file.

Output (output/<match>-highlights[-day]/), in the same layout as other cricket outputs so the Go live page can
review and upload it:
  youtube/<name>.mp4 + metadata.txt (titles, description with chapters, tags), thumbnail.jpg,
  shorts/NN_<name>.mp4 + posting.txt (vertical, one per biggest moment).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import textwrap
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import cricket_thumb as ct
from .story import slug

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
REC_NAME = re.compile(r"(\d{4})-(\d\d)-(\d\d)[ _](\d\d)-(\d\d)-(\d\d)")
ALWAYS = {"wicket": 5, "result": 5, "six": 4, "milestone": 4, "decision": 3, "check": 2}
MAX_FOURS = 12
PRE, POST = 6.0, 2.5            # seconds before the line starts (the ball animation) and after it ends (the crowd)
MIN_LEN, MAX_LEN = 10.0, 26.0   # YouTube chapters need 10 s each
LABEL = {"wicket": "WICKET", "six": "SIX", "four": "FOUR", "milestone": "MILESTONE", "result": "THE FINISH",
         "check": "REVIEW", "decision": "NOT OUT"}
# the live page replays fours, sixes and wickets in slow motion under a red REPLAY badge (fieldview.js .fvreplay,
# top-left of the field card). The highlights find the badge in the recording and cut those seconds out (2026-12-03).
BADGE_BOX = (80, 305, 200, 30)  # x, y, w, h in the 1920x1080 stream (inside the badge's red)


# the whole video stays within 10 minutes (user, 2026-12-03): the least important moments go first
BUDGET = 600.0
KEEP_RANK = {"result": 9, "wicket": 6, "milestone": 5, "six": 4, "decision": 3, "check": 2, "four": 1}


def fit(clips: list[dict], budget: float = BUDGET, fixed: float = 7.5, kept: float = 0.8) -> list[dict]:
    """Drop moments until the estimated length fits: fours, then reviews, sixes, milestones; wickets and the finish last.
    Within a kind, every other one goes first so what's left is spread over the match. The last two moments (the finish)
    always stay. kept = the share of a clip left after its replay is cut out (estimate)."""
    est = lambda c: (c["e"] - c["s"]) * kept
    total = fixed + sum(est(c) for c in clips)
    if total <= budget:
        return clips
    n = len(clips)
    order = []
    for k in sorted({c["kind"] for c in clips}, key=lambda k: KEEP_RANK.get(k, 1)):
        idx = [i for i, c in enumerate(clips) if c["kind"] == k and i < n - 2]
        order += idx[1::2] + idx[0::2]
    drop = set()
    for i in order:
        if total <= budget:
            break
        drop.add(i)
        total -= est(clips[i])
    return [c for i, c in enumerate(clips) if i not in drop]


# stream layout (1920x1080): the score bar and the field view card
SCORE_BOX = (48, 32, 880, 176)
FIELD_BOX = (48, 230, 880, 818)


# ---------------------------------------------------------------- recordings
def _probe(f: Path) -> float | None:
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                           capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip())
    except (ValueError, subprocess.SubprocessError):
        return None


def recordings(folder: Path) -> list[dict]:
    """OBS recordings with their wall-clock start (from the file name) and length."""
    out = []
    for f in folder.glob("*"):
        m = REC_NAME.search(f.stem)
        if not m or f.suffix.lower() not in (".mkv", ".mp4", ".mov", ".flv"):
            continue
        start = dt.datetime(*map(int, m.groups())).timestamp()
        dur = _probe(f)
        if not dur:                                   # still being written and not probe-able: until its last write
            dur = max(0.0, f.stat().st_mtime - start)
        out.append({"path": f, "start": start, "end": start + dur})
    return sorted(out, key=lambda r: r["start"])


def _rec_for(recs: list[dict], s: float, e: float) -> dict | None:
    best = None
    for r in recs:
        cover = min(e, r["end"]) - max(s, r["start"])
        if cover > 0 and (best is None or cover > best[0]):
            best = (cover, r)
    return best[1] if best and best[0] >= 6 else None


# ---------------------------------------------------------------- picking moments
def pick(moments: list[dict], start: float | None, end: float | None) -> list[dict]:
    ms = [m for m in moments if m.get("t") and (start is None or m["t"] >= start) and (end is None or m["t"] <= end)]
    keep = [m for m in ms if m.get("kind") in ALWAYS]
    fours = [m for m in ms if m.get("kind") == "four"]
    if len(fours) > MAX_FOURS:                         # evenly spread, always including the last few
        step = len(fours) / MAX_FOURS
        fours = [fours[int(i * step)] for i in range(MAX_FOURS - 3)] + fours[-3:]
    clips = []
    for m in sorted(keep + fours, key=lambda m: m["t"]):
        s = m["t"] - PRE
        e = m["t"] + float(m.get("dur") or 4) + POST
        e = max(e, s + MIN_LEN)
        e = min(e, s + MAX_LEN)
        if clips and s <= clips[-1]["e"] + 1.5:       # overlapping moments become one clip (appeal -> decision)
            c = clips[-1]
            c["e"] = min(max(c["e"], e), c["s"] + MAX_LEN + 10)
            c["kinds"].append(m["kind"]); c["texts"].append(m.get("text") or "")
            continue
        clips.append({"s": s, "e": e, "kinds": [m["kind"]], "texts": [m.get("text") or ""]})
    for c in clips:
        c["kind"] = max(c["kinds"], key=lambda k: ALWAYS.get(k, 1))
        c["text"] = next((t for k, t in zip(c["kinds"], c["texts"]) if k == c["kind"]), c["texts"][0])
    return clips


# ---------------------------------------------------------------- video
def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-600:])


ENC = ["-c:v", "h264_videotoolbox", "-b:v", "8M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
       "-ac", "2"]


def _cut_part(rec: dict, s: float, e: float, out: Path) -> float:
    s = max(s, rec["start"]); e = min(e, rec["end"])
    n = e - s
    fo = max(0.0, n - 0.45)
    _run([FFMPEG, "-y", "-v", "error", "-ss", f"{s - rec['start']:.2f}", "-i", str(rec["path"]), "-t", f"{n:.2f}",
          "-vf", f"fps=30,scale=1920:1080,fade=in:0:d=0.3,fade=out:st={fo:.2f}:d=0.45",
          "-af", f"aresample=48000,afade=in:d=0.3,afade=out:st={fo:.2f}:d=0.45", *ENC, str(out)])
    return n


def _replay_spans(rec: dict, s: float, e: float) -> list[tuple[float, float]]:
    """Where the REPLAY badge is on screen between s and e (absolute times), from the recording itself."""
    import numpy as np
    x, y, w, h = BADGE_BOX
    fps = 5
    p = subprocess.run([FFMPEG, "-v", "error", "-ss", f"{s - rec['start']:.2f}", "-i", str(rec["path"]), "-t", f"{e - s:.2f}",
                        "-vf", f"fps={fps},scale=1920:1080,crop={w}:{h}:{x}:{y}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True)
    a = np.frombuffer(p.stdout, np.uint8)
    n = len(a) // (w * h * 3)
    spans: list[list[float]] = []
    for i in range(n):
        f = a[i * w * h * 3:(i + 1) * w * h * 3].reshape(h, w, 3).astype(int)
        red = ((f[..., 0] > 180) & (f[..., 1] < 80) & (f[..., 2] < 80)).mean()
        if red > 0.45:
            t = s + i / fps
            if spans and t - spans[-1][1] <= 0.6:
                spans[-1][1] = t
            else:
                spans.append([t, t])
    return [(a0 - 0.35, b0 + 0.9) for a0, b0 in spans]   # a little either side: the camera swings in and back


def _cut(rec: dict, s: float, e: float, out: Path) -> float:
    """Cut s..e from the recording, leaving out the stream's slow-motion replays."""
    s = max(s, rec["start"]); e = min(e, rec["end"])
    keep, at = [], s
    for a, b in _replay_spans(rec, s, e):
        if a - at >= 1.5:
            keep.append((at, a))
        at = max(at, b)
    if e - at >= 1.5:
        keep.append((at, e))
    if not keep:
        return 0.0
    if len(keep) == 1:
        return _cut_part(rec, *keep[0], out)
    parts, n = [], 0.0
    for k, (a, b) in enumerate(keep):
        f = out.with_name(f"{out.stem}_{k}.mp4")
        n += _cut_part(rec, a, b, f)
        parts.append(f)
    _concat(parts, out)
    for f in parts:
        f.unlink(missing_ok=True)
    return n


def _still(img: Path, secs: float, out: Path, w: int = 1920, h: int = 1080) -> None:
    _run([FFMPEG, "-y", "-v", "error", "-loop", "1", "-t", f"{secs}", "-i", str(img), "-f", "lavfi", "-t", f"{secs}",
          "-i", "anullsrc=r=48000:cl=stereo", "-vf", f"fps=30,scale={w}:{h},fade=in:0:d=0.4,fade=out:st={secs - 0.5}:d=0.5",
          "-shortest", *ENC, str(out)])


def _concat(parts: list[Path], out: Path) -> None:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    _run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
          "-movflags", "+faststart", str(out)])
    lst.unlink(missing_ok=True)


def _end_card(info: dict, status: str, out: Path) -> None:
    img = Image.new("RGB", (1920, 1080), (11, 18, 32))
    d = ImageDraw.Draw(img)
    f1, f2, f3 = ct._font(ct.IMPACT, 120), ct._font(ct.BLACK, 54), ct._font(ct.BLACK, 40)
    d.text((960, 380), (status or "Thanks for watching").upper(), font=ct._fit(d, (status or "").upper() or "X", ct.IMPACT, 1700, 120),
           fill=(250, 204, 21), anchor="mm")
    d.text((960, 560), "THANKS FOR WATCHING", font=f2, fill="white", anchor="mm")
    d.text((960, 660), "Subscribe for live Hindi commentary on every big match", font=f3, fill=(203, 213, 225), anchor="mm")
    d.text((960, 980), "RZOO LIVE", font=f3, fill=(148, 163, 184), anchor="mm")
    img.save(out)


def _short_frame(kind: str, text: str, info: dict, out: Path) -> None:
    """1080x1920 background: big label + caption on top, match and channel at the bottom."""
    img = Image.new("RGB", (1080, 1920), (11, 18, 32))
    d = ImageDraw.Draw(img)
    col = {"wicket": (239, 68, 68), "six": (168, 85, 247), "four": (59, 130, 246), "milestone": (250, 204, 21),
           "result": (250, 204, 21)}.get(kind, (250, 204, 21))
    lab = LABEL.get(kind, kind.upper()) + ("!" if kind in ("wicket", "six", "four") else "")
    ct._outlined(d, (540, 130), lab, ct._fit(d, lab, ct.IMPACT, 960, 170), fill=col, stroke=8)
    cap = re.sub(r"\s+", " ", text or "").strip()
    lines = textwrap.wrap(cap, 30)[:3]
    cf = ct._font(ct.BLACK, 42)
    for i, ln in enumerate(lines):
        d.text((540, 236 + i * 54), ln, font=cf, fill="white", anchor="mm")
    teams = list((info.get("teams") or {}).values())
    match = " vs ".join(teams[:2]) if len(teams) >= 2 else ""
    ev = " · ".join(x for x in (re.sub(r",?\s*20\d\d(-\d\d)?", "", str(info.get("series") or "")).strip(),
                                str(info.get("desc") or "").split(",")[0]) if x)
    d.text((540, 1650), match.upper(), font=ct._fit(d, match.upper() or "X", ct.IMPACT, 1000, 84), fill="white", anchor="mm")
    d.text((540, 1735), ev.upper(), font=ct._fit(d, ev.upper() or "X", ct.BLACK, 1000, 36), fill=(250, 204, 21), anchor="mm")
    d.text((540, 1840), "LIVE HINDI COMMENTARY · RZOO LIVE", font=ct._font(ct.BLACK, 32), fill=(148, 163, 184), anchor="mm")
    img.save(out)


def _short(clip: Path, kind: str, text: str, info: dict, out: Path, work: Path) -> None:
    bg = work / f"{out.stem}_bg.png"
    _short_frame(kind, text, info, bg)
    sx, sy, sw, sh = SCORE_BOX
    fx, fy, fw, fh = FIELD_BOX
    score_h = round(1080 * sh / sw / 2) * 2
    field_h = round(1080 * fh / fw / 2) * 2
    top = 340
    _run([FFMPEG, "-y", "-v", "error", "-i", str(bg), "-i", str(clip), "-filter_complex",
          f"[1:v]split=2[a][b];[a]crop={sw}:{sh}:{sx}:{sy},scale=1080:{score_h}[s];"
          f"[b]crop={fw}:{fh}:{fx}:{fy},scale=1080:{field_h}[f];"
          f"[0:v][s]overlay=0:{top}[t];[t][f]overlay=0:{top + score_h + 14},fps=30,format=yuv420p[v]",
          "-map", "[v]", "-map", "1:a", *ENC, "-movflags", "+faststart", "-shortest", str(out)])


# ---------------------------------------------------------------- text
def _clock(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def _texts(info: dict, status: str, label: str | None, chapters: list[tuple[float, str]]) -> dict:
    teams = info.get("teams") or {}
    codes, full = list(teams.keys()), list(teams.values())
    A, B = (full + ["", ""])[:2]
    a, b = (codes + ["", ""])[:2]
    series_raw = str(info.get("series") or "")
    year = (re.search(r"20\d\d(-\d\d)?", series_raw) or [str(dt.date.today().year)])[0]
    series = re.sub(r",?\s*20\d\d(-\d\d)?", "", series_raw).strip()
    desc = str(info.get("desc") or "").split(",")[0].strip()
    when = f"{desc} {label}".strip() if label else desc
    # searchable titles (user rule, 2026-12-03): full team names first, then the league's short name + year ("ILT20 2026")
    from .youtube_live import LEAGUES
    tour = bool(re.search(r"\btour of\b", series_raw, re.I))
    league = "" if tour else next((n for pat, n in LEAGUES if re.search(pat, series_raw, re.I)), series if len(series) <= 28 else "")
    lg = f"{league} {year}" if league else f"{desc} {year}".strip()
    big = bool(re.search(r"final|semi|qualifier|eliminator", desc, re.I)) or tour
    extra = f" {when}" if (big or label) and when and when not in lg else ""
    vs = f"{A} vs {B}"
    titles = [f"{vs} Highlights | {lg}{extra} | Hindi Commentary",
              f"{lg} Highlights: {vs}{extra} | Every Wicket & Six",
              f"{vs} Highlights {year} | {when} | Hindi Commentary"]
    if len(titles[0]) > 100:
        vs = f"{a} vs {b}"
        titles = [t.replace(f"{A} vs {B}", vs) for t in titles]
    titles = [re.sub(r"\s{2,}", " ", t).strip()[:100] for t in titles]
    tag = lambda x: "#" + re.sub(r"[^A-Za-z0-9]", "", x)
    description = "\n".join([
        f"{A} vs {B} highlights{(' – ' + when) if when else ''}, {series} {year}.".replace(" ,", ","),
        status or "", "",
        "Every wicket, six and big moment as called live on Rzoo Live, with Hinglish commentary from Prabhat and Swara.",
        "Scores and animated field view only, no match footage.", "",
        *(f"{_clock(t)} {name}" for t, name in chapters), "",
        "Subscribe for live Hindi commentary on every big match.", "",
        " ".join([tag(f"{a}v{b}"), tag(league) if league else tag(series.replace(" ", "")[:30]) if series else "", "#CricketHighlights",
                  "#HindiCommentary", "#Cricket"]).strip()])
    tags = [f"{A} vs {B} highlights", f"{league} {year} highlights" if league else "", f"{league} highlights" if league else "",
            f"{a} vs {b} highlights", f"{A} vs {B}", f"{series} highlights",
            f"{series} {year}", f"{A} vs {B} {when}".strip(), "cricket highlights", "cricket highlights hindi",
            "hindi commentary", A, B]
    return {"titles": titles, "description": description, "tags": [t for t in tags if t.strip()], "vs": vs}


# ---------------------------------------------------------------- the job
def out_name(marker: Path) -> str:
    base = slug(marker.parent.name, 60)
    if marker.name == "match_over.json":
        return f"{base}-highlights"
    return f"{base}-highlights-{marker.stem.replace('day_over-', '')}"


def _match_url(info: dict, title: str) -> str | None:
    """The match's Cricbuzz link, from Cricbuzz's live and recent lists (same teams and match description)."""
    from .live import cricbuzz
    teams = {t.lower() for t in (info.get("teams") or {}).values()}
    desc = str(info.get("desc") or "").split(",")[0].strip().lower()
    for m in cricbuzz.matches(recent=True):
        if {x.strip().lower() for x in m["title"].split(" vs ")} == teams and (not desc or desc in m["desc"].lower()):
            return m["url"]
    return None


def _repair(rows: list[dict], info: dict, title: str, recs: list[dict], url: str | None, work: Path, log) -> list[dict]:
    """Clips for the balls the stream recording missed (started late, OBS stopped), re-aired through the live engine
    and page with the usual voices. Each clip carries its own recording and a sort time that puts it in match order."""
    from . import cricket_reair
    from .cricket_replay import match_balls
    url = url or _match_url(info, title)
    if not url:
        log("  ! couldn't find the match on Cricbuzz, so the overs the stream missed stay out")
        return []
    mb = match_balls(url)
    seen: dict = {}
    for r in rows:
        m = re.search(r"\(([\d.]+) ov", r.get("score") or "")
        if m and r.get("t"):
            seen.setdefault((r.get("current_innings"), float(m.group(1))), dt.datetime.fromisoformat(r["t"]).timestamp())
    gaps, lag = cricket_reair.missing(mb["balls"], recs, seen)
    big = lambda b: b.get("is_wicket") or (b.get("runs") or 0) >= 4
    gaps = [(lo, hi) for lo, hi in gaps if any(big(b) for b in mb["balls"][lo:hi + 1])]
    out = []
    for g, (lo, hi) in enumerate(gaps):
        rec_file, moments = cricket_reair.reair(mb, lo, hi, url, work / f"reair{g}", log)
        rec = {"path": rec_file, "start": recordings(rec_file.parent)[0]["start"], "end": 0}
        rec["end"] = rec["start"] + (_probe(rec_file) or 0)
        base = mb["balls"][lo]["ts"] / 1000 + lag - 1      # just before the stream picks up again
        cs = pick(moments, None, None)
        for c in cs:
            c["rec"], c["sort"] = rec, base + (c["s"] - cs[0]["s"]) / 1000
        out += cs
        log(f"  re-aired: {len(cs)} moments from innings {mb['balls'][lo]['inn']} {mb['balls'][lo]['ball_number']}-{mb['balls'][hi]['ball_number']}")
    return out


def make_highlights(marker: Path, cfg: dict, log=print, rec_dir: Path | None = None, out: Path | None = None,
                    url: str | None = None, repair: bool = True) -> Path:
    t0 = time.time()
    d = marker.parent
    meta = json.loads(marker.read_text(encoding="utf-8"))
    moments = json.loads((d / "moments.json").read_text(encoding="utf-8")) if (d / "moments.json").exists() else []
    rows = [json.loads(l) for l in (d / "feed.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] \
        if (d / "feed.jsonl").exists() else []
    info = next((r.get("info") for r in reversed(rows) if (r.get("info") or {}).get("teams")), {}) or {}
    status = meta.get("status") or ""
    label = meta.get("label")
    out = out or Path(cfg["_root"]) / cfg["paths"]["output"] / out_name(marker)
    work = out / ".work"
    work.mkdir(parents=True, exist_ok=True)

    clips = pick(moments, meta.get("start"), meta.get("end"))
    log(f"  {len(clips)} moments picked ({', '.join(sorted({c['kind'] for c in clips}))})")
    if not clips:
        raise SystemExit("No big moments were called on the stream in this window, so there's nothing to cut.")
    if rec_dir is None:
        from . import obs
        try:
            rec_dir = Path(obs.record_dir())
        except Exception:  # noqa: BLE001
            rec_dir = Path.home() / "Movies" / "OBS"
    recs = recordings(rec_dir)
    log(f"  {len(recs)} OBS recordings in {rec_dir}")

    if repair and meta.get("start") is None:          # a whole match: put back what the stream missed (2026-12-03)
        try:
            clips = sorted(clips + _repair(rows, info, meta.get("title") or "", recs, url or meta.get("url"), work, log),
                           key=lambda c: c.get("sort", c["s"]))
        except Exception as e:  # noqa: BLE001 - the stream's own moments still make a video
            log(f"  ! couldn't re-air the missing overs ({e})")
    before = len(clips)
    clips = fit(clips)
    if len(clips) < before:
        log(f"  kept {len(clips)} of {before} moments to stay within {BUDGET / 60:.0f} minutes")
    parts, chapters, cut = [], [], []
    intro = work / "intro.png"
    ct.make(info, intro, badge="HIGHLIGHTS", tag=(label or "HINDI COMMENTARY").upper(), out_size=(1920, 1080))
    _still(intro, 3.5, work / "p000_intro.mp4")
    parts.append(work / "p000_intro.mp4")
    chapters.append((0.0, "Intro"))
    clock = 3.5
    missing = 0
    for i, c in enumerate(clips, 1):
        rec = c.get("rec") or _rec_for(recs, c["s"], c["e"])
        if not rec:
            missing += 1
            continue
        if clock > BUDGET - 4.0 - 12 and i < len(clips) - 1:   # the estimate ran over: keep room for the finish
            continue
        f = work / f"p{i:03d}.mp4"
        n = _cut(rec, c["s"], c["e"], f)
        if n < 3:                                      # all replay: nothing worth keeping
            missing += 1
            continue
        parts.append(f)
        cap = re.sub(r"\s+", " ", c["text"]).strip()
        chapters.append((clock, f"{LABEL.get(c['kind'], c['kind'].title()).title()}: {cap[:60]}".rstrip(": ")))
        cut.append({**c, "file": f, "len": n})
        clock += n
        log(f"  cut {i}/{len(clips)} {c['kind']} ({n:.0f}s)")
    if missing:
        log(f"  ! {missing} moments weren't in any OBS recording (was OBS recording then?)")
    if not cut:
        raise SystemExit("None of the moments are in an OBS recording. Highlights need OBS to record while it streams "
                         "(VideoLab starts that when it goes live).")
    end = work / "end.png"
    _end_card(info, status, end)
    _still(end, 4.0, work / "p999_end.mp4")
    parts.append(work / "p999_end.mp4")

    tx = _texts(info, status, label, chapters)
    name = slug(tx["titles"][0], 70)
    yt = out / "youtube"
    yt.mkdir(exist_ok=True)
    for old in yt.glob("*.mp4"):
        old.unlink()
    _concat(parts, yt / f"{name}.mp4")
    (yt / "metadata.txt").write_text("TITLE OPTIONS\n" + "".join(f"- {t}\n" for t in tx["titles"]) +
                                     "\nDESCRIPTION\n" + tx["description"] + "\n\nTAGS\n" + ", ".join(tx["tags"]) + "\n",
                                     encoding="utf-8")
    try:                                               # the field-view thumbnail, design B (close-up six), 2026-12-03
        from . import cricket_field_thumb
        cricket_field_thumb.make(info, out / "thumbnail.jpg", tag=(label or "HINDI COMMENTARY").upper(), work=work, design="B",
                                 badge="HIGHLIGHTS")
    except Exception as e:  # noqa: BLE001 - no browser etc.: the plain team-colour thumbnail
        log(f"  field thumbnail failed ({e}); using the plain one")
        ct.make(info, out / "thumbnail.jpg", badge="HIGHLIGHTS", tag=(label or "HINDI COMMENTARY").upper())
    log(f"  highlights: {clock + 4:.0f}s from {len(cut)} moments")

    # Shorts: the biggest moments, vertical
    sd = out / "shorts"
    shutil.rmtree(sd, ignore_errors=True)
    sd.mkdir()
    best = sorted(cut, key=lambda c: (-ALWAYS.get(c["kind"], 1), c["s"]))[:3]
    posting = []
    for k, c in enumerate(sorted(best, key=lambda c: c["s"]), 1):
        lab = LABEL.get(c["kind"], c["kind"].upper())
        f = sd / f"{k:02d}_{slug(lab + '-' + tx['vs'], 50)}.mp4"
        _short(c["file"], c["kind"], c["text"], info, f, work)
        a_b = re.sub(r"[^A-Za-z0-9]", "", tx["vs"].replace(" vs ", "v"))
        posting += [f.name, f"TITLE: {lab.title()}! {tx['vs']} {(label or str(info.get('desc') or '').split(',')[0])} | Hindi Commentary".strip(),
                    re.sub(r"\s+", " ", c["text"]).strip(), f"#{a_b} #cricket #CricketHighlights #HindiCommentary #shorts", ""]
        log(f"  short {k}: {lab}")
    (sd / "posting.txt").write_text("\n".join(posting), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    log(f"✔ highlights done in {time.time() - t0:.0f}s → {out}")
    return out
