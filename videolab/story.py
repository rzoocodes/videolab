"""Story -> animated documentary: script & scene plan (Claude, local fallback) -> neural voice (Kokoro)
-> stock footage (Pexels) -> Remotion render (maps, timelines, titles, lower-thirds, captions)
-> long-form video, Shorts/Reels, thumbnail, metadata."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import warnings
from pathlib import Path
from typing import Literal, Optional

import numpy as np
from pydantic import BaseModel

from . import ff, music

FPS = 30
SR = 24000
REMOTION = Path(__file__).resolve().parent / "remotion"
NODE_BIN = Path("/opt/homebrew/opt/node@22/bin")
STORY_EXT = {".txt", ".md"}

# Kokoro: language -> (pipeline lang code, default voice)
VOICES = {
    "en": ("b", "bm_george"),   # British male narrator
    "hi": ("h", "hm_omega"),
    "es": ("e", "em_alex"),
    "fr": ("f", "ff_siwis"),
    "it": ("i", "im_nicola"),
    "pt": ("p", "pm_alex"),
}

SceneType = Literal["footage", "photo", "map", "timeline", "title", "date", "quote", "stat"]


# ---------------------------------------------------------------- plan schema
class Event(BaseModel):
    year: str
    label: str


class StoryScene(BaseModel):
    type: SceneType
    narration: str
    visual_query: str
    headline: Optional[str] = None
    subtitle: Optional[str] = None
    lower_third_title: Optional[str] = None
    lower_third_subtitle: Optional[str] = None
    place: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    zoom: Optional[float] = None
    events: Optional[list[Event]] = None
    highlight: Optional[int] = None
    quote_text: Optional[str] = None
    quote_by: Optional[str] = None
    stat_value: Optional[float] = None
    stat_prefix: Optional[str] = None
    stat_suffix: Optional[str] = None
    stat_label: Optional[str] = None


class StoryShort(BaseModel):
    start_scene: int
    end_scene: int
    hook: str
    title: str
    description: str
    hashtags: list[str]


class StoryPlan(BaseModel):
    title: str
    language: str
    youtube_titles: list[str]
    description: str
    tags: list[str]
    thumbnail_text: str
    thumbnail_query: str
    scenes: list[StoryScene]
    shorts: list[StoryShort]


SYSTEM = """You are the head writer and editor of a premium documentary YouTube channel ("{name}", {style}).
You turn a story the creator gives you into a narrated, animated documentary.

Write the NARRATION in {language_name}. It is read by a text-to-speech narrator, so:
- write for the ear: clear sentences, strong rhythm, no brackets, no abbreviations, numbers and years spelled
  the way a narrator would say them only when that avoids ambiguity;
- open with a hook (a striking moment, question or stake) in the first scene, then tell the story in order, build
  tension, and end with a memorable closing line;
- stay faithful to the story: do not invent names, dates, numbers or quotes that it does not contain. You may add
  widely known, uncontroversial context (where a place is, what an era was) sparingly.
{length_rule}

Split the narration into SCENES of 1-3 sentences (roughly 4-12 seconds each). For each scene choose the visual:
- "footage": stock video (visual_query = an ENGLISH search phrase for a stock video site; concrete, filmable things:
  "old steam train station crowd", "storm clouds over sea", "hands writing letter candlelight"; never names of
  people or exact events, because stock sites do not have them). Add a lower third (lower_third_title /
  lower_third_subtitle) when a person, place or organisation is introduced.
- "photo": same as footage but a still photograph (use for portraits, buildings, objects).
- "map": when a place matters. Give place (short name as shown on screen), lat, lon and zoom (2 = continent,
  5 = country, 10 = region, 20 = city).
- "timeline": when the story jumps across years. events = 3-5 short {{year, label}} items from the story, highlight
  = index of the event this scene is about.
- "title": chapter title card (headline, optional subtitle). Use one at the very start (the video title) and at
  each major chapter (2-4 chapters for a 5+ minute story).
- "date": a big year or date reveal (headline = the date/year, subtitle = place or context).
- "quote": only for quotes that are in the story (quote_text, quote_by).
- "stat": a striking number from the story (stat_value as a number, stat_prefix/stat_suffix like "$" or " million",
  stat_label).
