"""Faceless Hinglish tech videos with your own voice.

  1. `videolab -p tech idea "Docker kya hai"`  -> Claude writes inbox/<topic>/script.md (to read) + plan.json
  2. you record yourself reading script.md, pausing ~2 s between parts, and drop the audio in that folder
     (optionally screen clips named part3.mp4 etc. to replace the animation of part 3)
  3. `videolab -p tech process inbox/<topic>` (or `watch`) -> cleaned voice, every part's animation synced
     to where you say it, captions, music, long video, Shorts and thumbnail.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path
from typing import Literal, Optional

import numpy as np
from pydantic import BaseModel

from . import ff, music
from .story import FPS, REMOTION, _publish, remotion, render_video, slug

AUDIO_EXT = {".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus", ".flac", ".caf", ".aiff", ".aif"}
CLIP_RE = re.compile(r"^(?:part)?[\s_-]*(\d+)\.(mp4|mov|m4v|webm|mkv)$", re.I)
SR = 48000

Visual = Literal["screen", "title", "code", "terminal", "diagram", "flow", "bullets", "compare", "stat", "keyword",
                 "versus", "analogy", "pack"]
Style = Literal["neon", "sketch", "3d"]


# ---------------------------------------------------------------- plan schema
class TermLine(BaseModel):
    cmd: str
    output: Optional[str] = None


class Node(BaseModel):
    label: str
    icon: Optional[str] = None


class Row(BaseModel):
    left: str
    right: str


class Part(BaseModel):
    narration: str
    visual: Visual
    headline: Optional[str] = None
    subtitle: Optional[str] = None
    code: Optional[str] = None
    code_lang: Optional[str] = None
    code_file: Optional[str] = None
    highlight_lines: Optional[list[int]] = None
    terminal: Optional[list[TermLine]] = None
    nodes: Optional[list[Node]] = None
    bullets: Optional[list[str]] = None
    compare_left: Optional[str] = None
    compare_right: Optional[str] = None
    rows: Optional[list[Row]] = None
    stat_value: Optional[float] = None
    stat_prefix: Optional[str] = None
    stat_suffix: Optional[str] = None
    stat_label: Optional[str] = None
    keyword: Optional[str] = None
    keyword_sub: Optional[str] = None
    emoji: Optional[str] = None
    code_notes: Optional[list[Optional[str]]] = None  # code: short label per line (shown with an arrow), null = none
    # versus: "works here ✓ / fails there ✗"
    left: Optional[str] = None
    right: Optional[str] = None
    # analogy: "<concept> = <like>", optional places it travels through, result line
    concept: Optional[str] = None
    like: Optional[str] = None
    places: Optional[list[str]] = None
    result: Optional[str] = None
    # pack: center thing + items packed into a box
    center: Optional[str] = None
    items: Optional[list[str]] = None
    box: Optional[str] = None
    style: Optional[Style] = None  # this part's own look (else the video's)
    screen: Optional[str] = None  # "screen" template: your screen video (Filmora export), relative to the video folder
    screen_in: Optional[float] = None   # trim: start / end second in that video
    screen_out: Optional[float] = None
    screen_bg: Optional[str] = None     # "pastel" = soft gradient behind the window; None = the style's background
    screen_sound: bool = True           # play the screen video's own sound
    screen_volume: float = 1.0
    chapter: Optional[str] = None       # starts a chapter here: its title shows in the top-right part card


# Look > Font choices (keep in sync with remotion/src/deck/fonts.ts); Montserrat is the default
FONTS = ("montserrat", "bebas", "helvetica", "roboto", "lato", "quicksand", "cutivemono", "proxima")


class Thumb(BaseModel):
    """Thumbnail (VideoLab Studio > Thumbnail): a template filled from the video (src/deck/thumbs.tsx DeckThumb)."""
    template: Literal["board", "logos", "vs", "word"] = "board"
    title: Optional[str] = None       # None = the video's thumbnail text
    highlight: Optional[str] = None   # None = first word
    badge: Optional[str] = None       # None = "Explained in N Mins!" from the real length; "" = no badge
    nodes: Optional[list[str]] = None  # board; None = the video's first Flow part
    left: Optional[str] = None        # vs; None = the video's first Works-vs-Fails part
    right: Optional[str] = None
    logos: Optional[list[str]] = None  # logos / word: brand names; None = brands found in the title
    bg: Optional[Literal["auto", "light", "dark"]] = "auto"


class Look(BaseModel):
    """How the video looks (VideoLab Studio > Look). Missing = project defaults (config tech.*)."""
    style: Style = "neon"
    accent: Optional[str] = None
    accent2: Optional[str] = None
    accent3: Optional[str] = None
    font: Optional[str] = "montserrat"  # Studio font id (src/deck/fonts.ts FONTS); unknown/None = Montserrat
    captions: bool = True
    sfx: bool = True
    sfx_volume: float = 0.6
    music_volume: float = 0.16
    part_card: bool = True  # "PART 2 OF 6" card in the top right (for parts that have a chapter title)


class TechShort(BaseModel):
    start_part: int
    end_part: int
    hook: str
    title: str
    description: str
    hashtags: list[str]


class TechPlan(BaseModel):
    title: str
    language: Optional[str] = None  # per video: "english" / "hinglish" (missing = project default tech.language)
    youtube_titles: list[str]
    description: str
    tags: list[str]
    thumbnail_text: str
    thumbnail_emoji: str
    parts: list[Part]
    shorts: list[TechShort]
    look: Optional[Look] = None
    thumb: Optional[Thumb] = None


LANGUAGES = {
    "hinglish": dict(
        audience="Indian developers and students",
        rule="""Write the narration in HINGLISH in Roman script, the way Indian tech YouTubers actually talk: Hindi sentence
structure with English technical words ("Docker basically ek tool hai jo aapke app ko ek box mein pack kar deta
hai"). Keep technical terms in English. Conversational, confident, friendly ("dekho", "simple si baat hai",
"samjho aise"), short sentences that are easy to read aloud. The creator reads it with their own voice.""",
        analogies="Indian everyday analogies (tiffin box, train reservation, kirana store, UPI)",
        text="Hinglish",
        title_eg='"Docker Explained in 5 Minutes (Hindi)"',
        tag_rule="English and Hindi search terms"),
    "english": dict(
        audience="developers worldwide",
        rule="""Write the narration in clear, natural spoken ENGLISH: confident, curious, no filler, short sentences that
are easy to read aloud. Explain the mechanism (what actually happens, step by step), not just definitions.
The creator reads it with their own voice.""",
        analogies="simple everyday analogies",
        text="English",
        title_eg='"Kubernetes Finally Makes Sense"',
        tag_rule="search phrases people type"),
}


def language_of(plan_or_none, cfg: dict) -> str:
    """Per-video language (plan.language), else the project default (tech.language), else hinglish."""
    lang = getattr(plan_or_none, "language", None) or cfg["tech"].get("language") or "hinglish"
    return lang if lang in LANGUAGES else "hinglish"


SYSTEM = """You write scripts for "{name}", a faceless YouTube channel: {style}. The creator is a software engineer
with 7 years of experience. The audience is {audience}.

{language_rule}

Structure:
- Part 1: a hook in the first 5-10 seconds (a relatable problem, surprising fact or promise), then say what the
  viewer will learn. No "hello guys, welcome back".
- Explain with {analogies} where they help.
- Show real, correct, runnable code and commands; keep code short (max ~12 lines, max ~50 characters per line).
- End with a one-line recap and a short call to action (subscribe / comment a question), max 2 sentences.
{length_rule}

