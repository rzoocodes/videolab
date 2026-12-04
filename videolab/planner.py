"""Build the edit plan: cuts, Shorts clips, titles, description, chapters, thumbnail text.

Uses Claude when available, otherwise local heuristics. The plan is saved as plan.json so you
can hand-edit it and re-run `videolab process` to re-render with your changes.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field


# ---------------------------------------------------------------- plan schema

class Cut(BaseModel):
    start: float
    end: float
    reason: str


class Chapter(BaseModel):
    start: float = Field(description="seconds in the ORIGINAL video")
    title: str


class ShortClip(BaseModel):
    start: float = Field(description="seconds in the original video")
    end: float
    hook: str = Field(description="2-6 word on-screen hook, ALL CAPS, e.g. 'HE DIDN'T SEE THIS COMING'")
    title: str = Field(description="Shorts/Reels title under 50 chars: hook first, include the game name, ends with #GTA6")
    description: str
    hashtags: list[str]
    reason: str
    hero_time: float | None = Field(default=None, description=(
        "second (ORIGINAL video) of the moment this Short's hook is about; its cover is taken from here"))
    hero_xy: list[float] | None = Field(default=None, description="optional [x, y] 0-1 position of the subject in that frame")
    hero_small: bool = Field(default=False, description="subject is small/far away: zoom + circle + arrow on the cover")


class ThumbMoment(BaseModel):
    time: float = Field(description="second (ORIGINAL video) of this thumbnail option's moment")
    xy: list[float] | None = Field(default=None, description="optional [x, y] 0-1 position of the subject")
    small: bool = False


class Plan(BaseModel):
    titles: list[str] = Field(description=(
        "5 YouTube title options, best first: just the HOOK part, 25-55 chars, e.g. 'Mandy Breaks Her Sink Just to "
        "See Jason', optionally ' | Tag' with 2-3 search words, e.g. 'Jason First Meet With Lucia | First Date' — the "
        "channel format (' GTA 6 #GTA6') is added. The hook is what people SEARCH for, words that matter first "
        "(only ~55 chars show on phones); for a guide start with the search phrase ('Where to Find…', 'How to Get…'); "
        "added "
        "automatically, so no game name prefix and no hashtags. Names + what happens first; one honest "
        "curiosity/emotion hook the video delivers; Title Case; complements the thumbnail text"))
    description: str = Field(description="YouTube description, 2-4 short paragraphs, no chapter list")
    tags: list[str]
    chapters: list[Chapter]
    thumbnail_text: str = Field(default="", description=(
        "thumbnail title taken from the best title (titles[0]): 2 short lines 'LINE ONE|LINE TWO', ALL CAPS, "
        "2-5 words total, the second line is the key word(s). Only words about what happens in the video; "
        "no generic hype ('INSANE MOMENT', 'NO WAY'), no emoji, no extra tags. 'NONE' = no text"))
    hero_time: float | None = Field(default=None, description=(
        "second (ORIGINAL video) of the exact moment the best title is about (the jump, the arrest, the "
        "escape); every thumbnail is built from frames within a second of it"))
    hero_xy: list[float] | None = Field(default=None, description="optional [x, y] 0-1 position of the subject in that frame")
    hero_small: bool = Field(default=False, description="subject is small/far away: zoom + circle + arrow")
    thumb_moments: list[ThumbMoment] = Field(default_factory=list, description=(
        "up to 3 DIFFERENT moments for thumbnail_1..3 (1 = main, usually hero_time), each a sharp, bright frame "
        "about the title; empty = all three from hero_time"))
    thumbnail_texts: list[str] = Field(default_factory=list, description="unused (old plans)")
    thumbnail_times: list[float] = Field(default_factory=list, description="fallback frames if hero_time is not set")
    cuts: list[Cut] = Field(description="boring stretches to remove from the long-form edit")
    shorts: list[ShortClip]


# ---------------------------------------------------------------- helpers

def _words(analysis: dict) -> list[dict]:
    return [w for s in analysis["transcript"]["segments"] for w in s["words"]]


def snap_clip(start: float, end: float, analysis: dict, cfg: dict) -> tuple[float, float]:
    """Nudge clip edges so they don't cut mid-sentence (commentary) or mid-shot (gameplay)."""
    dur = analysis["duration"]
    lo, hi = cfg["shorts"]["min_seconds"], cfg["shorts"]["max_seconds"]
    segs = analysis["transcript"]["segments"]
    if segs:
        # start at the beginning of a sentence if one starts just before / inside the window
        # only move the start earlier: moving it later can skip the action that made the clip good
        cands = [s["start"] for s in segs if start - 3 <= s["start"] <= start + 0.3]
        if cands:
            start = min(cands, key=lambda t: abs(t - start))
        # don't start mid-word
        for s in segs:
            for w in s["words"]:
                if w["start"] < start < w["end"]:
                    start = w["start"]
        ends = [s["end"] for s in segs if end - 2 <= s["end"] <= end + 3 and s["end"] - start <= hi]
        if ends:
            end = min(ends, key=lambda t: abs(t - end)) + 0.3
        for s in segs:
            for w in s["words"]:
                if w["start"] < end < w["end"] and w["end"] - start <= hi:
                    end = w["end"] + 0.2
    else:
        cuts = [c for c in analysis["scene_cuts"] if start - 2 <= c <= start + 1]
        if cuts:
            start = min(cuts, key=lambda t: abs(t - start))
    start = max(0.0, start)
    end = min(dur, end)
    if end - start > hi:
        end = start + hi
    if end - start < lo:
        end = min(dur, start + lo)
        start = max(0.0, end - lo)
    return round(start, 2), round(end, 2)