Every scene has narration (cards too: the narrator keeps talking while the card shows) except that the first title
card may have empty narration. Vary the visuals: never more than 3 footage/photo scenes in a row without a card,
map or timeline when the story offers one. visual_query is required for every scene (used as the background).
On-screen text (headlines, labels, lower thirds) is in {language_name}.

Also write: title (short, for the opening title card), language (ISO code "{lang}"), 3 youtube_titles (curious,
not clickbait lies, under 70 characters), description (2-3 short paragraphs plus 3-5 hashtags), 10-15 tags,
thumbnail_text (2-4 words, huge on the thumbnail), thumbnail_query (English stock photo query for the thumbnail
background), and {shorts} shorts: each a run of consecutive scenes (start_scene..end_scene, 0-based, inclusive)
whose narration totals 20-55 seconds (about {wpm} words per minute), works on its own, and has a punchy hook
(shown on screen for the first 2 seconds), a title and description with hashtags."""

LANG_NAMES = {"en": "English", "hi": "Hindi", "te": "Telugu", "es": "Spanish", "fr": "French", "it": "Italian",
              "pt": "Portuguese"}


def detect_language(text: str) -> str:
    if re.search(r"[ఀ-౿]", text):
        return "te"
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    return "en"


def _wpm(lang: str) -> int:
    return 130 if lang == "hi" else 145


def claude_plan(story: str, cfg: dict, lang: str, log=print) -> StoryPlan | None:
    from .claude import structured

    st = cfg["story"]
    minutes = st.get("minutes")
    length_rule = (f"Target length: about {minutes} minutes of narration (~{int(minutes * _wpm(lang))} words); expand "
                   "with context and description or condense, but keep every key fact." if minutes else
                   "Length: keep the story's full content; tighten wording for narration but do not pad it.")
    system = SYSTEM.format(name=cfg["channel"]["name"], style=cfg["channel"]["style"],
                           language_name=LANG_NAMES.get(lang, lang), lang=lang, length_rule=length_rule,
                           shorts=st.get("shorts", 2), wpm=_wpm(lang))
    plan = structured(cfg, system, f"Here is the story:\n\n{story}", StoryPlan, log, "script")
    if plan is None:
        log("  → using the local script planner")
    return plan


STOP = set("""a an the and or but of to in on at for with by from as is was were are be been this that these those it
its his her their our your my he she they we you i not no so than then there here into over under about after before
when while which who whom what where why how all any each more most some such only also just very can could would
should will shall may might must had has have do does did""".split())
FALLBACK_QUERIES = ["old city street crowd", "ancient ruins sunset", "historic architecture", "dramatic sky clouds",
                    "landscape aerial", "old documents desk", "candle light dark room", "river valley mist"]


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?।])\s+", re.sub(r"\s+", " ", text).strip())
    return [p for p in parts if p]


def local_plan(story: str, cfg: dict, lang: str) -> StoryPlan:
    """No-AI fallback: the story is narrated as written, split into scenes; years become date cards."""
    lines = [l.strip() for l in story.strip().splitlines() if l.strip()]
    if lines and len(lines[0]) < 80 and not re.search(r"[.!?।]$", lines[0]):
        title, body = lines[0].lstrip("# ").strip(), " ".join(lines[1:])
    else:
        body = " ".join(lines)
        title = " ".join(body.split()[:6])
    scenes = [StoryScene(type="title", narration="", visual_query=FALLBACK_QUERIES[0], headline=title)]
    chunk: list[str] = []
    groups = []
    for s in _sentences(body):
        chunk.append(s)
        if len(" ".join(chunk).split()) >= 22:
            groups.append(" ".join(chunk))
            chunk = []
    if chunk:
        groups.append(" ".join(chunk))
    last_date = -9
    for i, g in enumerate(groups):
        words = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", g) if w.lower() not in STOP]
        query = " ".join(sorted(set(words), key=lambda w: -len(w))[:3]) if lang == "en" and words else \
            FALLBACK_QUERIES[i % len(FALLBACK_QUERIES)]
        year = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", g)
        if year and i - last_date >= 3:
            scenes.append(StoryScene(type="date", narration=g, visual_query=query, headline=year.group(1)))
            last_date = i
        else:
            scenes.append(StoryScene(type="photo" if i % 4 == 3 else "footage", narration=g, visual_query=query))
    tags = cfg["channel"].get("tags", [])
    shorts = []
    if len(scenes) > 2:
        end, total = 1, 0.0
        while end < len(scenes) and total < 40:
            total += len(scenes[end].narration.split()) / _wpm(lang) * 60
            end += 1
        shorts.append(StoryShort(start_scene=1, end_scene=end - 1, hook=title.upper()[:40], title=title,
                                 description=title, hashtags=cfg["channel"]["hashtags"]))
    return StoryPlan(title=title, language=lang, youtube_titles=[title], description=body[:300],
                     tags=tags, thumbnail_text=" ".join(title.split()[:3]).upper(),
                     thumbnail_query=scenes[1].visual_query if len(scenes) > 1 else FALLBACK_QUERIES[0],
                     scenes=scenes, shorts=shorts[: cfg["story"].get("shorts", 2)])


def validate(plan: StoryPlan) -> StoryPlan:
    """Downgrade scenes that are missing what their type needs, so the renderer never gets half a card."""
    for s in plan.scenes:
        if s.type == "map" and (s.lat is None or s.lon is None or not s.place):
            s.type = "footage"
        elif s.type == "timeline" and (not s.events or len(s.events) < 2):
            s.type = "footage"
        elif s.type == "quote" and not s.quote_text:
            s.type = "footage"
        elif s.type == "stat" and (s.stat_value is None or not s.stat_label):
            s.type = "footage"
        elif s.type in ("title", "date") and not s.headline:
            s.type = "footage"
        if s.type == "timeline":
            s.highlight = min(max(0, s.highlight or 0), len(s.events) - 1)
    n = len(plan.scenes)
    plan.shorts = [sh for sh in plan.shorts if 0 <= sh.start_scene <= sh.end_scene < n]
    return plan


# ---------------------------------------------------------------- voice
_pipes: dict = {}


def tts(text: str, lang: str, cfg: dict, out: Path) -> float:
    """Narrate `text` into a 24 kHz WAV; returns seconds. Cached by text + voice."""
    import soundfile as sf

    if lang not in VOICES:
        raise SystemExit(f"No offline voice for '{LANG_NAMES.get(lang, lang)}' yet. Offline narration supports: "
                         f"{', '.join(LANG_NAMES.get(l, l) for l in VOICES)}. Set story.language in the config, or "
                         "write the story in a supported language.")
    code, voice = VOICES[lang]
    voice = cfg["story"].get("voices", {}).get(lang) or voice
    code = voice[0] if lang == "en" and voice[0] in "ab" else code
    key = out.with_suffix(".txt")
    tag = f"{voice}|{cfg['story']['speed']}|{text}"
    if out.exists() and key.exists() and key.read_text() == tag:
        return sf.info(str(out)).duration
    os.environ["PATH"] = "/opt/homebrew/bin:" + os.environ.get("PATH", "")
    if voice.startswith("edge:"):                 # Microsoft Edge voices (free, online), e.g. edge:en-IN-NeerjaNeural
        import asyncio
        import subprocess
        import tempfile
        import edge_tts
        rate = f"{round((float(cfg['story']['speed']) - 1) * 100):+d}%"
        with tempfile.TemporaryDirectory() as td:
            mp3 = Path(td) / "v.mp3"
            asyncio.run(asyncio.wait_for(edge_tts.Communicate(text, voice[5:], rate=rate).save(str(mp3)), 60))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-ac", "1", "-ar", str(SR), str(out)], check=True)
        audio, _ = sf.read(str(out), dtype="float32")
        rms = float(np.sqrt(np.mean(audio ** 2))) or 1e-6
        audio = np.clip(audio * (10 ** (-18 / 20) / rms), -0.97, 0.97).astype(np.float32)
        sf.write(str(out), audio, SR)
        key.write_text(tag)
        return len(audio) / SR
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from kokoro import KPipeline
        if code not in _pipes:
            _pipes[code] = KPipeline(lang_code=code, repo_id="hexgrad/Kokoro-82M")
        chunks = [a.numpy() if hasattr(a, "numpy") else np.asarray(a)
                  for _, _, a in _pipes[code](text, voice=voice, speed=float(cfg["story"]["speed"]))]
    audio = np.concatenate(chunks) if chunks else np.zeros(SR // 2, dtype=np.float32)
    rms = float(np.sqrt(np.mean(audio ** 2))) or 1e-6
    audio = np.clip(audio * (10 ** (-18 / 20) / rms), -0.97, 0.97).astype(np.float32)  # even level per scene
    sf.write(str(out), audio, SR)
    key.write_text(tag)
    return len(audio) / SR


# ---------------------------------------------------------------- stock
def pexels_key(cfg: dict) -> str | None:
    k = cfg.get("stock", {}).get("pexels_key") or os.environ.get("PEXELS_API_KEY")
    f = Path.home() / ".config" / "videolab" / "pexels_key"
    if not k and f.exists():
        k = f.read_text().strip()
    return k or None


def _get_json(url: str, key: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": "videolab/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _download(url: str, dest: Path) -> Path:
    if not dest.exists():
        tmp = dest.with_suffix(dest.suffix + ".part")
        req = urllib.request.Request(url, headers={"User-Agent": "videolab/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        tmp.rename(dest)
    return dest


class Stock:
    """Finds and caches Pexels videos/photos; never uses the same clip twice in one video."""

    def __init__(self, cfg: dict, log=print):
        self.key = pexels_key(cfg)
        self.cache = Path(cfg["_root"]) / "assets" / "stock"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.used: set[str] = set()
        self.credits: dict[str, str] = {}
        self.log = log
        if not self.key:
            log("  ! no Pexels API key — scenes get animated backgrounds instead of stock footage "
                "(free key: pexels.com/api, then save it in ~/.config/videolab/pexels_key)")

    def find(self, query: str, kind: str, seconds: float) -> Path | None:
        if not self.key:
            return None
        try:
            return self._video(query, seconds) if kind == "video" else self._photo(query)
        except Exception as e:  # network / API hiccup: fall back to the other kind, then to no asset
            self.log(f"  ! stock search failed for '{query}': {e}")
            return None

    def _video(self, query: str, seconds: float) -> Path | None:
        q = urllib.parse.urlencode({"query": query, "orientation": "landscape", "per_page": 15, "size": "medium"})
        vids = _get_json(f"https://api.pexels.com/videos/search?{q}", self.key).get("videos", [])
        vids.sort(key=lambda v: (v["duration"] < seconds, 0))  # long-enough clips first, keep relevance order
        for v in vids:
            vid = f"v{v['id']}"
            if vid in self.used:
                continue
            files = [f for f in v["video_files"] if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 1280]
            if not files:
                continue
            f = min(files, key=lambda f: abs(f["width"] - 1920))
            self.used.add(vid)
            self.credits[vid] = v.get("user", {}).get("name", "Pexels")
            return _download(f["link"], self.cache / f"pexels-{vid}-{f['width']}.mp4")
        return self._photo(query)

    def _photo(self, query: str) -> Path | None:
        q = urllib.parse.urlencode({"query": query, "orientation": "landscape", "per_page": 15})
        for p in _get_json(f"https://api.pexels.com/v1/search?{q}", self.key).get("photos", []):
            pid = f"p{p['id']}"
            if pid in self.used:
                continue
            self.used.add(pid)
            self.credits[pid] = p.get("photographer", "Pexels")
            return _download(p["src"]["large2x"], self.cache / f"pexels-{pid}.jpg")
        return None


def _publish(src: Path, public: Path) -> str:
    """Make a file visible to Remotion's public dir (hard link, copy as fallback); returns its relative name."""
    dest = public / src.name
    if not dest.exists():
        try:
            os.link(src, dest)
        except OSError:
            shutil.copy(src, dest)
    return dest.name