Split the script into PARTS of 1-3 sentences (about 5-15 seconds each). Every part has exactly one visual
(ready-made animated scenes; each item appears on screen at the moment its word is SPOKEN, so use words
that the narration actually says):
- "title": headline (+ subtitle). Use for big section changes.
- "versus": left vs right, "works here ✓ / fails there ✗" (e.g. left "Mera laptop", right "Server"). Great hooks.
- "analogy": concept = like (e.g. "Container" = "Tiffin box"), optional places (2-3) it travels through, result line.
- "pack": center thing + 3-6 items that get packed into a box named box (e.g. app + dependencies -> CONTAINER).
- "flow": 2-5 nodes (label 1-2 words) shown left to right, each appearing when it is said.
- "code": code, code_file (e.g. "app.py"), code_notes: one short label per line (null for lines not explained)
  using the narration's words ("base image", "npm install").
- "terminal": 1-4 commands with short realistic output.
- "compare": compare_left vs compare_right with 2-4 rows of short contrasting points.
- "stat": a striking number with stat_value, stat_prefix/suffix, stat_label (only real, well-known numbers).
- "bullets": 2-5 short points (max ~6 words each); use for the recap.
- "keyword": one big concept (keyword + keyword_sub) when nothing else fits.
Give most visuals a short headline ({text}, max ~5 words). Vary visuals; never the same type 3 times in a row.
Open with a "versus" or "stat" hook when it fits. Visual text is short; the narration carries the explanation.