def _overlaps(a, b) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def validate(plan: Plan, analysis: dict, cfg: dict) -> Plan:
    dur = analysis["duration"]
    # shorts: clamp, snap, drop overlaps
    kept: list[ShortClip] = []
    for c in plan.shorts:
        s, e = snap_clip(max(0, c.start), min(dur, c.end), analysis, cfg)
        if e - s < 3 or any(_overlaps((s, e), (k.start, k.end)) for k in kept):
            continue
        kept.append(c.model_copy(update={"start": s, "end": e}))
    plan.shorts = kept[: cfg["shorts"]["count"]]
    # AI cuts: clamp and cap total removed
    budget = dur * cfg["edit"]["max_ai_cut_ratio"]
    cuts, used = [], 0.0
    for c in sorted(plan.cuts, key=lambda c: c.start):
        s, e = max(0, c.start), min(dur, c.end)
        if e - s < 1 or used + (e - s) > budget:
            continue
        cuts.append(c.model_copy(update={"start": s, "end": e}))
        used += e - s
    plan.cuts = cuts
    plan.thumbnail_times = [t for t in plan.thumbnail_times if 0 <= t < dur]
    plan.chapters = sorted([c for c in plan.chapters if 0 <= c.start < dur], key=lambda c: c.start)
    return plan


# ---------------------------------------------------------------- local fallback

def _top_windows(score: np.ndarray, n: int, lo: int, hi: int, gap: int = 0) -> list[tuple[int, int, float]]:
    """Pick non-overlapping high-energy windows. Prefers windows with a strong peak near the end
    (the payoff) and a decent build-up."""
    found: list[tuple[int, int, float]] = []
    taken = np.zeros(len(score), dtype=bool)
    lengths = sorted({lo, max(lo, min(hi, 25)), max(lo, min(hi, 40))})
    for _ in range(n):
        best = None
        for length in lengths:
            if length > len(score):
                continue
            csum = np.concatenate([[0], np.cumsum(score)])
            for s in range(0, len(score) - length + 1):
                if taken[s: s + length].any():
                    continue
                mean = (csum[s + length] - csum[s]) / length
                peak = score[s: s + length].max()
                # mean favours short windows, so give longer ones a small bonus (more context)
                val = 0.6 * mean + 0.4 * peak + 0.002 * length
                if best is None or val > best[2]:
                    best = (s, s + length, val)
        if best is None:
            break
        found.append(best)
        taken[max(0, best[0] - gap): best[1] + gap] = True  # gap: keep Shorts apart (different scenes)
    return found


def _pretty_name(src: str) -> str:
    m = re.match(r"(?:VID|LRV)_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})", Path(src).name)
    if m:
        import calendar
        y, mo, d, hh, mm = m.groups()
        return f"Ride {int(d)} {calendar.month_abbr[int(mo)]} {y}"
    stem = Path(src).stem
    stem = re.sub(r"[_\-.]+", " ", stem)
    stem = re.sub(r"\b\d{6,}\b", "", stem).strip()
    stem = stem.title()
    # keep game names / acronyms upper-case: Gta6 -> GTA6, Gta Vi -> GTA VI
    stem = re.sub(r"\b(Gta\w*|Vi|Iv|Rp|Npc|Pc|Ps5|Fps)\b", lambda m: m.group(0).upper(), stem)
    return stem or "Gameplay"