def _grain(public: Path) -> str:
    from PIL import Image
    p = public / "grain.png"
    if not p.exists():
        rng = np.random.default_rng(7)
        Image.fromarray(rng.normal(128, 40, (256, 256)).clip(0, 255).astype(np.uint8), "L").save(p)
    return p.name


# ---------------------------------------------------------------- timeline
MIN_SECONDS = {"title": 3.5, "map": 5.0, "date": 3.0, "timeline": 5.0, "stat": 3.5, "quote": 4.0,
               "footage": 2.5, "photo": 2.5}


def _captions(text: str, start: int, frames: int) -> list[dict]:
    words = text.split()
    if not words:
        return []
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 7 or len(" ".join(cur)) > 38 or re.search(r"[.!?,;:।]$", w) and len(cur) >= 3:
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        chunks.append(" ".join(cur))
    total = sum(len(c) for c in chunks)
    out, t = [], float(start)
    for c in chunks:
        d = frames * len(c) / total
        out.append({"text": c, "from": int(round(t)), "to": int(round(t + d))})
        t += d
    return out


def build(plan: StoryPlan, cfg: dict, work: Path, log=print) -> dict:
    """Voice every scene, fetch visuals, and lay everything out on the frame timeline -> Remotion props."""
    public = work / "public"
    public.mkdir(parents=True, exist_ok=True)
    st = cfg["story"]
    stock = Stock(cfg, log)
    scenes, narration, captions = [], [], []
    cursor = 0
    for i, s in enumerate(plan.scenes):
        secs = 0.0
        if s.narration.strip():
            wav = public / f"vo_{i:03d}.wav"
            secs = tts(s.narration, plan.language, cfg, wav)
        lead = 10 if i else 24
        frames = int(np.ceil(secs * FPS))
        dur = max(int(MIN_SECONDS[s.type] * FPS), lead + frames + 12)
        if i == len(plan.scenes) - 1:
            dur += int(1.5 * FPS)  # room for the fade out
        if frames:
            narration.append({"src": f"vo_{i:03d}.wav", "from": cursor + lead, "duration": frames})
            captions += _captions(s.narration, cursor + lead, frames)
        asset = None
        if s.type != "map":
            kind = "image" if s.type == "photo" else "video"
            path = stock.find(s.visual_query, kind, dur / FPS + 1)
            if path:
                asset = {"kind": "image" if path.suffix == ".jpg" else "video", "src": _publish(path, public)}
        scene = {"type": s.type, "from": cursor, "duration": dur, "asset": asset,
                 "headline": s.headline, "subtitle": s.subtitle,
                 "lowerThird": {"title": s.lower_third_title, "subtitle": s.lower_third_subtitle}
                 if s.lower_third_title else None,
                 "map": {"place": s.place, "lat": s.lat, "lon": s.lon, "zoom": s.zoom or 5} if s.type == "map" else None,
                 "timeline": {"events": [e.model_dump() for e in s.events], "highlight": s.highlight}
                 if s.type == "timeline" else None,
                 "quote": {"text": s.quote_text, "by": s.quote_by} if s.type == "quote" else None,
                 "stat": {"value": s.stat_value, "prefix": s.stat_prefix, "suffix": s.stat_suffix,
                          "label": s.stat_label} if s.type == "stat" else None}
        scenes.append(scene)
        log(f"    scene {i + 1:>2}/{len(plan.scenes)} {s.type:8} {dur / FPS:5.1f}s"
            + (f"  [{asset['kind']}: {s.visual_query}]" if asset else ""))
        cursor += dur
    track = music.pick(cfg, plan.title)
    mus = None
    if track:
        mus = {"src": _publish(track[0], public), "volume": float(cfg["music"].get("volume", 0.22)),
               "duck": float(cfg["music"].get("duck", 0.07))}
    else:
        log("  ! no music in the project's music folder — narration only")
    return {"title": plan.title, "lang": plan.language, "grade": st["grade"], "accent": st["accent"],
            "durationInFrames": cursor, "scenes": scenes, "narration": narration, "music": mus,
            "captions": captions, "showCaptions": bool(st.get("captions_long", False)),
            "grain": _grain(public) if st.get("grain", True) else None, "vertical": False,
            "_credits": sorted(set(stock.credits.values()))}


