"""Cricket recap: a match file (facts + narration per scene, JSON) -> neural voice (Kokoro) -> animated
Remotion video ('Cricket' composition), Shorts and a thumbnail.

Every visual is drawn from match facts (scores, wickets, figures): no broadcast footage, no team or league logos.
The match file lives in projects/<p>/inbox/<match>.json; see projects/cricket/inbox for an example.
"""
from __future__ import annotations

import json
import math
import shutil
import time
from pathlib import Path

from typing import Literal, Optional

from pydantic import BaseModel

from . import music
from .story import FPS, _captions, _publish, _srt, render_video, remotion, slug, tts

SFX_DIR = Path(__file__).resolve().parent / "remotion" / "assets" / "sfx"

# minimum on-screen seconds per scene type (animations need time even if the line is short)
MIN_SECONDS = {"intro": 4.0, "scoreboard": 5.5, "wicket": 5.5, "progress": 7.0, "player": 6.5, "note": 4.0,
               "bowling": 5.0, "situation": 6.0}
LEAD = {"wicket": 0.4}  # seconds of picture before the narrator starts (default below)
TAIL = 0.45  # breath after each line
WICKET_DONE = {"bowled": 80, "lbw": 76, "caught": 92, "caught and bowled": 92, "stumped": 92, "run out": 92}  # frame the ball reaches the stumps/fielder


# ---------------------------------------------------------------- match file written by Claude
# Jersey colours for common teams (badge fill, ring); anything else gets what Claude picks.
TEAM_COLORS = {
    "IND": ("#1d4ed8", "#ff9933"), "NZ": ("#111111", "#d1d5db"), "AUS": ("#facc15", "#166534"),
    "ENG": ("#1e3a8a", "#dc2626"), "PAK": ("#166534", "#e5e7eb"), "SA": ("#15803d", "#facc15"),
    "SL": ("#1e40af", "#facc15"), "BAN": ("#047857", "#dc2626"), "AFG": ("#1d4ed8", "#dc2626"),
    "WI": ("#7f1d1d", "#facc15"), "IRE": ("#15803d", "#e5e7eb"), "ZIM": ("#b91c1c", "#facc15"),
}
FieldPosT = Literal["keeper", "first slip", "second slip", "third slip", "gully", "point", "cover", "mid-off",
                    "mid-on", "midwicket", "square leg", "fine leg", "third man", "bowler"]


class MTeam(BaseModel):
    short: str
    name: str
    color: str
    accent: str


class MInnings(BaseModel):
    team: str
    label: str
    score: str
    overs: Optional[str] = None
    note: Optional[str] = None


class MWicket(BaseModel):
    batter: str
    runs: str
    how: Literal["caught", "bowled", "caught and bowled", "lbw", "stumped", "run out"]
    fielder: Optional[str] = None
    position: Optional[FieldPosT] = None
    bowler: str
    at: str
    batting: str
    bowling: str
    detail: Optional[str] = None


class MMark(BaseModel):
    score: int
    kind: Literal["wicket", "milestone"]
    label: str
    sub: Optional[str] = None


class MProgress(BaseModel):
    team: str
    startScore: int
    startWkts: int
    endScore: int
    marks: list[MMark]


class MBar(BaseModel):
    label: str
    value: int


class MPlayer(BaseModel):
    name: str
    team: str
    value: int
    unit: str
    facts: list[str]
    bars: list[MBar]


class MBowlRow(BaseModel):
    name: str
    o: str
    m: int
    r: int
    w: int
    highlight: bool = False


class MBowling(BaseModel):
    team: str
    rows: list[MBowlRow]


class MBig(BaseModel):
    value: int
    prefix: Optional[str] = None
    label: str


class MTile(BaseModel):
    value: str
    label: str
    icon: Optional[str] = None


class MScene(BaseModel):
    type: Literal["intro", "scoreboard", "wicket", "progress", "player", "note", "bowling", "situation"]
    narration: str
    kicker: Optional[str] = None
    headline: Optional[str] = None
    sub: Optional[str] = None
    innings: Optional[list[MInnings]] = None
    footer: Optional[str] = None
    wicket: Optional[MWicket] = None
    progress: Optional[MProgress] = None
    player: Optional[MPlayer] = None
    icon: Optional[str] = None
    bowling: Optional[MBowling] = None
    big: Optional[MBig] = None
    tiles: Optional[list[MTile]] = None
    question: Optional[str] = None