Also write: title, 3 youtube_titles ({text}, curiosity + clarity, under 60 characters, e.g.
{title_eg}), description (2 short paragraphs, then 4-6 hashtags), 12-15 tags
({tag_rule}), thumbnail_text (2-4 punchy words), thumbnail_emoji, and {shorts} shorts: each
a run of consecutive parts (start_part..end_part, 0-based, inclusive) of 20-50 seconds (~150 words per minute)
that works on its own, with a hook (max 6 words, shown on screen), title, description and hashtags
(include #shorts). Set language to "{lang}"."""


def claude_plan(topic: str, cfg: dict, minutes: float | None, notes: str | None, log=print,
                language: str | None = None) -> TechPlan | None:
    from .claude import structured

    tc = cfg["tech"]
    lang = language if language in LANGUAGES else language_of(None, cfg)
    L = LANGUAGES[lang]
    minutes = minutes or tc.get("minutes") or 6
    length_rule = f"Length: about {minutes} minutes when read aloud (~{int(minutes * 150)} words)."
    system = SYSTEM.format(name=cfg["channel"]["name"], style=cfg["channel"]["style"], length_rule=length_rule,
                           shorts=tc.get("shorts", 3), audience=L["audience"], language_rule=L["rule"],
                           analogies=L["analogies"], text=L["text"], title_eg=L["title_eg"],
                           tag_rule=L["tag_rule"], lang=lang)
    user = f"Topic: {topic}" + (f"\n\nMy notes / points to cover:\n{notes}" if notes else "")
    return structured(cfg, system, user, TechPlan, log, "script")


# ---------------------------------------------------------------- script.md
def script_markdown(plan: TechPlan) -> str:
    out = [f"# {plan.title}", "", f"language: {plan.language or 'hinglish'}", "",
           "> **How to record:** read each part naturally, then **pause about 2 seconds** before the next part —",
           "> that pause tells VideoLab where each animation starts. Small slips are fine; if a sentence goes badly,",
           "> just say it again (it's OK) or stop and re-record. Phone Voice Memos or QuickTime both work.",
           "> Drop the audio file in this folder. Optional: put a screen recording named `part5.mp4` here to show",
           "> it instead of the animation for part 5.", ""]
    for i, p in enumerate(plan.parts, 1):
        out += [f"## Part {i}  ·  _{p.visual}_" + (f": {p.headline}" if p.headline else ""), "", p.narration, ""]
    return "\n".join(out)


def parse_script(md: str, cfg: dict) -> TechPlan:
    """No-AI path: a script.md you wrote yourself. `## ` headings start parts; a ``` block becomes a code
    visual, lines starting with `$ ` a terminal, `- ` lines bullets; otherwise the heading becomes a keyword."""
    title_m = re.search(r"^# (.+)$", md, re.M)
    title = title_m.group(1).strip() if title_m else "Tech video"
    parts: list[Part] = []
    for block in re.split(r"^## ", md, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        head = re.sub(r"Part \d+\s*·?\s*(_\w+_:?)?", "", head).strip(" :·_")
        code = re.search(r"```(\w*)\n(.*?)```", body, re.S)
        cmds = re.findall(r"^\$ (.+)$", body, re.M)
        bullets = re.findall(r"^- (.+)$", body, re.M)
        text = re.sub(r"```.*?```", "", body, flags=re.S)
        text = " ".join(l.strip() for l in text.splitlines() if l.strip() and not l.startswith(("$ ", "- ", ">")))
        if not parts:
            parts.append(Part(narration=text, visual="title", headline=head or title))
        elif code:
            parts.append(Part(narration=text, visual="code", headline=head, code=code.group(2).rstrip(),
                              code_lang=code.group(1) or "code"))
        elif cmds:
            parts.append(Part(narration=text, visual="terminal", headline=head, terminal=[TermLine(cmd=c) for c in cmds]))
        elif bullets:
            parts.append(Part(narration=text, visual="bullets", headline=head, bullets=bullets))
        else:
            parts.append(Part(narration=text, visual="keyword", keyword=head or title))
    if not parts:
        raise SystemExit("script.md has no '## ' parts")
    lang_m = re.search(r"^language:\s*(\w+)", md, re.M | re.I)
    return TechPlan(title=title, language=lang_m.group(1).lower() if lang_m else None, youtube_titles=[title], description=title, tags=cfg["channel"].get("tags", []),
                    thumbnail_text=" ".join(title.split()[:3]), thumbnail_emoji="💻", parts=parts, shorts=[])


def idea(topic: str, cfg: dict, minutes: float | None = None, notes: str | None = None, log=print,
         language: str | None = None) -> Path:
    folder = Path(cfg["_root"]) / cfg["paths"]["inbox"] / slug(topic, 50)
    if (folder / "plan.json").exists():
        raise SystemExit(f"{folder} already has a script; delete plan.json there to write a new one")
    log(f"✍  writing a script for: {topic}")
    plan = claude_plan(topic, cfg, minutes, notes, log, language)
    if plan is not None:
        plan.language = language if language in LANGUAGES else language_of(None, cfg)
    if plan is None:
        raise SystemExit("Couldn't write the script with Claude. Set ANTHROPIC_API_KEY, or write "
                         f"{folder / 'script.md'} yourself ('# Title', then '## ' per part) and record that.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    (folder / "script.md").write_text(script_markdown(plan), encoding="utf-8")
    words = sum(len(p.narration.split()) for p in plan.parts)
    log(f"✔ {len(plan.parts)} parts, ~{words / 150:.1f} min to read → {folder / 'script.md'}")
    log("  record it, put the audio file in that folder, then: videolab -p <project> process " + str(folder))
    return folder


# ---------------------------------------------------------------- voice
def _decode(path: Path, filters: str) -> np.ndarray:
    proc = ff.pipe(["-i", path, "-vn", "-af", filters, "-ac", "1", "-ar", SR, "-f", "f32le", "-"])
    data = np.frombuffer(proc.stdout.read(), dtype=np.float32)
    proc.wait()
    return data


def clean_voice(src: Path, out: Path, cfg: dict) -> dict:
    """Denoise + level the voice, shorten pauses. Returns speech intervals and pause candidates (seconds,
    in the cleaned audio) used to place each part's visual."""
    import soundfile as sf

    tc = cfg["tech"]
    a = _decode(src, "highpass=f=80,afftdn=nf=-25,acompressor=threshold=-21dB:ratio=3:attack=5:release=120")
    hop = int(SR * 0.02)
    n = len(a) // hop
    rms = np.sqrt(np.mean(a[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    floor, loud = np.percentile(db, 10), np.percentile(db, 95)
    speech = db > max(floor + 8, loud - 30)
    # close tiny gaps inside words, drop clicks
    def runs(mask):
        edges = np.flatnonzero(np.diff(np.r_[0, mask.astype(np.int8), 0]))
        return list(zip(edges[::2], edges[1::2]))
    for s, e in runs(~speech):
        if e - s < 8 and s > 0:  # < 0.16 s
            speech[s:e] = True
    for s, e in runs(speech):
        if e - s < 4:  # < 0.08 s
            speech[s:e] = False
    segs = runs(speech)
    if not segs:
        raise SystemExit(f"No speech found in {src.name}")
    keep_short = float(tc.get("pause_keep", 0.3))
    keep_long = float(tc.get("part_pause_keep", 0.45))
    long_pause = float(tc.get("part_pause", 1.0))
    pieces, intervals, pauses = [], [], []
    t = 0.0
    fade = int(SR * 0.006)
    for k, (s, e) in enumerate(segs):
        s0, e0 = max(0, s * hop - int(0.06 * SR)), min(len(a), e * hop + int(0.08 * SR))
        if k:
            gap = (s - segs[k - 1][1]) * 0.02
            keep = keep_long if gap >= long_pause else min(gap, keep_short)
            pauses.append((t + keep / 2, gap))
            pieces.append(np.zeros(int(keep * SR), dtype=np.float32))
            t += keep
        chunk = a[s0:e0].copy()
        if len(chunk) > 2 * fade:
            chunk[:fade] *= np.linspace(0, 1, fade)
            chunk[-fade:] *= np.linspace(1, 0, fade)
        pieces.append(chunk)
        intervals.append((t, t + len(chunk) / SR))
        t += len(chunk) / SR
    pieces.append(np.zeros(int(0.4 * SR), dtype=np.float32))
    audio = np.concatenate(pieces)
    sf.write(str(out), audio, SR)
    return {"intervals": intervals, "pauses": pauses, "duration": len(audio) / SR,
            "original": len(a) / SR}


def _speech_before(t: float, intervals: list) -> float:
    return sum(max(0.0, min(e, t) - s) for s, e in intervals if s < t)


def _time_at_speech(x: float, intervals: list) -> float:
    acc = 0.0
    for s, e in intervals:
        if acc + (e - s) >= x:
            return s + (x - acc)
        acc += e - s
    return intervals[-1][1]


def place_parts(plan: TechPlan, voice: dict) -> list[float]:
    """Start time of every part. Choose part boundaries among the pauses so that (a) the amount of speech
    before each boundary matches the script's text proportions and (b) long pauses are preferred
    (the reader pauses ~2 s between parts). Dynamic programming over ordered pauses."""
    iv, pauses = voice["intervals"], voice["pauses"]
    total = _speech_before(voice["duration"], iv)
    lens = np.array([max(1, len(p.narration)) for p in plan.parts], dtype=float)
    expect = np.cumsum(lens)[:-1] / lens.sum()  # expected speech fraction at each boundary
    K, C = len(expect), len(pauses)
    if K == 0:
        return [0.0]
    if C < K:  # not enough pauses: proportional placement
        return [0.0] + [_time_at_speech(f * total, iv) for f in expect]
    frac = np.array([_speech_before(t, iv) / total for t, _ in pauses])
    strength = np.array([min(g, 2.5) for _, g in pauses])
    sigma, beta = 0.035, 1.6
    cost = ((frac[None, :] - expect[:, None]) / sigma) ** 2 - beta * strength[None, :]
    dp = np.full((K, C), np.inf)
    back = np.zeros((K, C), dtype=int)
    dp[0] = cost[0]
    for k in range(1, K):
        best, arg = np.inf, -1
        for j in range(C):
            if j >= 1 and dp[k - 1, j - 1] < best:
                best, arg = dp[k - 1, j - 1], j - 1
            if arg >= 0:
                dp[k, j] = cost[k, j] + best
                back[k, j] = arg
    j = int(np.argmin(dp[K - 1]))
    chosen = [j]
    for k in range(K - 1, 0, -1):
        j = back[k, j]
        chosen.append(j)
    chosen.reverse()
    return [0.0] + [pauses[c][0] for c in chosen]


def _captions(text: str, t0: float, t1: float, iv: list) -> list[dict]:
    """Caption chunks for one part, timed over the speech (not the pauses) between t0 and t1."""
    words = text.split()
    if not words:
        return []
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 5 or len(" ".join(cur)) > 30 or (re.search(r"[.!?,;:]$", w) and len(cur) >= 2):
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        chunks.append(" ".join(cur))
    local = [(max(s, t0), min(e, t1)) for s, e in iv if e > t0 and s < t1]
    if not local:
        return []
    span = sum(e - s for s, e in local)
    total = sum(len(c) for c in chunks)
    out, acc = [], 0.0
    for c in chunks:
        a = _time_at_speech(acc, local)
        acc += span * len(c) / total
        b = _time_at_speech(acc, local)
        out.append({"text": c, "from": int(a * FPS), "to": max(int(a * FPS) + 6, int(b * FPS))})
    return out


def sentence_cues(words: list[dict], max_chars: int = 84, max_frames: int = int(3.5 * FPS), gap: int = int(0.5 * FPS)) -> list[dict]:
    """GTA long-video subtitle cues from synced words (frames): full sentences, <=2 lines, <=3.5 s, split at pauses.
    A sentence that is too long is cut into equal pieces (at a comma when one is close), never leaving a 2-word tail."""
    sents, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if nxt is None or re.search(r"[.!?]$", w["w"]) or nxt["from"] - w["to"] >= gap:
            sents.append(cur); cur = []
    groups = []
    def fits(g): return len(" ".join(x["w"] for x in g)) <= max_chars and g[-1]["to"] - g[0]["from"] <= max_frames
    def split(g):
        if fits(g) or len(g) < 2:
            groups.append(g); return
        mid = len(g) / 2
        cuts = [k for k in range(1, len(g)) if g[k - 1]["w"].endswith((",", ";", ":"))]
        k = min(cuts, key=lambda c: abs(c - mid)) if cuts and min(abs(c - mid) for c in cuts) <= len(g) / 4 else round(mid)
        split(g[:k]); split(g[k:])
    for g in sents:
        split(g)
    # a 1-2 word piece (a mid-sentence pause) joins its neighbour when they still fit
    k = 0
    while k < len(groups):
        g = groups[k]
        if len(g) <= 2 and len(groups) > 1:
            prev_ok = k > 0 and not re.search(r"[.!?]$", groups[k - 1][-1]["w"]) and fits(groups[k - 1] + g)
            next_ok = k + 1 < len(groups) and not re.search(r"[.!?]$", g[-1]["w"]) and fits(g + groups[k + 1])
            if prev_ok:
                groups[k - 1] += g; groups.pop(k); continue
            if next_ok:
                groups[k + 1] = g + groups[k + 1]; groups.pop(k); continue
        k += 1
    cues = []
    for k, c in enumerate(groups):
        nxt = groups[k + 1][0]["from"] if k + 1 < len(groups) else c[-1]["to"] + 12
        cues.append({"text": " ".join(x["w"] for x in c), "from": c[0]["from"], "to": max(c[-1]["to"] + 2, min(nxt, max(c[-1]["to"] + 12, c[0]["from"] + FPS)))})  # >=1 s when the next line allows
    return cues


# ---------------------------------------------------------------- build + render
def _scene(p: Part, start: int, dur: int) -> dict:
    s: dict = {"type": p.visual, "from": start, "duration": dur, "headline": p.headline, "subtitle": p.subtitle}
    v = p.visual
    if v == "code" and p.code:
        s["code"] = {"text": p.code, "lang": p.code_lang or "code", "file": p.code_file,
                     "highlight": p.highlight_lines or []}
    elif v == "terminal" and p.terminal:
        s["terminal"] = {"lines": [t.model_dump() for t in p.terminal]}
    elif v == "diagram" and p.nodes and len(p.nodes) >= 2:
        s["diagram"] = {"nodes": [n.model_dump() for n in p.nodes]}
    elif v == "bullets" and p.bullets:
        s["bullets"] = p.bullets
    elif v == "compare" and p.rows and p.compare_left and p.compare_right:
        s["compare"] = {"left": p.compare_left, "right": p.compare_right, "rows": [r.model_dump() for r in p.rows]}
    elif v == "stat" and p.stat_value is not None and p.stat_label:
        s["stat"] = {"value": p.stat_value, "prefix": p.stat_prefix, "suffix": p.stat_suffix, "label": p.stat_label}
    elif v == "title":
        s["headline"] = p.headline or p.keyword or ""
    else:  # keyword, or any visual missing its data
        s["type"] = "keyword"
        s["keyword"] = {"text": p.keyword or p.headline or "", "sub": p.keyword_sub, "emoji": p.emoji}
    return s


# ---------------------------------------------------------------- deck (ready-made scenes, src/deck/)
DECK_ASSETS = REMOTION / "assets"
_STOP = set("""the and for with you your this that are was not but hai hain aur mein main mai ka ki ke ek se ko pe par
to toh bhi jo kya kar karo karte kehte lo dekho yeh ye wo woh is us iss uss aap apna apni sab bas ab phir""".split())


def _norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def word_times(plan: TechPlan, starts: list[float], voice: dict, vwav: Path | None, work: Path, log=print) -> list[dict]:
    """Every word of the script with its time in the cleaned voice: spread over each part's speech by length,
    then pinned to the audio by forced alignment (align.py) when there is a recording. Cached."""
    import hashlib

    texts = [p.narration for p in plan.parts]
    key = hashlib.sha1(json.dumps([texts, starts, vwav.stat().st_size if vwav and vwav.exists() else 0]).encode()).hexdigest()[:16]
    cache = work / "words.json"
    if cache.exists():
        try:
            c = json.loads(cache.read_text())
            if c.get("key") == key:
                return c["words"]
        except ValueError:
            pass
    iv, words = voice["intervals"], []
    for i, p in enumerate(plan.parts):
        t0, t1 = starts[i], starts[i + 1] if i + 1 < len(starts) else voice["duration"]
        local = [(max(a, t0), min(b, t1)) for a, b in iv if b > t0 and a < t1]
        ws = p.narration.split()
        if not ws or not local:
            continue
        span = sum(b - a for a, b in local)
        total = sum(len(w) + 1 for w in ws)
        acc = 0.0
        for w in ws:
            a = _time_at_speech(acc, local)
            acc += span * (len(w) + 1) / total
            words.append({"word": w, "start": round(a, 3), "end": round(_time_at_speech(acc, local), 3), "part": i})
    if vwav and vwav.exists() and words:
        try:
            from .align import align_words
            proc = ff.pipe(["-i", vwav, "-ac", "1", "-ar", 16000, "-f", "f32le", "-"])
            a16 = np.frombuffer(proc.stdout.read(), dtype=np.float32)
            proc.wait()
            words = align_words(a16, words, log)
        except Exception as e:  # alignment is a bonus; the spread times still work
            log(f"  ! word alignment skipped: {e}")
    cache.write_text(json.dumps({"key": key, "words": words}))
    return words


def cached_voice(audio: Path, vwav: Path, cfg: dict, work: Path) -> dict:
    """clean_voice() once per recording (the Studio rebuilds the preview after every edit)."""
    st = audio.stat()
    key = f"{audio.name}:{st.st_size}:{int(st.st_mtime)}:{cfg['tech'].get('pause_keep')}:{cfg['tech'].get('part_pause')}"
    f = work / "voice.json"
    if vwav.exists() and f.exists():
        try:
            c = json.loads(f.read_text())
            if c.get("key") == key:
                return c["voice"]
        except ValueError:
            pass
    voice = clean_voice(audio, vwav, cfg)
    f.write_text(json.dumps({"key": key, "voice": voice}))
    return voice


def blank_plan(title: str) -> TechPlan:
    """A new video in the Studio before any script exists: one title part to start from."""
    return TechPlan(title=title, youtube_titles=[title], description="", tags=[], thumbnail_text=title,
                    thumbnail_emoji="💻", parts=[Part(narration="", visual="title", headline=title)], shorts=[],
                    look=Look())


def scene_items(p: Part) -> list[str]:
    """The things a scene shows one after another (same order as src/deck/layouts.tsx reads `at`)."""
    v = p.visual
    if v == "screen":
        return [p.headline or ""]
    if v == "title":
        return [p.headline or "", p.subtitle or ""]
    if v == "versus":
        return [p.left or "", p.right or ""]
    if v == "analogy":
        return [p.like or p.concept or "", *(p.places or [])[:3], p.result or ""]
    if v == "pack":
        return [p.center or "", *(p.items or [])[:8], p.box or ""]
    if v in ("flow", "diagram"):
        return [n.label for n in (p.nodes or [])[:5]]
    if v == "code":
        lines = (p.code or "").splitlines()[:10]
        notes = (p.code_notes or []) + [None] * len(lines)
        return [notes[i] or "" for i in range(len(lines))]
    if v == "terminal":
        return [" ".join(t.cmd.split()[1:]) for t in (p.terminal or [])[:5]]
    if v == "compare":
        return [p.compare_left or "", p.compare_right or "", *[r.left + " " + r.right for r in (p.rows or [])[:4]]]
    if v == "stat":
        return [p.stat_label or ""]
    if v == "bullets":
        return list((p.bullets or [])[:5])
    return [p.keyword or p.headline or "", p.keyword_sub or ""]


def item_frames(items: list[str], words: list[dict], a: int, dur: int) -> list[int]:
    """Frame (relative to the scene) where each item appears: when its word is spoken; items whose words
    aren't said are spaced between their neighbours."""
    found: list[int | None] = []
    cur = 0
    for it in items:
        toks = [t for t in (_norm(x) for x in re.split(r"[\s/._:-]+", it)) if len(t) >= 3 and t not in _STOP]
        hit = None
        for j in range(cur, len(words)):
            wn = _norm(words[j]["word"])
            if any(wn == t or (len(t) >= 4 and len(wn) >= 4 and (wn.startswith(t) or t.startswith(wn))) for t in toks):
                hit = j
                break
        if hit is None:
            found.append(None)
        else:
            found.append(max(2, int(words[hit]["start"] * FPS) - a - 2))
            cur = hit + 1
    n = len(found)
    lo, hi = 8, max(10, int(dur * 0.75))
    known = [i for i, x in enumerate(found) if x is not None]
    out = []
    for i, x in enumerate(found):
        if x is not None:
            out.append(x)
            continue
        prev = max((k for k in known if k < i), default=None)
        nxt = min((k for k in known if k > i), default=None)
        pa, pi = (found[prev], prev) if prev is not None else (lo, -1)
        nb, ni = (found[nxt], nxt) if nxt is not None else (hi, n)
        out.append(int(pa + (nb - pa) * (i - pi) / max(1, ni - pi)))
    # keep the order; never earlier than the previous item
    for i in range(1, n):
        out[i] = max(out[i], out[i - 1] + 4)
    return out


def deck_scene(p: Part, a: int, dur: int, words: list[dict]) -> dict:
    v = "flow" if p.visual == "diagram" else p.visual
    s: dict = {"kind": v, "from": a, "duration": dur, "style": p.style, "headline": p.headline, "subtitle": p.subtitle}
    if v == "code":
        s["code"] = {"lines": (p.code or "").splitlines()[:10], "file": p.code_file, "notes": p.code_notes or []}
    elif v == "terminal":
        s["terminal"] = [t.model_dump() for t in (p.terminal or [])]
    elif v == "flow":
        s["nodes"] = [{"label": n.label, "sub": None} for n in (p.nodes or [])]
    elif v == "compare" and p.rows:
        s["compare"] = {"left": p.compare_left or "", "right": p.compare_right or "", "rows": [r.model_dump() for r in p.rows]}
    elif v == "stat" and p.stat_value is not None:
        s["stat"] = {"value": p.stat_value, "prefix": p.stat_prefix, "suffix": p.stat_suffix, "label": p.stat_label or ""}
    elif v == "bullets":
        s["bullets"] = p.bullets or []
    elif v == "screen":
        s["screen"] = None  # filled by build_deck (needs the video folder)
    elif v in ("versus", "analogy", "pack"):
        s.update(left=p.left, right=p.right, concept=p.concept, like=p.like, places=p.places, result=p.result,
                 center=p.center, items=p.items, box=p.box)
    elif v != "title":
        s["kind"] = "keyword"
        s["keyword"] = {"text": p.keyword or p.headline or "", "sub": p.keyword_sub}
    s["at"] = item_frames(scene_items(p), words, a, dur)
    return s


def screen_clip(p: Part, folder: Path, public: Path, part_s: float, log=print, i: int = 0) -> dict | None:
    """Your screen video for a "screen" part: trimmed, always at normal speed. The part lasts the whole video
    (build_deck pauses the voice when you talk less); if you talk longer, it holds its last frame."""
    f = folder / p.screen if p.screen else None
    if not f or not f.is_file():
        return {"src": None, "bg": p.screen_bg}
    dur = ff.probe(f).duration
    t0 = max(0.0, min(p.screen_in or 0.0, dur - 0.5))
    t1 = min(dur, p.screen_out) if p.screen_out and p.screen_out > t0 else dur
    length = max(0.5, t1 - t0)
    rate = 1.0
    if length > part_s + 0.5:
        log(f"    part {i + 1}: screen video {length:.0f}s, you talk {part_s:.0f}s: the voice waits while it plays")
    info = ff.probe(f)
    sound = bool(p.screen_sound and info.has_audio)
    return {"src": _publish(f, public), "start": t0, "len": length, "rate": rate, "bg": p.screen_bg,
            "w": info.width, "h": info.height, "volume": float(p.screen_volume) if sound else 0.0}


def add_chapters(plan: TechPlan, scenes: list[dict]) -> None:
    """A part with a chapter title starts a chapter; following parts belong to it (top-right part card)."""
    starts = [i for i, p in enumerate(plan.parts) if (p.chapter or "").strip()]
    for n, i in enumerate(starts):
        j = starts[n + 1] if n + 1 < len(starts) else len(scenes)
        ch = {"n": n + 1, "of": len(starts), "title": plan.parts[i].chapter.strip(),
              "from": scenes[i]["from"], "to": scenes[j - 1]["from"] + scenes[j - 1]["duration"]}
        for k in range(i, j):
            scenes[k]["chapter"] = ch


def _deck_assets(public: Path) -> None:
    for f in [*(DECK_ASSETS / "sfx").glob("*.wav"), *(DECK_ASSETS / "fonts").glob("*.*")]:  # fonts = website fonts (Look > Font)
        dst = public / f.parent.name / f.name
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, dst)


def look_of(plan: TechPlan, cfg: dict) -> Look:
    tc = cfg["tech"]
    lk = plan.look or Look(style=tc.get("style", "neon"), captions=bool(tc.get("captions", True)))
    if lk.font not in FONTS:  # a removed font (or none) -> the default
        lk = lk.model_copy(update={"font": "montserrat"})
    return lk  # colours left empty = each style's own palette (the Studio's colour pickers override them)


def build_deck(plan: TechPlan, folder: Path, audio: Path | None, cfg: dict, work: Path, log=print,
               style: str | None = None) -> dict:
    """Props for the Deck composition (src/deck): scenes from the scene library, every item timed to its word."""
    public = work / "public"
    public.mkdir(parents=True, exist_ok=True)
    vwav = public / "voice.wav"
    if audio:
        voice = cached_voice(audio, vwav, cfg, work)
        log(f"  voice: {voice['original']:.0f}s recorded → {voice['duration']:.0f}s after removing pauses")
        starts = place_parts(plan, voice)
    else:
        voice = _silent_timing(plan)
        starts = [iv[0] for iv in voice["intervals"]]
        log(f"  no recording yet: timing estimated from the script ({voice['duration']:.0f}s)")
    words = word_times(plan, starts, voice, vwav if audio else None, work, log)
    total = int(np.ceil(voice["duration"] * FPS)) + int(0.6 * FPS)
    clips = {int(m.group(1)): f for f in folder.iterdir() if (m := CLIP_RE.match(f.name))}
    look = look_of(plan, cfg)
    scenes, captions = [], []
    for i, p in enumerate(plan.parts):
        a = max(0, int((starts[i] - (0.12 if i else 0)) * FPS))
        b = int((starts[i + 1] - 0.12) * FPS) if i + 1 < len(plan.parts) else total
        sc = deck_scene(p, a, max(1, b - a), [w for w in words if w.get("part") == i])
        if p.visual == "screen":
            sc["screen"] = screen_clip(p, folder, public, (b - a) / FPS, log, i)
        elif i + 1 in clips:
            info = ff.probe(clips[i + 1])
            rate = float(np.clip(info.duration / max(0.5, (b - a) / FPS), 0.5, 2.0))
            sc.update({"kind": "clip", "clip": {"src": _publish(clips[i + 1], public), "rate": rate}})
            log(f"    part {i + 1}: using {clips[i + 1].name}")
        scenes.append(sc)
        t1 = starts[i + 1] if i + 1 < len(plan.parts) else voice["duration"]
        captions += _captions(p.narration, starts[i], t1, voice["intervals"])
    # screen parts last their whole video: where you talk less, a pause goes into the voice and later parts move
    breaks = []  # (frame where the pause goes, extra frames)
    for i, sc in enumerate(scenes):
        scr = sc.get("screen") if sc["kind"] == "screen" else None
        if scr and scr.get("src"):
            extra = int(np.ceil(scr["len"] * FPS)) + int(0.4 * FPS) - sc["duration"]
            if extra > 0:
                # pause just before the next part's first word (words can start a few frames before the part does)
                nxt = [int(w["start"] * FPS) for w in words if w.get("part", -1) > i]
                at = min([sc["from"] + sc["duration"], *([min(nxt) - 3] if nxt else [])])
                breaks.append((max(sc["from"] + 1, at), extra))
                sc["duration"] += extra
    sh = lambda x: x + sum(e for at, e in breaks if x >= at)
    for sc in scenes:
        sc["from"] = sh(sc["from"]) if sc["from"] > 0 else 0
    edges = [0, *[at for at, _ in breaks], total]
    voice_cuts = [[sh(x0), x0, x1] for x0, x1 in zip(edges, edges[1:]) if x1 > x0]  # [video frame, voice from, voice to]
    total += sum(e for _, e in breaks)
    captions = [{**c, "from": sh(c["from"]), "to": sh(c["to"])} for c in captions]
    # music gets quieter while a screen video plays its own sound (like it does under your voice)
    screen_sound = [[sc["from"], sc["from"] + int(np.ceil(sc["screen"]["len"] * FPS))] for sc in scenes
                    if sc["kind"] == "screen" and (sc.get("screen") or {}).get("volume")]
    add_chapters(plan, scenes)
    _deck_assets(public)
    track = music.pick(cfg, plan.title)
    src = _publish(track[0], public) if track else None
    if not src and (DECK_ASSETS / "music" / "placeholder.m4a").exists():
        src = _publish(DECK_ASSETS / "music" / "placeholder.m4a", public)
        log("  ! no music in the project's music folder — using the placeholder pad (add YouTube Audio Library tracks)")
    dw = [{"w": w["word"], "from": sh(int(w["start"] * FPS)), "to": sh(max(int(w["start"] * FPS) + 3, int(w["end"] * FPS)))} for w in words]
    cues = sentence_cues(dw)  # long video: GTA boxed sentences; Shorts: GTA yellow word-by-word (from "words")
    return {"title": plan.title, "style": style or look.style, "durationInFrames": total, "scenes": scenes,
            "words": dw, "cues": cues,
            "voice": "voice.wav" if audio else None, "voiceCuts": voice_cuts,
            "speaking": [[sh(int(s * FPS)), sh(int(e * FPS))] for s, e in voice["intervals"]] + screen_sound,
            "music": {"src": src, "volume": look.music_volume} if src else None,
            "sfx": look.sfx, "sfxVolume": look.sfx_volume, "showCaptions": look.captions,
            "handle": cfg["channel"].get("handle") if cfg["channel"].get("handle") not in (None, "", "@yourchannel") else None,
            "vertical": False, "hook": None, "offset": 0,
            "colors": {"a": look.accent, "b": look.accent2, "c": look.accent3}, "font": look.font, "partCard": look.part_card,
            "_captions": cues or captions}


def thumb_props(plan: TechPlan, props: dict | None, look: Look) -> dict:
    """Props for the DeckThumb still: the Studio's choices, gaps filled from the video itself."""
    t = plan.thumb or Thumb()
    title = (t.title or plan.thumbnail_text or plan.title).replace("|", " ").strip()
    mins = max(1, round((props or {}).get("durationInFrames", 0) / FPS / 60)) if props else None
    # the time promise ("Explained in 7 Mins!") from the real length; none if the title already says a time
    auto_badge = "" if re.search(r"\d+\s*(min|minute|sec)", title, re.I) else (
        f"Explained in {mins} Min{'s' if mins != 1 else ''}!" if mins else "")
    flow = next((p for p in plan.parts if p.visual in ("flow", "diagram") and p.nodes), None)
    vs = next((p for p in plan.parts if p.visual == "versus" and (p.left or p.right)), None)
    return {"template": t.template, "title": title, "highlight": t.highlight if t.highlight is not None else (title.split() or [""])[0],
            "badge": t.badge if t.badge is not None else auto_badge,
            "nodes": t.nodes or ([n.label for n in flow.nodes][:4] if flow else None),
            "left": t.left or (vs.left if vs else None), "right": t.right or (vs.right if vs else None),
            "logos": t.logos, "bg": t.bg or "auto",
            "colors": {"a": look.accent, "b": look.accent2, "c": look.accent3}, "font": look.font}


def deck_short(props: dict, sh: TechShort, work: Path) -> dict:
    """Parts start..end of a Deck video as a vertical Short with its own slice of the voice."""
    sc = props["scenes"]
    a = sc[sh.start_part]["from"]
    b = sc[sh.end_part]["from"] + sc[sh.end_part]["duration"]
    keep = lambda x: a <= x < b
    cuts = []  # the voice pieces that fall inside a..b (voice.wav stays whole; the Deck plays pieces)
    for v, s0, s1 in props.get("voiceCuts") or [[0, 0, props["durationInFrames"]]]:
        lo, hi = max(v, a), min(v + (s1 - s0), b)
        if hi > lo:
            cuts.append([lo - a, s0 + (lo - v), s0 + (hi - v)])
    return {**props, "vertical": True, "showCaptions": True, "hook": sh.hook, "voiceCuts": cuts,
            "offset": a, "durationInFrames": b - a + int(0.5 * FPS),
            "scenes": [{**s, "from": s["from"] - a} for s in sc[sh.start_part: sh.end_part + 1]],
            "words": [{**w, "from": w["from"] - a, "to": w["to"] - a} for w in props["words"] if keep(w["from"])],
            "speaking": [[x - a, y - a] for x, y in props["speaking"] if keep(x)]}


def find_audio(folder: Path) -> Path | None:
    files = sorted(f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXT)
    named = [f for f in files if f.stem.lower().startswith(("voice", "audio", "recording"))]
    return (named or files or [None])[0]


# ---------------------------------------------------------------- custom animations
# A video folder may hold `animation.tsx`: a hand-written Remotion component (built on src/tech/kit.tsx) that
# replaces the template slides. It is symlinked into src/tech/custom/ and listed in a generated index.ts so the
# Tech composition can pick it by key "<project>/<video folder>". The source of truth stays in the inbox folder.
CUSTOM_DIR = REMOTION / "src" / "tech" / "custom"


def custom_key(cfg: dict, folder: Path) -> str:
    return f"{Path(cfg['_root']).name}/{folder.name}"


def studio_id(project: str, video: str) -> str:
    """Remotion composition id of a video's studio.tsx (letters, digits, '-')."""
    return re.sub(r"-+", "-", re.sub(r"[^A-Za-z0-9-]", "-", f"{project}-{video}")).strip("-")


STYLE_KEYS = ("accent", "accent2", "handle", "showCaptions", "text")

STUDIO_TSX = """// Studio settings for this video (VideoLab tech). Change them in VideoLab > Studio > Props and press Save:
// Remotion writes the new values into defaultProps below, and VideoLab's render uses them.
// The timing (your voice, captions, part starts) comes from VideoLab, not from this file.
import React from 'react';
import {{Composition}} from 'remotion';
import {{TechStudio, calcTech, techStyleSchema}} from '../studio-kit';
import type {{TechStyle}} from '../studio-kit';

// This video's own layer: what you add in the Studio (Add solid, Add text, …) is inserted below the
// animation line and drawn on top of it, in the preview AND in the final render.
const Video: React.FC<TechStyle> = (props) => {{
  return (
    <>
      <TechStudio {{...props}} />
    </>
  );
}};

export const Studio: React.FC = () => (
  <Composition
    id="{id}"
    component={{Video}}
    schema={{techStyleSchema}}
    calculateMetadata={{calcTech}}
    fps={{30}}
    width={{1920}}
    height={{1080}}
    durationInFrames={{300}}
    defaultProps={{{props}}}
  />
);
"""


def _text_defaults(anim: Path) -> dict:
    """`export const TEXT = {...};` in animation.tsx (JSON-style object) = the editable on-screen texts."""
    m = re.search(r"export const TEXT\s*=\s*(\{.*?\});", anim.read_text(), re.S)
    if not m:
        return {}
    try:
        return json.loads(re.sub(r",\s*}", "}", m.group(1)))
    except ValueError:
        return {}


def ensure_studio(project: str, folder: Path, cfg: dict) -> Path:
    """Create the video's studio.tsx once (afterwards it belongs to the Studio / you)."""
    f = folder / "studio.tsx"
    if not f.exists():
        tc = cfg["tech"]
        props = {"animation": f"{project}/{folder.name}", "accent": tc["accent"], "accent2": tc["accent2"],
                 "handle": cfg["channel"].get("handle") or "", "showCaptions": bool(tc.get("captions", True)),
                 "text": _text_defaults(folder / "animation.tsx")}
        f.write_text(STUDIO_TSX.format(id=studio_id(project, folder.name), props=json.dumps(props, indent=2,
                                       ensure_ascii=False).replace("\n", "\n    ")))
    return f


def sync_custom() -> dict[str, str]:
    """Link every tech project's inbox/*/animation.tsx into the Remotion source; drop stale links."""
    from . import projects
    from .config import load_config

    want: dict[str, tuple[str, Path]] = {}
    for name in projects.list_projects():
        root = projects.PROJECTS / name
        try:
            c = load_config(root / "config.yaml")
        except Exception:
            continue
        if str(c["source"].get("type")) != "tech":
            continue
        for f in sorted((root / c["paths"]["inbox"]).glob("*/animation.tsx")):
            ident = "A_" + re.sub(r"\W", "_", f"{name}__{f.parent.name}")
            want[ident] = (f"{name}/{f.parent.name}", f.resolve())
            want[ident + "_studio"] = ("", ensure_studio(name, f.parent, c).resolve())
    CUSTOM_DIR.mkdir(parents=True, exist_ok=True)
    for link in CUSTOM_DIR.glob("*.tsx"):
        if link.stem not in want or not link.exists() or link.resolve() != want[link.stem][1]:
            link.unlink()
    for ident, (_, target) in want.items():
        link = CUSTOM_DIR / f"{ident}.tsx"
        if not link.is_symlink():
            link.symlink_to(target)
    index = ["// generated by videolab/tech.py sync_custom() - do not edit",
             "import type {FC} from 'react';", "import type {TechProps} from '../types';"]
    anims = {i: k for i, (k, _) in want.items() if k}
    studios = [i for i, (k, _) in want.items() if not k]
    index += [f"import {i} from './{i}';" for i in anims]
    index += [f"import {{Studio as {i}}} from './{i}';" for i in studios]
    index += ["", "export const CUSTOM: Record<string, FC<TechProps>> = {"]
    index += [f"  '{k}': {i}," for i, k in anims.items()] + ["};", ""]
    index += ["/** one <Composition> per video (its studio.tsx); rendered in Root.tsx */",
              f"export const STUDIOS: FC[] = [{', '.join(studios)}];", ""]
    text = "\n".join(index)
    f = CUSTOM_DIR / "index.ts"
    if not f.exists() or f.read_text() != text:
        f.write_text(text)
    return {k: i for i, (k, _) in want.items() if k}


def _silent_timing(plan: TechPlan) -> dict:
    """No recording yet: time each part from its word count (~150 wpm) so the animation can be previewed."""
    t, intervals, pauses = 0.0, [], []
    for i, p in enumerate(plan.parts):
        d = max(2.0, len(p.narration.split()) / 2.5)
        if i:
            pauses.append((t + 0.225, 2.0))
            t += 0.45
        intervals.append((t, t + d))
        t += d
    return {"intervals": intervals, "pauses": pauses, "duration": t + 0.4, "original": t + 0.4}


def build(plan: TechPlan, folder: Path, audio: Path | None, cfg: dict, work: Path, log=print) -> dict:
    public = work / "public"
    public.mkdir(parents=True, exist_ok=True)
    tc = cfg["tech"]
    vwav = public / "voice.wav"
    if audio:
        voice = clean_voice(audio, vwav, cfg)
        log(f"  voice: {voice['original']:.0f}s recorded → {voice['duration']:.0f}s after removing pauses")
        starts = place_parts(plan, voice)
    else:  # preview before recording: timing from the script, no sound
        voice = _silent_timing(plan)
        starts = [iv[0] for iv in voice["intervals"]]
        log(f"  no recording yet: timing estimated from the script ({voice['duration']:.0f}s)")
    total = int(np.ceil(voice["duration"] * FPS)) + int(0.6 * FPS)
    clips = {int(m.group(1)): f for f in folder.iterdir() if (m := CLIP_RE.match(f.name))}
    scenes, captions = [], []
    for i, p in enumerate(plan.parts):
        a = max(0, int((starts[i] - (0.12 if i else 0)) * FPS))
        b = int((starts[i + 1] - 0.12) * FPS) if i + 1 < len(plan.parts) else total
        sc = _scene(p, a, max(1, b - a))
        if i + 1 in clips:  # your screen recording replaces this part's animation
            info = ff.probe(clips[i + 1])
            rate = float(np.clip(info.duration / max(0.5, (b - a) / FPS), 0.5, 2.0))
            sc.update({"type": "clip", "clip": {"src": _publish(clips[i + 1], public), "rate": rate}})
            log(f"    part {i + 1}: using {clips[i + 1].name}")
        scenes.append(sc)
        t1 = starts[i + 1] if i + 1 < len(plan.parts) else voice["duration"]
        captions += _captions(p.narration, starts[i], t1, voice["intervals"])
    track = music.pick(cfg, plan.title)
    mus = None
    if track:
        mus = {"src": _publish(track[0], public), "volume": float(cfg["music"].get("volume", 0.18)),
               "duck": float(cfg["music"].get("duck", 0.05))}
    else:
        log("  ! no music in the project's music folder — voice only")
    anim = custom_key(cfg, folder) if (folder / "animation.tsx").exists() else None
    if anim:
        log(f"  custom animation: {folder.name}/animation.tsx")
    return {"title": plan.title, "accent": tc["accent"], "accent2": tc["accent2"], "durationInFrames": total,
            "animation": anim, "partStarts": [sc["from"] for sc in scenes], "offset": 0,
            "language": language_of(plan, cfg),
            "scenes": scenes, "voice": "voice.wav" if audio else None,
            "speaking": [[int(s * FPS), int(e * FPS)] for s, e in voice["intervals"]],
            "music": mus, "captions": captions, "showCaptions": bool(tc.get("captions", True)),
            "handle": cfg["channel"].get("handle"), "vertical": False, "hook": None}


def short_props(props: dict, sh: TechShort, work: Path) -> dict:
    """Parts start..end as a vertical video with its own slice of the voice; the hook shows on top."""
    sc = props["scenes"]
    a = sc[sh.start_part]["from"]
    b = sc[sh.end_part]["from"] + sc[sh.end_part]["duration"]
    name = f"voice_s{sh.start_part}_{sh.end_part}.wav"
    ff.run(["-y", "-i", work / "public" / "voice.wav", "-ss", f"{a / FPS:.3f}", "-to", f"{b / FPS:.3f}",
            "-af", "afade=t=out:st=%.3f:d=0.15" % max(0, (b - a) / FPS - 0.15), work / "public" / name])
    shift = lambda x: x - a
    keep = lambda x: a <= x < b
    return {**props, "vertical": True, "showCaptions": True, "hook": sh.hook, "voice": name, "offset": a,
            "durationInFrames": b - a + int(0.5 * FPS),
            "scenes": [{**s, "from": shift(s["from"])} for s in sc[sh.start_part: sh.end_part + 1]],
            "captions": [{**c, "from": shift(c["from"]), "to": shift(c["to"])} for c in props["captions"] if keep(c["from"])],
            "speaking": [[shift(x), shift(y)] for x, y in props["speaking"] if keep(x)]}


def make_tech(src: Path, cfg: dict, *, use_ai: bool = True, fresh: bool = False, only: set[str] | None = None,
              log=print, style: str | None = None, name_suffix: str = "") -> Path:
    t0 = time.time()
    folder = src if src.is_dir() else src.parent
    audio = src if src.is_file() and src.suffix.lower() in AUDIO_EXT else find_audio(folder)
    if not audio:
        raise SystemExit(f"No voice recording in {folder} (expected .m4a / .mp3 / .wav …)")
    if (folder / "plan.json").exists():
        plan = TechPlan.model_validate_json((folder / "plan.json").read_text())
    elif (folder / "script.md").exists():
        plan = parse_script((folder / "script.md").read_text(), cfg)
    else:
        raise SystemExit(f"No plan.json or script.md in {folder}. Start with: videolab -p <project> idea \"topic\"")
    out = Path(cfg["_root"]) / cfg["paths"]["output"] / folder.name
    work = out / ".work"
    work.mkdir(parents=True, exist_ok=True)
    only = only or {"edit", "thumbnails", "shorts"}
    log(f"▶ {plan.title}  ({len(plan.parts)} parts, {language_of(plan, cfg)}, voice: {audio.name})")
    sync_custom()
    deck = not (folder / "animation.tsx").exists()  # ready-made scenes (src/deck) unless a hand-written animation
    props = build_deck(plan, folder, audio, cfg, work, log, style) if deck else build(plan, folder, audio, cfg, work, log)
    comp = "Deck" if deck else "Tech"
    if not deck:
        shutil.copy(folder / "animation.tsx", out / "animation.tsx")
        shutil.copy(folder / "studio.tsx", out / "studio.tsx")
        comp = studio_id(Path(cfg["_root"]).name, folder.name)  # settings saved in studio.tsx win
        props = {k: v for k, v in props.items() if k not in STYLE_KEYS}
    shutil.copy(folder / "plan.json", out / "plan.json") if (folder / "plan.json").exists() else None
    name = slug(plan.title, 50) + name_suffix
    is4k = str(cfg["tech"].get("resolution", "1080")).lower() == "4k"
    if "edit" in only:
        yt = out / "youtube"
        yt.mkdir(exist_ok=True)
        log(f"  rendering {props['durationInFrames'] / FPS / 60:.1f} min video…")
        render_video(props, yt / f"{name}.mp4", work, cfg, "long", log, comp=comp, scale4k=is4k)
        from .story import _srt
        (yt / f"{name}.srt").write_text(_srt(props.get("_captions") or props["captions"]), encoding="utf-8")
        chapters = [(props["scenes"][i]["from"] / FPS, p.headline) for i, p in enumerate(plan.parts)
                    if p.visual == "title" and p.headline]
        chapters = [c for k, c in enumerate(chapters) if k == 0 or c[0] - chapters[k - 1][0] >= 10]
        ch = "\n".join(f"{int(t // 60)}:{int(t % 60):02d} {h}" for t, h in chapters) if len(chapters) >= 3 else ""
        (yt / "metadata.txt").write_text(
            "TITLE OPTIONS\n" + "\n".join(f"- {t}" for t in plan.youtube_titles) + "\n\nDESCRIPTION\n" +
            plan.description + (f"\n\nCHAPTERS\n{ch}" if ch else "") + "\n\nTAGS\n" + ", ".join(plan.tags) + "\n",
            encoding="utf-8")
    if "thumbnails" in only:
        log("  making the thumbnail…")
        tp = work / "thumb.props.json"
    if "thumbnails" in only and deck:  # Studio > Thumbnail templates (src/deck/thumbs.tsx)
        tp.write_text(json.dumps(thumb_props(plan, props, look_of(plan, cfg)), ensure_ascii=False))
        remotion(["still", "src/index.ts", "DeckThumb", str(out / "thumbnail.jpg"), f"--props={tp}",
                  f"--public-dir={work / 'public'}", "--image-format=jpeg", "--jpeg-quality=92"])
    elif "thumbnails" in only:
        tp.write_text(json.dumps({"text": plan.thumbnail_text, "emoji": plan.thumbnail_emoji,
                                  "accent": cfg["tech"]["accent"], "accent2": cfg["tech"]["accent2"],
                                  "tag": cfg["tech"].get("thumbnail_tag") if language_of(plan, cfg) == "hinglish" else None}, ensure_ascii=False))
        remotion(["still", "src/index.ts", "TechThumb", str(out / "thumbnail.jpg"), f"--props={tp}",
                  f"--public-dir={work / 'public'}", "--image-format=jpeg", "--jpeg-quality=92"])
    if "shorts" in only and plan.shorts:
        sd = out / "shorts"
        sd.mkdir(exist_ok=True)
        lines = []
        n = len(plan.parts)
        for k, sh in enumerate([s for s in plan.shorts if 0 <= s.start_part <= s.end_part < n], 1):
            log(f"  short {k}: parts {sh.start_part + 1}-{sh.end_part + 1} “{sh.hook}”")
            f = sd / f"{k:02d}_{slug(sh.title, 40)}.mp4"
            sp = deck_short(props, sh, work) if deck else short_props(props, sh, work)
            render_video(sp, f, work, cfg, f"short{k}", log, comp=comp, scale4k=False)
            lines.append(f"{f.name}\nTITLE: {sh.title}\n{sh.description}\n{' '.join(sh.hashtags)}\n")
        (sd / "posting.txt").write_text("\n".join(lines), encoding="utf-8")
    log(f"✔ done in {time.time() - t0:.0f}s → {out}")
    return out


def preview(src: Path, cfg: dict, *, block: bool = True, port: int = 3123, log=print):
    """Open Remotion Studio on this video's animation with the real voice timing (or script timing if not
    recorded yet). Edit animation.tsx and the studio reloads. Returns the Popen when block=False."""
    import subprocess

    from .story import _node_env, NODE_BIN

    folder = src if src.is_dir() else src.parent
    if (folder / "plan.json").exists():
        plan = TechPlan.model_validate_json((folder / "plan.json").read_text())
    elif (folder / "script.md").exists():
        plan = parse_script((folder / "script.md").read_text(), cfg)
    else:
        raise SystemExit(f"No plan.json or script.md in {folder}")
    work = Path(cfg["_root"]) / cfg["paths"]["output"] / folder.name / ".work"
    work.mkdir(parents=True, exist_ok=True)
    sync_custom()
    props = build(plan, folder, find_audio(folder), cfg, work, log)
    (work / "public" / "timing.json").write_text(json.dumps(
        {k: v for k, v in props.items() if k not in STYLE_KEYS or k == "showCaptions"}, ensure_ascii=False))
    comp = studio_id(Path(cfg["_root"]).name, folder.name) if (folder / "animation.tsx").exists() else "Tech"
    url = f"http://localhost:{port}/{comp}"
    log(f"  studio: {url}   (edit {folder / 'animation.tsx'}; Ctrl-C to stop)")
    cmd = [str(NODE_BIN / "npx"), "remotion", "studio", "src/index.ts",
           f"--public-dir={work / 'public'}", f"--port={port}", "--no-open"]
    proc = subprocess.Popen(cmd, cwd=REMOTION, env=_node_env())
    if block:
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
    return proc