def short_props(props: dict, plan: StoryPlan, sh: StoryShort) -> dict:
    """Cut scenes start..end out of the long timeline, rebase to 0, open with the hook on a title card
    (re-using the first scene when it already is one), captions on."""
    sc = props["scenes"]
    a, b = sc[sh.start_scene]["from"], sc[sh.end_scene]["from"] + sc[sh.end_scene]["duration"]
    opens_on_title = sc[sh.start_scene]["type"] == "title"
    hook = 0 if opens_on_title else int(2.2 * FPS)
    shift = hook - a
    scenes = [{**s, "from": s["from"] + shift} for s in sc[sh.start_scene: sh.end_scene + 1]]
    if opens_on_title:
        scenes[0] = {**scenes[0], "headline": sh.hook}
    else:
        scenes.insert(0, {**sc[sh.start_scene], "type": "title", "from": 0, "duration": hook, "headline": sh.hook,
                          "subtitle": None, "lowerThird": None})
    keep = lambda x: a <= x["from"] < b
    return {**props, "scenes": scenes, "durationInFrames": b - a + hook + int(0.8 * FPS), "vertical": True,
            "showCaptions": True,
            "narration": [{**n, "from": n["from"] + shift} for n in props["narration"] if keep(n)],
            "captions": [{**c, "from": c["from"] + shift, "to": c["to"] + shift} for c in props["captions"] if keep(c)]}