class MShortItem(BaseModel):
    use: Optional[int] = None  # index of a main-video scene to reuse...
    narration: str  # ...with this (shorter) line
    scene: Optional[MScene] = None  # or a new scene (e.g. the hook)


class MShort(BaseModel):
    title: str
    description: str
    hashtags: list[str]
    items: list[MShortItem]


class MThumb(BaseModel):
    left: str
    right: str
    kicker: str
    lines: list[str]
    big: str
    bigLabel: str
    bigTeam: str


class MYoutube(BaseModel):
    titles: list[str]
    description: str
    tags: list[str]


class MatchPlan(BaseModel):
    title: str
    header: str
    teams: list[MTeam]
    scenes: list[MScene]
    shorts: list[MShort]
    thumbnail: MThumb
    youtube: MYoutube
    left_out: list[str]  # facts that were unclear/conflicting in the input and were therefore NOT used


SYSTEM = """You write animated cricket recap videos for the YouTube channel "{name}" ({style}). The video is
narrated in Hindi by a text-to-speech voice and every visual is an animated graphic built from your JSON (no match
footage, no logos). Viewers are Indian cricket fans.

FACTS: use ONLY facts stated in the input (scorecards, notes, live-feed log). Never invent or guess a score,
dismissal, fielding position, milestone, record, quote, injury or player detail. If sources conflict or something
is unclear, leave it out and list it in left_out. Do not add career stats or history that is not in the input.

NARRATION (Hindi, Devanagari script, conversational like a TV cricket show; English cricket words written in
Devanagari: विकेट, कैच, फॉलो-ऑन, स्टंप्स, बाउंड्री). WRITE EVERY NUMBER AS HINDI WORDS (तीन सौ छप्पन, not 356;
एक सौ सत्रह पर सात, not 117/7) because the voice reads digits badly. Player names in Devanagari. 1-4 sentences per
scene. Whole video: {minutes} minutes of narration (about 130 words a minute). End with a question for the comments.

ON-SCREEN TEXT (kicker, headline, labels, tiles, footer): short English, broadcast style ("NZ lead by 243",
"Player of the day"), digits allowed. `question` may be Hindi.

SCENE TYPES (use the fields of the type, leave the others null):
- intro: kicker (e.g. "Day 3 · Stumps"), headline (e.g. "2nd Test"), sub (venue). Always first.
- scoreboard: innings = every innings so far {{team (short code), label "1st innings", score "356" or "133/3",
  overs, note "Blundell 89 · Akash Deep 5 wkts"}}; footer = the lead/target/result line.
- wicket: animated ball on a top-down field. ONLY for dismissals whose mode is known; for "caught" the fielder's
  position must be known from the input (a catch by the wicketkeeper = "keeper"; "c & b" = caught and bowled). If
  the position of a catch is unknown, do not make a wicket scene for it (mention it in narration/progress instead).
  runs like "88" or "8 (15)"; at = team score at the fall "117/7"; batting/bowling = team short codes.
- progress: an innings (or a day's play) as a rail from startScore/startWkts to endScore with marks: every wicket
  ({{kind "wicket", label "Kamboj 0", sub "117/7"}}) and milestones ({{kind "milestone", label "Jurel 50",
  sub "199/8"}}). Marks must be in score order and between startScore and endScore.
- player: the standout performer: value (runs or wickets), unit "RUNS"/"WICKETS", 2-4 short facts, bars =
  partnerships or spells (may be empty).
- note: one news item (injury, substitution, record, weather, review) with an emoji icon, kicker, headline, sub.
- bowling: a bowling card for one innings, rows O-M-R-W, highlight the best 1-2.
- situation: the state of the match now: big number (lead/target/runs needed), 2-3 tiles, question. Always last.
Use 7-11 scenes; vary them; no two wicket scenes in a row.

SHORTS: {shorts} vertical Short(s), 20-40 seconds of narration each. items[0] is a new hook scene (usually a
"note" with an emoji: the most dramatic fact, said in the first 3 seconds); then reuse main scenes by index (use)
with a shorter narration. Title and description in Hinglish/Hindi, 4-6 hashtags.

ALSO: title (English, e.g. "NZ vs IND 2nd Test Day 3 Recap"), header (top-left bug, e.g. "NZ vs IND · 2nd Test ·
Day 3"), teams (short code, name, jersey colour, ring colour), thumbnail (left/right team codes, kicker "DAY 3",
2 lines of 2-3 words, big = one number, bigLabel = whose, bigTeam), youtube (3 titles under 70 characters mixing
Hindi and English, description in Hindi ending with "Animated recap made from the scorecard; no match footage is
used.", 8-12 tags)."""