def _pick_score(analysis: dict, quality: list[float] | None) -> np.ndarray:
    """Per-second 'good thumbnail moment' score: mostly how the frame LOOKS (sharp, bright, colourful),
    a little of how exciting it is. Loudness alone picked dark, empty frames (Treasure Hunt, 2026-11-24)."""
    energy = np.array(analysis["score"], dtype=float)
    if not quality:
        return energy
    q = np.array(quality[: len(energy)], dtype=float)
    q = np.pad(q, (0, len(energy) - len(q)), constant_values=0)
    rank = lambda a: (a - a.min()) / (np.ptp(a) or 1)
    return 0.75 * rank(q) + 0.25 * rank(energy)


def _spread_peaks(score: np.ndarray, n: int, gap: float, lo: int = 0, hi: int | None = None) -> list[float]:
    hi = len(score) if hi is None else hi
    out: list[float] = []
    for p in np.argsort(-score[lo:hi]) + lo:
        if all(abs(p - t) >= gap for t in out):
            out.append(float(p))
        if len(out) >= n:
            break
    return out


def local_plan(analysis: dict, cfg: dict, quality: list[float] | None = None) -> Plan:
    """Fallback when Claude can't plan. Never invents text: hooks/thumbnail text come from the video's name
    (the user's title), frames are the sharpest/brightest moments, spread over the whole video."""
    score = np.array(analysis["score"])
    sc = cfg["shorts"]
    game = cfg["channel"]["game"]
    tags_hash = cfg["channel"]["hashtags"]
    name = _pretty_name(analysis["source"])
    pick = _pick_score(analysis, quality)
    # Shorts: exciting windows, spread out (≥ 30 s apart) so they don't all come from one scene
    windows = _top_windows(score, sc["count"], int(sc["min_seconds"]), int(min(sc["max_seconds"], 45)), gap=30)
    shorts = []
    for i, (s, e, _) in enumerate(sorted(windows, key=lambda w: w[0])):
        hook = name.upper()  # only the user's own words, never a stock hype line
        part = f" (Part {i + 1})" if len(windows) > 1 else ""
        shorts.append(ShortClip(
            start=float(s), end=float(e), hook=hook,
            title=f"{name}{part} {tags_hash[0] if tags_hash else ''}".strip(),
            description=f"{name} — {game} {' '.join(tags_hash)}",
            hashtags=list(dict.fromkeys(tags_hash + (["#shorts"] if sc.get("shorts_hashtag", True) else []))),
            reason="local: exciting stretch; cover = sharpest, brightest moment in it",
        ))
    for c in shorts:  # cover = the best-looking moment inside each clip (not the loudest)
        seg = pick[int(c.start): max(int(c.start) + 1, int(c.end))]
        c.hero_time = float(int(c.start) + int(np.argmax(seg))) if len(seg) else None
    thumb_times = _spread_peaks(pick, 6, gap=30)

    dur = analysis["duration"]
    chapters = []
    if dur >= 180:
        n = int(min(8, max(3, dur // 120)))
        for i in range(n):
            chapters.append(Chapter(start=0.0 if i == 0 else round(dur * i / n), title=f"Part {i + 1}"))

    if analysis.get("is360"):
        titles = [f"{name} | 360° Motorcycle POV", f"Pure Riding — {name}", f"Ride With Me | {name}",
                  f"{name} — Insta360 Motorcycle Ride", "Just Me, The Bike And The Open Road"]
        description = (f"{name}.\n\nShot on Insta360. Sit back and ride along.\n"
                       f"Like and subscribe for more rides!\n\n{' '.join(tags_hash)}")
        thumb_texts = [cfg["thumbnail"]["default_text"], "OPEN ROAD", "RIDE DAY"]
    else:
        titles = [name, f"{name} | {game}", f"{game}: {name}", f"{game} Gameplay — {name}"]
        description = f"{name}.\n\n{game} gameplay. Like and subscribe for more!\n\n{' '.join(tags_hash)}"
        thumb_texts = []
    return Plan(
        titles=titles,
        description=description,
        tags=list(cfg["channel"]["tags"]),
        chapters=chapters,
        thumbnail_text="NONE",  # no real title yet -> clean frame, no made-up text (write plan.json for text)
        hero_time=thumb_times[0] if thumb_times else None,
        thumb_moments=[ThumbMoment(time=t) for t in thumb_times[:3]],
        thumbnail_texts=thumb_texts,
        thumbnail_times=thumb_times,
        cuts=[],
        shorts=shorts,
    )


# ---------------------------------------------------------------- Claude

SYSTEM = """You are the editor for a YouTube channel. You receive machine analysis of one \
raw recording (transcript with timestamps plus a per-2-second excitement score from audio loudness, \
transients, motion and scene cuts) and you produce an edit plan.

Channel: {name}. Subject: {game}. Style: {style}.
{footage}

Rules:
- All timestamps are seconds in the ORIGINAL recording.
- Shorts/Reels: pick the {count} strongest self-contained moments, each {lo}-{hi}s. A great short \
has an instant hook in the first 2 seconds and a payoff (crash, kill, escape, joke, reveal). Start \
right before the action, not during a lull, and end just after the payoff or punchline. Never \
overlap clips. Rank best first.
- Hooks are 2-6 words, ALL CAPS, curiosity-driven, no clickbait lies about what happens.
- Cuts: only remove genuinely dead stretches (menus, loading, aimless driving with nothing said, \
repeated failed attempts). Keep the story intact. Total cuts must stay under {cut_pct}% of the video. \
Return an empty list if nothing is boring.
- Chapters: first chapter at 0, at least 3 if the video is over 3 minutes, else empty list.
- Titles: specific to what actually happens in the video, searchable words first (people search \
'jason meets lucia', not 'this moment is insane'). Never generic titles. If the user's input says the \
video is a GUIDE, titles[0] is the exact search phrase ('Where to Find the Treasure Map', 'How to Get the \
Z-Type'), chapters are the steps/locations, thumbnail_text names the thing being found.
- Thumbnails must match the title: set hero_time to the moment titles[0] is about and thumbnail_text \
to 2 short lines taken from that title (no generic hype words). Each Short: hero_time = the moment its hook \
is about. Thumbnail times: frames with a clear subject; avoid menus, black frames, motion-blurred pans.
- If there is no commentary, the transcript may only contain in-game dialogue; judge from the score."""


def _compact_inputs(analysis: dict) -> str:
    score = analysis["score"]
    two_sec = [round(float(np.mean(score[i:i + 2])), 2) for i in range(0, len(score), 2)]
    lines = []
    for s in analysis["transcript"]["segments"]:
        lines.append(f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}")
    return json.dumps({
        "duration_seconds": round(analysis["duration"], 1),
        "has_commentary": analysis["has_commentary"],
        "excitement_every_2s": two_sec,
        "quiet_ranges": analysis["quiet"][:200],
        "frozen_ranges": analysis["static"][:200],
        "scene_cuts": analysis["scene_cuts"][:300],
    }) + "\n\nTRANSCRIPT:\n" + ("\n".join(lines) if lines else "(no speech)")


def claude_plan(analysis: dict, cfg: dict, log=print) -> Plan | None:
    import anthropic
    from anthropic import transform_schema

    sc = cfg["shorts"]
    ch = cfg["channel"]
    footage = ("Footage: a 360-degree motorcycle ride camera with NO audio (music is added later). The "
               "excitement score comes from road speed, side action (overtakes, passing vehicles) and scenery "
               "change. Hooks and titles should be about the ride: roads, speed, views, weather, overtakes."
               if analysis.get("is360") else "")
    system = SYSTEM.format(name=ch["name"], game=ch["game"], style=ch["style"], footage=footage, count=sc["count"],
                           lo=sc["min_seconds"], hi=sc["max_seconds"],
                           cut_pct=int(cfg["edit"]["max_ai_cut_ratio"] * 100))
    user = (f"Source file: {Path(analysis['source']).name}\n"
            f"Default hashtags: {' '.join(ch['hashtags'])}\n\n{_compact_inputs(analysis)}")

    client = anthropic.Anthropic()
    try:
        with client.beta.messages.stream(
            model=cfg["ai"]["model"],
            max_tokens=32000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={
                "effort": cfg["ai"]["effort"],
                "format": {"type": "json_schema", "schema": transform_schema(Plan)},
            },
            system=system,
            messages=[{"role": "user", "content": user}],
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError:
        log("  ! Claude: no valid API key — using local planner")
        return None
    except anthropic.RateLimitError:
        log("  ! Claude: rate limited — using local planner")
        return None
    except anthropic.APIStatusError as e:
        log(f"  ! Claude API error {e.status_code}: {e.message} — using local planner")
        return None
    except anthropic.APIConnectionError:
        log("  ! Claude: network error — using local planner")
        return None

    if msg.stop_reason in ("refusal", "max_tokens"):
        log(f"  ! Claude stopped ({msg.stop_reason}) — using local planner")
        return None
    text = next((b.text for b in msg.content if b.type == "text"), "")
    try:
        plan = Plan.model_validate_json(text)
    except ValueError as e:
        log(f"  ! Claude returned an invalid plan ({e}) — using local planner")
        return None
    u = msg.usage
    log(f"  Claude plan ready ({u.input_tokens} in / {u.output_tokens} out tokens)")
    return plan


def _has_credentials() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return (Path.home() / ".config" / "anthropic").exists()


# ---------------------------------------------------------------- the user's own input (brief.json)
# Written by the VideoLab "New video" form: what the video is about, thumbnail text, the best moment,
# Shorts with hooks, notes. Claude uses it when writing plan.json by hand; the local planner applies it.

def parse_time(s: str) -> float | None:
    """'1:10' / '70' / '1:02:03' / '70.5' -> seconds."""
    s = (s or "").strip()
    if not s:
        return None
    try:
        parts = [float(x) for x in s.split(":")]
    except ValueError:
        return None
    t = 0.0
    for x in parts:
        t = t * 60 + x
    return t


def parse_shorts(text: str) -> list[tuple[float, float, str]]:
    """Lines like '0:22-0:50 WAIT FOR IT…' -> [(22, 50, 'WAIT FOR IT…')]."""
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"\s*([\d:.]+)\s*[-–—to]+\s*([\d:.]+)\s*(.*)$", line)
        if m:
            a, b = parse_time(m.group(1)), parse_time(m.group(2))
            if a is not None and b is not None and b > a:
                out.append((a, b, m.group(3).strip(" -–—:")))
    return out


_GAME_PREFIX = re.compile(r"^\s*(gta\s*(6|vi)|grand theft auto\s*(6|vi))\s*[:\-–—|]\s*", re.I)


_OLD_TAG = re.compile(r"^(gta\s*(6|vi)|ps5( gameplay)?|rzoogaming.*|#.*)$", re.I)


def format_title(title: str, cfg: dict) -> str:
    """Channel title format (user 2026-11-25), e.g.
    'Jason First meet with Lucia | First Date GTA 6 #GTA6 #GTAVI #GTA #ps5gaming #ps5'.
    plan.json titles are 'Hook | Tag' (tag optional: 2-3 search words like 'First Date'); this adds
    ' GTA 6' + the channel hashtags and keeps it ≤ 100 chars (YouTube's limit) by shortening the tag, then the hook.
    Old-format suffixes ('| GTA6 | GTA VI | PS5 Gameplay | RzooGaming #gta6') are stripped first."""
    fmt = cfg["channel"].get("title_format")
    if not fmt:
        return title
    title = re.sub(r"\s#\w+", "", title)  # hashtags are added from the config
    parts = [x.strip(" -–—:") for x in title.split("|")]
    hook = _GAME_PREFIX.sub("", parts[0]).strip(" -–—|:")
    tag = next((x for x in parts[1:] if x and not _OLD_TAG.match(x)), "")
    tags = " ".join(dict.fromkeys(cfg["channel"].get("hashtags") or []))

    def build(h, t):
        first = (cfg["channel"].get("hashtags") or [""])[0]
        return re.sub(r"\s+", " ", fmt.format(hook=h, tag=t, hashtags=tags, hashtag=first)).strip()

    while len(build(hook, tag)) > 100 and tag:
        tag = tag.rsplit(" ", 1)[0] if " " in tag else ""
    while len(build(hook, tag)) > 100 and " " in hook:
        hook = hook.rsplit(" ", 1)[0].rstrip(" ,-–—:")
    return build(hook, tag)


def seo_title(title: str, cfg: dict) -> str:
    """The user's title in Title Case; with a channel title suffix that's all, otherwise the game name first."""
    small = {"a", "an", "the", "and", "or", "but", "of", "in", "on", "at", "to", "for", "by", "from", "with", "vs"}
    words = " ".join(title.split()).split(" ")
    t = " ".join(w if (w[:1].isupper() or any(c.isdigit() for c in w)) else
                 (w if i and w.lower() in small else w[:1].upper() + w[1:]) for i, w in enumerate(words))  # Title Case
    if cfg["channel"].get("title_format"):
        return t[:1].upper() + t[1:]
    game = cfg["channel"].get("game", "")
    if game and game.lower().replace(" ", "") not in t.lower().replace(" ", "") and len(t) + len(game) + 2 <= 70:
        t = f"{game}: {t[0].upper() + t[1:]}"
    return t


def apply_brief(plan: Plan, brief: dict, analysis: dict, cfg: dict) -> Plan:
    """Put the user's own input into a (locally made) plan: their title first, their thumbnail text,
    their best moment for thumbnails, and their Shorts + hooks instead of guessed ones."""
    if brief.get("kind") == "guide" and brief.get("title"):
        # guides: the user's search phrase IS the title; no other made-up title options
        plan.titles = [seo_title(brief["title"], cfg)]
        plan.chapters = [Chapter(start=c.start, title=f"Step {i + 1}") if c.title.startswith("Part ") else c
                         for i, c in enumerate(plan.chapters)]
    if brief.get("title"):
        t = seo_title(brief["title"], cfg)
        plan.titles = [t] + [x for x in plan.titles if x != t][:4]
        first = brief["title"].strip().rstrip(".")
        plan.description = first[:1].upper() + first[1:] + ".\n\n" + plan.description
    if brief.get("thumbnail_text"):
        plan.thumbnail_text = brief["thumbnail_text"]
    elif brief.get("title") and plan.thumbnail_text == "NONE":
        plan.thumbnail_text = ""  # derive it from the user's title
    hero = parse_time(str(brief.get("best_moment") or ""))
    if hero is not None and 0 <= hero < analysis["duration"]:
        plan.hero_time = hero
        if plan.thumb_moments:  # main thumbnail = their moment; the other two keep the best-looking spares
            plan.thumb_moments = [ThumbMoment(time=hero)] + [m for m in plan.thumb_moments if abs(m.time - hero) >= 30][:2]
    if brief.get("title") and not parse_shorts(brief.get("shorts", "")):
        for c in plan.shorts:  # locally picked Shorts: their own title as the hook, never stock hype lines
            if c.reason.startswith("local"):
                c.hook = brief["title"].strip().upper()
    shorts = parse_shorts(brief.get("shorts", ""))
    if shorts:
        tags = cfg["channel"]["hashtags"]
        plan.shorts = [ShortClip(start=a, end=min(b, a + cfg["shorts"]["max_seconds"]), hook=(h or brief.get("title") or "").upper(),
                                 title=f"{(h or brief.get('title') or '').capitalize()} {tags[0] if tags else ''}".strip(),
                                 description=brief.get("title") or "", hashtags=list(tags), reason="user",
                                 hero_time=hero if hero is not None and a <= hero <= b else None)
                       for a, b, h in shorts]
    return plan


def make_plan(analysis: dict, work: Path, cfg: dict, use_ai: bool = True, log=print) -> Plan:
    path = work / "plan.json"
    if path.exists():
        log("  plan: using existing plan.json (delete it to re-plan)")
        return Plan.model_validate_json(path.read_text())

    plan = None
    if use_ai and cfg["ai"]["enabled"]:
        if _has_credentials():
            log(f"  asking Claude ({cfg['ai']['model']}) for an edit plan…")
            plan = claude_plan(analysis, cfg, log)
        else:
            log("  no ANTHROPIC_API_KEY found — using local planner")
    if plan is None:
        quality = None
        try:
            from .thumbnail import quality_curve
            log("  scanning the whole video for sharp, bright moments…")
            quality = quality_curve(Path(analysis["source"]), work / ".work")
        except Exception as e:  # never block the pipeline on the scan
            log(f"  ! quality scan failed ({e}) — using excitement only")
        plan = local_plan(analysis, cfg, quality)
    brief_p = work / "brief.json"
    if brief_p.exists():
        brief = json.loads(brief_p.read_text())
        log("  plan: using your input from the New video form")
        plan = apply_brief(plan, brief, analysis, cfg)
    plan = validate(plan, analysis, cfg)
    path.write_text(plan.model_dump_json(indent=2))
    return plan