# ---------------------------------------------------------------- render
def _node_env() -> dict:
    env = dict(os.environ)
    env["PATH"] = f"{NODE_BIN}:{env.get('PATH', '')}"
    return env


def remotion(args: list[str], log=print) -> None:
    from .tech import sync_custom  # keep src/tech/custom/ in step with the inbox animation.tsx files

    sync_custom()
    cmd = [str(NODE_BIN / "npx"), "remotion", *args, "--log=error"]
    r = subprocess.run(cmd, cwd=REMOTION, env=_node_env(), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"Remotion failed:\n{(r.stderr or r.stdout)[-3000:]}")


def render_video(props: dict, out: Path, work: Path, cfg: dict, name: str, log=print,
                 comp: str = "Documentary", scale4k: bool | None = None) -> None:
    pfile = work / f"{name}.props.json"
    pfile.write_text(json.dumps({k: v for k, v in props.items() if not k.startswith("_")}, ensure_ascii=False))
    raw = work / f"{name}.raw.mp4"
    want4k = scale4k if scale4k is not None else str(cfg["story"].get("resolution", "1080")).lower() == "4k"
    scale = 2 if want4k and not props["vertical"] else 1
    t = time.time()
    remotion(["render", "src/index.ts", comp, str(raw), f"--props={pfile}", f"--public-dir={work / 'public'}",
              "--codec=h264", "--crf=18", f"--scale={scale}"], log)
    # broadcast loudness for YouTube (-14 LUFS), video untouched
    ff.run(["-y", "-i", raw, "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", *ff.AUDIO_ARGS,
            "-movflags", "+faststart", out])
    raw.unlink(missing_ok=True)
    log(f"    rendered {out.name} in {time.time() - t:.0f}s")