def claude_match(source: str, cfg: dict, log=print, free: bool = False) -> dict | None:
    """Scorecard text / notes / feed log -> match dict (same shape as a hand-written match .json).
    free=True: only the free Gemini keys (no paid Claude API calls)."""
    from .claude import structured
    from .llm import json_long

    c = cfg.get("cricket", {})
    system = SYSTEM.format(name=cfg["channel"]["name"], style=cfg["channel"]["style"],
                           minutes=c.get("minutes", "2-3"), shorts=c.get("shorts", 1))
    user = f"Here is everything known about the match:\n\n{source}"
    if free:
        log("  writing the match script with Gemini (free keys)…")
        plan = json_long(system, user, MatchPlan, log=log)
    else:
        plan = structured(cfg, system, user, MatchPlan, log, "match script")
    if plan is None:
        return None
    return finish_plan(plan, log)


def finish_plan(plan: "MatchPlan", log=print) -> dict:
    """A written MatchPlan -> the match dict the renderer reads (team colours, shorts scenes resolved)."""
    m = plan.model_dump()
    teams = {}
    for t in m.pop("teams"):
        col = TEAM_COLORS.get(t["short"].upper())
        teams[t["short"]] = {**t, **({"color": col[0], "accent": col[1]} if col else {})}
    m["teams"] = teams
    m["lang"] = "hi"
    m["accent"] = "#facc15"
    m["scenes"] = [{k: v for k, v in sc.items() if v is not None} for sc in m["scenes"]]
    shorts = []
    for sh in m["shorts"]:
        items = []
        for it in sh.pop("items"):
            if it.get("scene"):
                items.append({**{k: v for k, v in it["scene"].items() if v is not None}, "narration": it["narration"]})
            elif it.get("use") is not None and 0 <= it["use"] < len(m["scenes"]):
                items.append({"use": it["use"], "narration": it["narration"]})
        shorts.append({**sh, "scenes": items})
    m["shorts"] = shorts
    if m.get("left_out"):
        log("  left out (unclear in the input): " + "; ".join(m["left_out"]))
    return m


def source_text(src: Path) -> str:
    """Everything known about a match: a .txt/.md file, or a folder with notes and/or a recorded feed."""
    from .cricket_feed import summarize

    if src.is_file():
        return src.read_text(encoding="utf-8")
    parts = [f"--- {f.name} ---\n{f.read_text(encoding='utf-8')}" for f in sorted(src.glob("*"))
             if f.suffix.lower() in {".txt", ".md"}]
    feed = summarize(src)
    if feed:
        parts.append("--- live feed log ---\n" + feed)
    if not parts:
        raise SystemExit(f"{src} has no notes (.txt/.md) or recorded feed (feed.jsonl)")
    return "\n\n".join(parts)


def _voice_cfg(cfg: dict) -> dict:
    """story.tts() reads cfg['story']; map this project's voice settings onto it."""
    c = cfg.get("cricket", {})
    return {**cfg, "story": {"voices": c.get("voices") or {}, "speed": c.get("speed", 1.0),
                             "resolution": c.get("resolution", "1080")}}


def _sfx(public: Path) -> None:
    for f in SFX_DIR.glob("*.wav"):
        dst = public / "sfx" / f.name
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, dst)


# silent videos (cricket.audio: none): each scene stays up long enough for its animation and on-screen text
SILENT_SECONDS = {"intro": 3.5, "scoreboard": 7.0, "wicket": 6.0, "progress": 8.0, "player": 7.0, "note": 4.0,
                  "bowling": 6.5, "situation": 6.5}


def _screen_words(sc: dict) -> int:
    """Rough count of words a viewer reads in a scene (headline, kicker, facts, tiles…)."""
    def walk(v):
        if isinstance(v, str):
            return len(v.split())
        if isinstance(v, dict):
            return sum(walk(x) for k, x in v.items() if k not in ("type", "narration", "icon", "batting", "bowling", "team", "kind"))
        if isinstance(v, list):
            return sum(walk(x) for x in v)
        return 0
    return walk(sc)


