"""Highlights Short (cricket): the whole match in one vertical video under 60 seconds, for YouTube Shorts and
Instagram Reels. Claude Code (the user's plan, never the paid API) writes the scenes from the match facts; VideoLab
draws them with the same animated graphics as the highlights video (no footage).

Narrated in English with captions; voice = "neerja" (female, Indian English) or "george" (male, English).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

MAX_SECONDS = 58.0        # YouTube Shorts and Reels both take up to 60 s; keep a margin

RULES = """You write ONE vertical highlights Short (9:16) for the cricket channel "{name}" ({style}): the WHOLE match
told in under 60 seconds, for YouTube Shorts and Instagram Reels at the same time. Every visual is an animated
graphic built from your JSON (no footage, no logos). Viewers are Indian cricket fans; many watch with the sound off,
so the ON-SCREEN TEXT must tell the story by itself.

FACTS: use ONLY facts stated in the input. Never invent or guess a score, dismissal, fielding position, milestone,
record or player detail. If something is unclear, leave it out and list it in left_out.

STORY (in this order, 6-8 scenes in `scenes`, total about 45-55 seconds):
1. HOOK (first scene, type "note" with an emoji icon): the result or the single most dramatic fact, e.g. kicker
   "WON BY 15 RUNS", headline "Defended 85 in 9 overs". It must make a scroller stop in 2 seconds.
2. Innings 1: how the total was built (a "progress" rail with the wickets and milestones, or the top scorer as a
   "player" scene).