def render_thumbnail(plan: StoryPlan, props: dict, cfg: dict, work: Path, out: Path, stock: Stock | None) -> None:
    public = work / "public"
    bg = None
    if stock and stock.key:
        p = stock.find(plan.thumbnail_query, "image", 0)
        if p:
            bg = {"kind": "image", "src": _publish(p, public)}
    if bg is None:  # first scene with a picture
        bg = next((s["asset"] for s in props["scenes"] if s["asset"] and s["asset"]["kind"] == "image"), None)
    tprops = {"headline": plan.thumbnail_text, "subtitle": plan.title if plan.title != plan.thumbnail_text else None,
              "asset": bg, "grade": props["grade"], "accent": props["accent"], "lang": props["lang"]}
    pfile = work / "thumb.props.json"
    pfile.write_text(json.dumps(tprops, ensure_ascii=False))
    remotion(["still", "src/index.ts", "Thumbnail", str(out), f"--props={pfile}", f"--public-dir={public}",
              "--frame=0", "--image-format=jpeg", "--jpeg-quality=92"])


def _srt(captions: list[dict]) -> str:
    def ts(f):
        s = f / FPS
        return f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{int(s * 1000 % 1000):03d}"
    return "\n".join(f"{i}\n{ts(c['from'])} --> {ts(c['to'])}\n{c['text']}\n" for i, c in enumerate(captions, 1))