def build(scenes: list[dict], match: dict, cfg: dict, work: Path, *, vertical: bool, tag: str, log=print) -> dict:
    """Voice each scene and lay the scenes out on the frame timeline -> Remotion props.
    With cricket.audio = none: no voice, music, effects or narration captions; timing comes from the visuals."""
    silent = str(cfg.get("cricket", {}).get("audio", "voice")).lower() in ("none", "silent", "off", "false")
    vcfg = _voice_cfg(cfg)
    lang = match.get("lang", "hi")
    public = work / "public"
    (work / "voice").mkdir(parents=True, exist_ok=True)
    public.mkdir(parents=True, exist_ok=True)
    _sfx(public)
    out_scenes, narration, captions, sfx = [], [], [], []
    t = 0
    for i, sc in enumerate(scenes):
        text = (sc.get("narration") or "").strip()
        lead = int(LEAD.get(sc["type"], 0.25) * FPS)
        secs = 0.0
        if silent:
            base = SILENT_SECONDS.get(sc["type"], 5.0)
            dur = math.ceil(max(base, 1.2 + _screen_words(sc) / 3.2) * FPS)   # ~3 words a second on screen
            out_scenes.append({**{k: v for k, v in sc.items() if k != "narration"}, "from": t, "duration": dur,
                               "_script": text})
            t += dur
            continue
        if text:
            wav = work / "voice" / f"{tag}_{i:02d}.wav"
            secs = tts(text, lang, vcfg, wav)
            narration.append({"src": _publish(wav, public), "from": t + lead, "duration": math.ceil(secs * FPS)})
            captions += _captions(text, t + lead, math.ceil(secs * FPS))
        dur = max(math.ceil(MIN_SECONDS.get(sc["type"], 4.0) * FPS), lead + math.ceil((secs + TAIL) * FPS))
        body = {k: v for k, v in sc.items() if k != "narration"}
        out_scenes.append({**body, "from": t, "duration": dur})
        if i:
            sfx.append({"src": "sfx/whoosh.wav", "from": max(0, t - 6), "volume": 0.25})
        if sc["type"] == "wicket" and sc.get("wicket"):
            sfx.append({"src": "sfx/pop.wav", "from": t + WICKET_DONE.get(sc["wicket"]["how"], 92), "volume": 0.6})
        t += dur
    total = t + int(0.6 * FPS)
    track = None
    if silent:
        for sc in out_scenes:
            sc.pop("_script", None)
        return {
            "lang": lang, "vertical": vertical, "durationInFrames": total, "header": match["header"],
            "handle": cfg["channel"].get("handle"), "accent": match.get("accent", "#facc15"), "teams": match["teams"], "look": match.get("look", "navy"),
            "scenes": out_scenes, "narration": [], "sfx": [], "music": None, "captions": [], "showCaptions": False,
            "script": [{"at": round(sc["from"] / FPS, 1), "secs": round(sc["duration"] / FPS, 1), "type": sc["type"],
                        "line": (scenes[i].get("narration") or "").strip()} for i, sc in enumerate(out_scenes)],
        }
    picks = music.pick(cfg, match["title"])
    if picks:
        track = {"src": _publish(picks[0], public), "volume": float(cfg["music"].get("volume", 0.18)),
                 "duck": float(cfg["music"].get("duck", 0.06))}
    return {
        "lang": lang, "vertical": vertical, "durationInFrames": total, "header": match["header"],
        "handle": cfg["channel"].get("handle"), "accent": match.get("accent", "#facc15"), "teams": match["teams"], "look": match.get("look", "navy"),
        "scenes": out_scenes, "narration": narration, "sfx": sfx, "music": track, "captions": captions,
        "showCaptions": bool(cfg.get("cricket", {}).get("captions", True)),
    }


def _short_scenes(match: dict, sh: dict) -> list[dict]:
    """A Short lists scenes by index into the main video (reused as-is) or as full scene objects."""
    out = []
    for item in sh["scenes"]:
        if isinstance(item, int):
            out.append(match["scenes"][item])
        elif isinstance(item, dict) and "use" in item:  # reuse a scene with a different line
            out.append({**match["scenes"][item["use"]], **{k: v for k, v in item.items() if k != "use"}})
        else:
            out.append(item)
    return out