3. Innings 2: how the chase went: the turning point (a "wicket" scene only if the dismissal mode and, for a catch,
   the fielder's position are known; otherwise a "progress" rail or "player" scene).
4. The finish and the standout performer ("player").
5. LAST scene "situation": the result as the big number with 2-3 tiles, and `question` = a short English question
   for the comments ("Who was the real hero?").
No "intro" scene (the hook replaces it). No two wicket scenes in a row. Keep text short: headlines of 2-5 words.

ON-SCREEN TEXT (kicker, headline, sub, labels, tiles, footer, question): ENGLISH only, broadcast style, digits
allowed. NARRATION (used only if the Short is voiced): {narration}

SCENE FIELDS: follow the scene types of the schema: intro (unused here), scoreboard (innings list + footer), wicket,
progress (startScore/startWkts/endScore, marks in score order: wickets and milestones), player (value, unit "RUNS"
or "WICKETS", 2-4 short facts, bars may be empty), note (icon, kicker, headline, sub), bowling, situation (big,
tiles, question).

`shorts`: an empty list (the scenes ARE the Short). title (English), header (top bug, e.g. "AMA vs JKNW · ISCL"),
teams (short code, name, jersey colour, ring colour), thumbnail (as the schema; it becomes the cover), youtube:
titles = 3 Short titles under 70 characters, English with the team codes first (e.g. "AMA vs JKNW highlights in
50 seconds | ISCL 2026"); description = 2-3 English lines about the match ending with "Animated highlights made from
the ball-by-ball data; no match footage is used."; tags = 8-12 hashtags-style words without #."""

VOICES = {"neerja": "edge:en-IN-NeerjaNeural", "george": "bm_george"}   # the two voices the user picked (2026-12-01)

IG_TAGS = ["reels", "cricketreels", "cricket", "crickethighlights", "cricketlovers", "instacricket", "cricketfans"]
# least important first: these go when the Short is too long (the hook and the last scene always stay)
DROP_ORDER = ["note", "bowling", "scoreboard", "wicket", "progress", "player"]


NARRATION = {
    "hi": "Hindi, Devanagari script, numbers as Hindi words, one short sentence per scene.",
    "en": ("English, like an energetic Indian TV cricket presenter: one short sentence per scene (8-14 words), "
           "numbers in digits are fine (\"84 for 6\", \"34 off 20\"), player names as written in the input."),
}


def _rules(cfg: dict, lang: str = "hi") -> str:
    return RULES.format(name=cfg["channel"]["name"], style=cfg["channel"]["style"], narration=NARRATION.get(lang, NARRATION["hi"]))


def _fit(scenes: list[dict], match: dict, cfg: dict, work: Path, tag: str, log) -> tuple[list[dict], dict]:
    """Lay out the scenes; while the Short is too long, drop the least important middle scene."""
    from .cricket import FPS, build
    scenes = list(scenes)
    while True:
        props = build(scenes, match, cfg, work, vertical=True, tag=tag, log=log)
        secs = props["durationInFrames"] / FPS
        if secs <= MAX_SECONDS or len(scenes) <= 3:
            return scenes, props
        middle = range(1, len(scenes) - 1)
        k = min(middle, key=lambda i: (DROP_ORDER.index(scenes[i]["type"]) if scenes[i]["type"] in DROP_ORDER else -1, -i))
        log(f"  {secs:.0f}s is too long: leaving out scene {k + 1} ({scenes[k]['type']})")
        scenes.pop(k)


def render(match: dict, out: Path, cfg: dict, *, voice: str = "neerja", look: str = "navy", name: str | None = None,
           log=print) -> Path:
    """match.json (scenes = the Short) -> out/shorts/NN_<name>.mp4 + posting.txt (YouTube) + reels.txt (Instagram)."""
    from .cricket import FPS, _voice_cfg, render_video
    from .story import slug
    voice = voice if voice in VOICES else "neerja"
    match = {**match, "lang": "en", "look": look}
    c = {**cfg, "cricket": {**cfg.get("cricket", {}), "audio": "voice", "voices": {"en": VOICES[voice]}}}
    work = out / ".work"
    work.mkdir(parents=True, exist_ok=True)
    sd = out / "shorts"
    sd.mkdir(parents=True, exist_ok=True)
    scenes, props = _fit(match["scenes"], match, c, work, "hl-" + voice, log)
    k = len(list(sd.glob("*.mp4"))) + 1
    f = sd / f"{k:02d}_{name or slug(match['title'], 40)}-highlights-{voice}.mp4"
    log(f"  {props['durationInFrames'] / FPS:.0f}s, {len(scenes)} scenes, voice {voice}: rendering…")
    render_video(props, f, work, _voice_cfg(c), "hl-" + voice, log, comp="Cricket", scale4k=False)
    y = match.get("youtube", {})
    title = (y.get("titles") or [match["title"]])[0]
    desc = y.get("description", "")
    tags = ["#" + re.sub(r"[^\w]", "", t) for t in y.get("tags", []) if re.sub(r"[^\w]", "", t)]
    yt = list(dict.fromkeys(tags))[:8] + ["#shorts"]
    ig = list(dict.fromkeys(tags + ["#" + t for t in IG_TAGS]))[:30]
    for fname, block in (("posting.txt", f"{f.name}\nTITLE: {title}\n{desc}\n{' '.join(yt)}\n"),
                         ("reels.txt", f"{f.name}\n{title}\n\n{desc}\n\n{' '.join(ig)}\n")):
        p = sd / fname
        old = p.read_text(encoding="utf-8").rstrip("\n") + "\n\n" if p.exists() and p.read_text(encoding="utf-8").strip() else ""
        p.write_text(old + block, encoding="utf-8")
    log(f"    {f.name}")
    return f


def add(url: str, out_dir: Path, cfg: dict, *, scope: str = "match", voice: str = "neerja", facts: str | None = None,
        log=print) -> Path:
    """The highlights Short into an existing Shorts folder (beside other formats). The script is kept in
    .work/highlights/match.json so the folder's own match.json stays as it is."""
    from .cricket_cc import make_plan
    from .cricket_source import match_text
    log("▶ highlights Short (under 60 s): reading the match…")
    if facts is None:
        _, facts = match_text(url, scope, log=log)
    hd = out_dir / ".work" / "highlights"
    hd.mkdir(parents=True, exist_ok=True)
    (hd / "facts.txt").write_text(facts + "\n", encoding="utf-8")
    make_plan(hd / "facts.txt", hd, cfg, log=log, rules=_rules(cfg, "en"))
    match = json.loads((hd / "match.json").read_text(encoding="utf-8"))
    if not (out_dir / "match.json").exists():
        (out_dir / "match.json").write_text(json.dumps({"title": match["title"], "style": "highlights short", "url": url},
                                                       ensure_ascii=False), encoding="utf-8")
    return render(match, out_dir, cfg, voice=voice, log=log)


def make(url: str, out_dir: Path, cfg: dict, *, scope: str = "match", voice: str = "neerja", log=print) -> Path:
    """Cricbuzz link -> a new folder with the highlights Short (silent, or voiced) and its YouTube/Instagram text."""
    from .cricket_cc import make_plan
    from .cricket_source import match_text
    t0 = time.time()
    log("▶ reading the match from Cricbuzz and Cricinfo…")
    _, facts = match_text(url, scope, log=log)
    base, n = out_dir, 2
    while any((out_dir / "shorts").glob("*.mp4")):     # never write over earlier videos
        out_dir = base.with_name(f"{base.name}-v{n}")
        n += 1
    out_dir.mkdir(parents=True, exist_ok=True)
    src = out_dir / ".work" / "facts.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(facts + "\n", encoding="utf-8")
    make_plan(src, out_dir, cfg, log=log, rules=_rules(cfg, "en"))
    match = json.loads((out_dir / "match.json").read_text(encoding="utf-8"))
    match["style"], match["url"] = "highlights short", url
    (out_dir / "match.json").write_text(json.dumps(match, ensure_ascii=False, indent=2), encoding="utf-8")
    render(match, out_dir, cfg, voice=voice, log=log)
    log(f"✔ done in {time.time() - t0:.0f}s → {out_dir}")
    return out_dir