def _chapters(plan: StoryPlan, props: dict) -> list[str]:
    marks = [(0, plan.title)] + [(props["scenes"][i]["from"] / FPS, s.headline) for i, s in enumerate(plan.scenes)
                                 if i and s.type == "title" and s.headline]
    marks = [m for k, m in enumerate(marks) if k == 0 or m[0] - marks[k - 1][0] >= 10]
    if len(marks) < 3:
        return []
    return [f"{int(t // 60)}:{int(t % 60):02d} {name}" for t, name in marks]


def slug(s: str, n: int = 60) -> str:
    s = re.sub(r"[^\w\s-]", "", s, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", s)[:n].strip("-") or "story"


def make_story(src: Path, cfg: dict, *, use_ai: bool = True, fresh: bool = False, only: set[str] | None = None,
               log=print) -> Path:
    t0 = time.time()
    story = src.read_text(encoding="utf-8").strip()
    if not story:
        raise SystemExit(f"{src.name} is empty")
    out = Path(cfg["_root"]) / cfg["paths"]["output"] / slug(src.stem)
    work = out / ".work"
    work.mkdir(parents=True, exist_ok=True)
    only = only or {"edit", "thumbnails", "shorts"}
    lang = cfg["story"].get("language") or "auto"
    lang = detect_language(story) if lang == "auto" else lang
    log(f"▶ {src.name}  (language: {LANG_NAMES.get(lang, lang)})")
    if lang not in VOICES:
        tts("", lang, cfg, work / "x.wav")  # raises the friendly "no voice" message before any API spend

    plan_file = out / "plan.json"
    if plan_file.exists() and not fresh:
        plan = StoryPlan.model_validate_json(plan_file.read_text())
        log("  script: using existing plan.json (edit it and re-run, or --fresh to rewrite)")
    else:
        plan = (claude_plan(story, cfg, lang, log) if use_ai and cfg["ai"].get("enabled", True) else None) \
            or local_plan(story, cfg, lang)
        plan_file.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    plan = validate(plan)

    log(f"  building {len(plan.scenes)} scenes (voice + visuals)…")
    props = build(plan, cfg, work, log)
    log(f"  length {props['durationInFrames'] / FPS / 60:.1f} min")

    name = slug(plan.title, 50)
    if "edit" in only:
        yt = out / "youtube"
        yt.mkdir(exist_ok=True)
        log("  rendering the documentary…")
        render_video(props, yt / f"{name}.mp4", work, cfg, "long", log)
        (yt / f"{name}.srt").write_text(_srt(props["captions"]), encoding="utf-8")
        chapters = _chapters(plan, props)
        credits = props["_credits"]
        (yt / "metadata.txt").write_text(
            "TITLE OPTIONS\n" + "\n".join(f"- {t}" for t in plan.youtube_titles) +
            "\n\nDESCRIPTION\n" + plan.description +
            ("\n\nCHAPTERS\n" + "\n".join(chapters) if chapters else "") +
            ("\n\nFootage & photos: Pexels (" + ", ".join(credits) + ")" if credits else "") +
            "\n\nTAGS\n" + ", ".join(plan.tags) + "\n", encoding="utf-8")
    if "thumbnails" in only:
        log("  making the thumbnail…")
        render_thumbnail(plan, props, cfg, work, out / "thumbnail.jpg", Stock(cfg, lambda *_: None))
    if "shorts" in only and plan.shorts:
        sd = out / "shorts"
        sd.mkdir(exist_ok=True)
        lines = []
        for k, sh in enumerate(plan.shorts, 1):
            log(f"  short {k}/{len(plan.shorts)}: scenes {sh.start_scene}-{sh.end_scene} “{sh.hook}”")
            f = sd / f"{k:02d}_{slug(sh.title, 40)}.mp4"
            render_video(short_props(props, plan, sh), f, work, cfg, f"short{k}", log)
            lines.append(f"{f.name}\nTITLE: {sh.title}\n{sh.description}\n{' '.join(sh.hashtags)}\n")
        (sd / "posting.txt").write_text("\n".join(lines), encoding="utf-8")
    log(f"✔ done in {time.time() - t0:.0f}s → {out}")
    return out