def render_thumbnail(match: dict, work: Path, out: Path) -> None:
    th = {"lang": match.get("lang", "hi"), "accent": match.get("accent", "#facc15"), "teams": match["teams"],
          **match["thumbnail"]}
    pfile = work / "thumb.props.json"
    pfile.write_text(json.dumps(th, ensure_ascii=False))
    remotion(["still", "src/index.ts", "CricketThumb", str(out), f"--props={pfile}", f"--public-dir={work / 'public'}",
              "--frame=0", "--image-format=jpeg", "--jpeg-quality=92"])


def make_cricket(src: Path, cfg: dict, *, use_ai: bool = True, fresh: bool = False, only: set[str] | None = None,
                 log=print, free: bool = False) -> Path:
    t0 = time.time()
    out = Path(cfg["_root"]) / cfg["paths"]["output"] / slug(src.stem)
    work = out / ".work"
    work.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == ".json":
        match = json.loads(src.read_text(encoding="utf-8"))
        shutil.copy(src, out / "match.json")
    elif (out / "match.json").exists() and not fresh:
        match = json.loads((out / "match.json").read_text(encoding="utf-8"))
        log("  script: using existing match.json (edit it and re-run, or --fresh to rewrite)")
    else:
        if not use_ai:
            raise SystemExit("Writing a recap from notes/feed needs Claude (drop --no-ai), or give a match .json")
        log(f"▶ {src.name}: writing the recap script with Claude…")
        match = claude_match(source_text(src), cfg, log, free=free)
        if match is None:
            raise SystemExit("Couldn't write the recap script (see above). Without an API key, ask Claude Code: "
                             f"\"write the cricket recap match.json for {src}\" and re-run this command.")
        (out / "match.json").write_text(json.dumps(match, ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"  wrote {out / 'match.json'} (edit it and re-run to change anything)")
    only = only or {"edit", "thumbnails", "shorts"}
    vcfg = _voice_cfg(cfg)
    name = slug(match["title"], 50)
    log(f"▶ {src.name}  ({len(match['scenes'])} scenes)")

    if "edit" in only:
        log("  voicing + laying out the recap…")
        props = build(match["scenes"], match, cfg, work, vertical=False, tag="long", log=log)
        log(f"  length {props['durationInFrames'] / FPS:.0f}s, rendering…")
        yt = out / "youtube"
        yt.mkdir(exist_ok=True)
        render_video(props, yt / f"{name}.mp4", work, vcfg, "long", log, comp="Cricket")
        (yt / f"{name}.srt").write_text(_srt(props["captions"]), encoding="utf-8")
        y = match.get("youtube", {})
        (yt / "metadata.txt").write_text(
            "TITLE OPTIONS\n" + "\n".join(f"- {x}" for x in y.get("titles", [match["title"]])) +
            "\n\nDESCRIPTION\n" + y.get("description", "") +
            "\n\nTAGS\n" + ", ".join(y.get("tags", [])) + "\n", encoding="utf-8")
    if "thumbnails" in only and match.get("thumbnail"):
        log("  thumbnail…")
        render_thumbnail(match, work, out / "thumbnail.jpg")
    if "shorts" in only and match.get("shorts"):
        sd = out / "shorts"
        sd.mkdir(exist_ok=True)
        lines = []
        for k, sh in enumerate(match["shorts"], 1):
            log(f"  short {k}/{len(match['shorts'])}: {sh['title']}")
            sprops = build(_short_scenes(match, sh), match, cfg, work, vertical=True, tag=f"short{k}", log=log)
            f = sd / f"{k:02d}_{sh.get('file') or slug(match['title'], 40) + f'-short{k}'}.mp4"
            render_video(sprops, f, work, vcfg, f"short{k}", log, comp="Cricket", scale4k=False)
            if sprops.get("script"):                     # silent render: a timed script for the user's own audio
                f.with_suffix(".script.txt").write_text(
                    f"{sh['title']}  ({sprops['durationInFrames'] / FPS:.1f}s, silent)\n\n" + "".join(
                        f"{x['at']:>5.1f}s  +{x['secs']:.1f}s  [{x['type']}]  {x['line']}\n" for x in sprops["script"]),
                    encoding="utf-8")
            lines.append(f"{f.name}\nTITLE: {sh['title']}\n{sh.get('description', '')}\n{' '.join(sh.get('hashtags', []))}\n")
        (sd / "posting.txt").write_text("\n".join(lines), encoding="utf-8")
    log(f"✔ done in {time.time() - t0:.0f}s → {out}")
    return out
