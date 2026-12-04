"""YouTube thumbnails and Reels/Shorts covers. Title thumbnails/covers are drawn at output_scale (2 = 4K)
from the sharpest frame at the title moment, AI-upscaled with Apple's built-in super-resolution."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

from . import ff
from .textrender import draw_outlined, fit_font, hex_rgba


def grab_frame(src: Path, t: float, out: Path, width: int = 1920, graph: str | None = None) -> Path | None:
    """One still. `graph` (a filter_complex, e.g. a 360 view) replaces the default scaling."""
    try:
        if graph:
            ff.run(["-ss", f"{max(0, t):.3f}", "-i", src, "-filter_complex", graph, "-frames:v", "1", "-q:v", "2", out])
        else:
            ff.run(["-ss", f"{max(0, t):.3f}", "-i", src, "-map", "0:v:0", "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "2", out])
    except ff.FFmpegError:
        return None
    return out if out.exists() else None


def frame_quality(img: Image.Image) -> float:
    """Sharp, colourful, well-exposed frames score high."""
    g = np.asarray(img.convert("L").resize((320, 180)), dtype=np.float32)
    lap = (np.roll(g, 1, 0) + np.roll(g, -1, 0) + np.roll(g, 1, 1) + np.roll(g, -1, 1) - 4 * g)[1:-1, 1:-1]
    sharp = float(lap.var())
    rgb = np.asarray(img.convert("RGB").resize((320, 180)), dtype=np.float32)
    rg = rgb[..., 0] - rgb[..., 1]
    yb = 0.5 * (rgb[..., 0] + rgb[..., 1]) - rgb[..., 2]
    colour = float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2))
    bright = float(g.mean())
    exposure = 1.0 - min(1.0, abs(bright - 115) / 115)
    return (np.log1p(sharp) * 10 + colour) * (0.3 + 0.7 * exposure)


def _similar(a: Image.Image, b: Image.Image) -> bool:
    x = np.asarray(a.convert("L").resize((32, 18)), dtype=np.float32)
    y = np.asarray(b.convert("L").resize((32, 18)), dtype=np.float32)
    return float(np.abs(x - y).mean()) < 12


def _view_graphs(analysis: dict, cfg: dict | None, w: int, h: int) -> list[str | None]:
    """For 360 footage: still-frame graphs for the road view, the rider view and a tiny planet."""
    if not (cfg and analysis.get("is360")):
        return [None]
    from .insta import view_filter
    pair = analysis["render_is_pair"]
    return [view_filter(cfg, pair, v, w, h) for v in ("road", "road", "rider")]  # never tiny planet


def pick_frames(src: Path, times: list[float], analysis: dict, n: int, work: Path,
                cfg: dict | None = None) -> list[Image.Image]:
    """Sample candidates around suggested times + score peaks, return the n best distinct frames."""
    score = np.array(analysis["score"])
    cands = list(times)
    for p in np.argsort(-score)[:40]:
        if all(abs(p - c) > 4 for c in cands):
            cands.append(float(p))
        if len(cands) >= 16:
            break
    dur = analysis["duration"]
    frames: list[tuple[float, Image.Image]] = []
    work.mkdir(parents=True, exist_ok=True)
    graphs = _view_graphs(analysis, cfg, 1920, 1080)
    if analysis.get("is360"):
        src = Path(analysis["render"])
        cands = cands[:10]  # 360 stills are slow to decode (two 5.7K lenses)
    for i, t in enumerate(cands):
        for dt in ((0.0, 0.6) if len(graphs) == 1 else (0.0,)):
            tt = min(max(0.0, t + dt), max(0.0, dur - 0.1))
            p = grab_frame(src, tt, work / f"cand_{i}_{int(dt * 10)}.jpg", graph=graphs[i % len(graphs)])
            if p:
                im = Image.open(p).convert("RGB")
                bonus = 1.15 if i < len(times) else 1.0  # trust Claude's picks a bit more
                frames.append((frame_quality(im) * bonus, im))
    frames.sort(key=lambda x: -x[0])
    chosen: list[Image.Image] = []
    for _, im in frames:
        if not any(_similar(im, c) for c in chosen):
            chosen.append(im)
        if len(chosen) >= n:
            break
    return chosen


def _cover(img: Image.Image, w: int, h: int, focus_x: float = 0.5) -> Image.Image:
    s = max(w / img.width, h / img.height)
    im = img.resize((int(img.width * s + 0.5), int(img.height * s + 0.5)), Image.LANCZOS)
    x = int((im.width - w) * focus_x)
    y = (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def _grade(img: Image.Image, tc: dict | None = None) -> Image.Image:
    tc = tc or {}
    img = ImageEnhance.Contrast(img).enhance(tc.get("contrast", 1.18))
    img = ImageEnhance.Color(img).enhance(tc.get("saturation", 1.35))
    img = ImageEnhance.Sharpness(img).enhance(1.4)
    # vignette
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    mask = np.clip(1.0 - 0.45 * np.clip(d - 0.55, 0, 1) ** 1.5, 0, 1)
    arr = np.asarray(img, dtype=np.float32) * mask[..., None]
    return Image.fromarray(arr.clip(0, 255).astype(np.uint8))


def _paste_png(base: Image.Image, path: Path, box_h: int, anchor: str) -> None:
    try:
        ov = Image.open(path).convert("RGBA")
    except OSError:
        return
    s = box_h / ov.height
    ov = ov.resize((int(ov.width * s), box_h), Image.LANCZOS)
    W, H = base.size
    if anchor == "br":
        pos = (W - ov.width - int(W * 0.02), H - ov.height)
    else:
        pos = (int(W * 0.025), int(H * 0.035))
    glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    glow.paste((255, 255, 255, 255), pos, ov.split()[3])
    glow = glow.filter(ImageFilter.GaussianBlur(10))
    base.alpha_composite(glow)
    base.alpha_composite(ov, pos)


def _edge_glow(img: Image.Image, colour: str, strength: float = 0.55) -> Image.Image:
    """Coloured light bleeding in from the left and right edges (cinematic console-ad look)."""
    W, H = img.size
    x = np.linspace(0, 1, W)
    side = np.maximum(np.clip(1 - x / 0.22, 0, 1), np.clip((x - 0.78) / 0.22, 0, 1)) ** 1.8
    y = np.linspace(0, 1, H)[:, None]
    mask = side[None, :] * (0.55 + 0.45 * y)  # a little stronger towards the bottom
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    c = np.array(hex_rgba(colour)[:3], dtype=np.float32)
    # screen blend: brightens darks with the glow colour but never blows out highlights
    glow = c[None, None, :] * (mask[..., None] * strength)
    out = 255 - (255 - rgb) * (255 - glow) / 255
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def _load_png(path: Path) -> Image.Image | None:
    try:
        return Image.open(path).convert("RGBA")
    except OSError:
        return None


def _brand_corners(img: Image.Image, cfg: dict, right_scale: float | None = None) -> None:
    """Top-left banner flush to the corner, top-right logo with a soft shadow."""
    tc = cfg["thumbnail"]
    root = Path(cfg["_root"])
    W, H = img.size
    vertical = H > W
    # Shorts/Reels: keep the logos a little below the very top (Shorts player icons),
    # but not too low (user 2026-11-23: 13.5% was "too low")
    top = int(H * 0.06) if vertical else 0
    # Shorts/Reels covers can drop the left banner (user 2026-11-23: no PS5 on covers, GTA VI logo only)
    show_left = tc.get("corner_left") and (not vertical or tc.get("corner_left_vertical", True))
    left = _load_png(root / tc["corner_left"]) if show_left else None
    if left:
        w = int(W * (0.66 if vertical else 0.38))
        left = left.resize((w, int(left.height * w / left.width)), Image.LANCZOS)
        img.alpha_composite(left, (0, top))
    right = _load_png(root / tc["corner_right"]) if tc.get("corner_right") else None
    if right:
        w = int(W * (right_scale or (tc.get("corner_right_vertical", 0.30) if vertical else 0.18)))
        right = right.resize((w, int(right.height * w / right.width)), Image.LANCZOS)
        pos = (W - w - int(W * 0.03 if vertical else W * 0.018), top + int(H * 0.012) if vertical else int(H * 0.037))
        # dark glow behind the logo so it stays clearly visible on bright frames (user request)
        a = right.split()[3].filter(ImageFilter.MaxFilter(max(3, (w // 23) | 1)))
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        glow.paste((0, 0, 0, 230), pos, a)
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(max(4, w // 16))))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(max(2, w // 43))))
        img.alpha_composite(right, pos)


def compose_brand(frame: Image.Image, text: str | None, size: tuple[int, int], cfg: dict) -> Image.Image:
    """Clean cinematic frame + corner branding (e.g. PS5 banner / GTA VI logo), optional caption."""
    W, H = size
    tc = cfg["thumbnail"]
    img = _grade(_cover(frame, W, H), tc)
    if tc.get("edge_glow"):
        img = _edge_glow(img, tc["edge_glow"])
    img = img.convert("RGBA")
    _brand_corners(img, cfg)
    if text:
        # bottom caption band, kept away from the corner logos
        band_h = int(H * (0.22 if not H > W else 0.16))
        grad = (np.clip((np.linspace(0, 1, H) - (1 - band_h / H * 1.6)) / (band_h / H * 1.6), 0, 1) * 0.8)
        shade = Image.fromarray((np.repeat(grad[:, None], W, 1) * 255).astype(np.uint8))
        img.alpha_composite(Image.merge("RGBA", [Image.new("L", (W, H), 0)] * 3 + [shade]))
        f, lines, lh = fit_font(text.upper(), tc["font"], int(W * 0.9), band_h, max_lines=2, start=150)
        y = H - int(H * 0.04) - lh * len(lines)
        colours = [hex_rgba(c) for c in tc["colors"]] or [(255, 255, 255, 255)]
        for i, line in enumerate(lines):
            draw_outlined(img, (W // 2, y + i * lh), line, f, fill=colours[0] if i == 0 else (255, 255, 255, 255),
                          stroke=max(5, f.size // 12), shadow=max(5, f.size // 14), anchor="ma")
    return img.convert("RGB")


def compose(frame: Image.Image, text: str, size: tuple[int, int], cfg: dict, variant: int = 0) -> Image.Image:
    W, H = size
    tc = cfg["thumbnail"]
    root = Path(cfg["_root"])
    vertical = H > W
    if tc.get("style") == "brand":
        show = text if (vertical and tc.get("brand_text_on_covers", True)) or tc.get("brand_text") else None
        return compose_brand(frame, show, size, cfg)
    text_left = variant % 2 == 0
    img = _grade(_cover(frame, W, H, focus_x=0.5 if vertical else (0.65 if text_left else 0.35))).convert("RGBA")

    # darken behind the text so it pops
    grad = np.zeros((H, W), dtype=np.float32)
    if vertical:
        grad += np.clip(1 - np.linspace(0, 1, H)[:, None] / 0.45, 0, 1) * 0.75
    else:
        ramp = np.clip(1 - np.linspace(0, 1, W) / 0.6, 0, 1)
        grad += (ramp if text_left else ramp[::-1])[None, :] * 0.7
    shade = Image.fromarray((grad * 255).astype(np.uint8))
    img.alpha_composite(Image.merge("RGBA", [Image.new("L", (W, H), 0)] * 3 + [shade]))

    if tc.get("overlay_image"):
        _paste_png(img, root / tc["overlay_image"], int(H * (0.55 if vertical else 0.92)), "br")
    if tc.get("logo"):
        _paste_png(img, root / tc["logo"], int(H * 0.12 if not vertical else H * 0.06), "tl")

    colors = [hex_rgba(c) for c in tc["colors"]] or [(255, 225, 0, 255)]
    primary = colors[variant % len(colors)]
    secondary = (255, 255, 255, 255) if primary[:3] != (255, 255, 255) else colors[0]
    if vertical:
        box = (60, int(H * 0.07), W - 120, int(H * 0.28))
    else:
        bw = int(W * 0.58)
        box = (int(W * 0.04) if text_left else W - bw - int(W * 0.04), int(H * 0.08), bw, int(H * 0.84))
    f, lines, lh = fit_font(text.upper(), tc["font"], box[2], box[3], max_lines=3, start=260 if not vertical else 200)
    total = lh * len(lines)
    y = box[1] + (box[3] - total) // 2 if not vertical else box[1]
    for i, line in enumerate(lines):
        x = box[0] + box[2] // 2 if vertical else (box[0] if text_left else box[0] + box[2])
        anchor = "ma" if vertical else ("la" if text_left else "ra")
        draw_outlined(img, (x, y + i * lh), line, f, fill=primary if i % 2 == 0 else secondary,
                      stroke=max(6, f.size // 10), shadow=max(6, f.size // 14), anchor=anchor)
    return img.convert("RGB")


def make_thumbnails(src: Path, analysis: dict, texts: list[str], times: list[float], cfg: dict,
                    out_dir: Path, work: Path) -> list[Path]:
    n = cfg["thumbnail"]["count"]
    frames = pick_frames(src, times, analysis, n, work / "frames", cfg)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    texts = texts or [cfg["thumbnail"]["default_text"]]
    for i, fr in enumerate(frames):
        img = compose(fr, texts[i % len(texts)], (1280, 720), cfg, variant=i)
        p = out_dir / f"thumbnail_{i + 1}.jpg"
        img.save(p, quality=92)  # YouTube limit is 2 MB; 1280x720 q92 is ~300-600 KB
        paths.append(p)
    return paths


def make_cover(src: Path, clip, analysis: dict, cfg: dict, out: Path, work: Path) -> Path | None:
    score = analysis["score"]
    s, e = int(clip.start), max(int(clip.start) + 1, int(clip.end))
    window = score[s:e] or [0]
    peak = s + int(np.argmax(window))
    work.mkdir(parents=True, exist_ok=True)
    best = None
    for i, t in enumerate({peak - 1.0, peak - 0.3, peak + 0.4, (clip.start + clip.end) / 2}):
        t = min(max(clip.start, t), clip.end - 0.1)
        if analysis.get("is360"):
            from .insta import view_filter
            p = grab_frame(Path(analysis["render"]), t, work / f"cover_cand_{i}.jpg",
                           graph=view_filter(cfg, analysis["render_is_pair"], "road", 1080, 1920))
        else:
            p = grab_frame(src, t, work / f"cover_cand_{i}.jpg")
        if p:
            im = Image.open(p).convert("RGB")
            q = frame_quality(im)
            if best is None or q > best[0]:
                best = (q, im)
    if best is None:
        return None
    compose(best[1], clip.hook, (1080, 1920), cfg).save(out, quality=92)
    return out


# ================================================================ title-based thumbnails (user rules, 2026-11-23)
# Clean, no random text: the words come only from the video's title (plan.thumbnail_text or titles[0]) and
# every frame comes from the moment the title is about (plan.hero_time), never from a random peak.
# Look: big 2-line Impact title (line 1 white, key words yellow), no chips; HUD blurred; PS5 banner +
# GTA VI logo drawn last over a dark glow; small/far subjects get zoom + spotlight + red circle + arrow.

import re as _re

from PIL import ImageDraw, ImageFont

IMPACT = "/System/Library/Fonts/Supplemental/Impact.ttf"
WHITE, YELLOW, RED = (255, 255, 255, 255), (255, 225, 0, 255), (255, 40, 40, 255)
_FILLER = {"a", "an", "the", "my", "i", "this", "is", "in", "on", "at", "of", "for", "to", "and", "with", "from",
           "it", "its", "it's", "how", "why", "what", "when", "you", "your", "me", "we", "our"}


def title_lines(text: str, title: str | None, cfg: dict) -> list[str] | None:
    """2 lines for the thumbnail: plan.thumbnail_text ('LINE ONE|LINE TWO'), else words from the title."""
    t = (text or "").strip()
    if t.upper() == "NONE":
        return None
    if t:
        return [x.strip().upper() for x in t.split("|") if x.strip()][:2] or None
    if not title:
        return None
    game = cfg["channel"].get("game", "")
    title = _re.sub(r"\(.*?\)|\[.*?\]", " ", title)
    for g in sorted({game, "GTA VI", "GTA 6", "GTA6", "GTA"} - {""}, key=len, reverse=True):  # longest first
        if g:
            title = _re.sub(rf"(?i)\b(in\s+)?{_re.escape(g)}\b\s*[:\-–—|]?", " ", title)
    words = _re.findall(r"[A-Za-z0-9'’!?+&-]+", title)
    core = [w for w in words if w.lower() not in _FILLER] or words
    plain = [w for w in core if w.lower() not in _HYPE]
    core = (plain if len(plain) >= 2 else core)[:5]
    return _balance([w.upper() for w in core])


_HYPE = {"insane", "crazy", "epic", "unreal", "huge", "best", "ultimate", "amazing", "wild", "craziest", "biggest"}


def _balance(words: list[str], first_longer: bool = False) -> list[str] | None:
    """Split into 2 lines of similar length. Default: line 1 a bit shorter (key words big on line 2).
    first_longer: line 1 the longer one, like the user's cover reference "LOSING THE / COPS"
    (unless line 2 would be a tiny scrap like "IT…")."""
    if not words:
        return None
    if len(words) == 1:
        return words
    L = lambda ws: len(" ".join(ws))
    cuts = range(1, len(words))
    if first_longer:
        ok = [i for i in cuts if L(words[:i]) >= L(words[i:]) and L(words[i:]) > 3]
        if ok:
            k = min(ok, key=lambda i: L(words[:i]) - L(words[i:]))
            return [" ".join(words[:k]), " ".join(words[k:])]
    k = min(cuts, key=lambda i: (abs(L(words[:i]) - L(words[i:])), L(words[:i]) > L(words[i:])))
    return [" ".join(words[:k]), " ".join(words[k:])]


def _hud_present(img: Image.Image, reg) -> bool:
    """HUD (minimap, tips, money) = white text/icons on a dark backing. Measured at 960 px wide:
    gameplay frames score >= 0.1 per mille in the box, cutscenes (no HUD) 0."""
    small = img.convert("L").resize((960, int(960 * img.height / img.width)))
    W, H = small.size
    box = small.crop((int(reg[0] * W), int(reg[1] * H), int(reg[2] * W), int(reg[3] * H)))
    a = np.asarray(box, dtype=np.int16)
    dark = np.asarray(box.filter(ImageFilter.MinFilter(5)), dtype=np.int16)
    return float(((a > 190) & (dark < 90)).mean()) * 1000 >= 0.1


def blur_hud(img: Image.Image, cfg: dict) -> Image.Image:
    """Feathered blur over HUD areas (minimap, money, tip boxes) listed in thumbnail.hud_regions (0-1 boxes)."""
    regions = cfg["thumbnail"].get("hud_regions") or []
    if not regions:
        return img
    W, H = img.size
    regions = [r for r in regions if _hud_present(img, r)]  # cutscenes have no HUD: never blur faces/people
    if not regions:
        return img
    soft = img.filter(ImageFilter.GaussianBlur(W / 70)).filter(ImageFilter.GaussianBlur(W / 70))
    mask = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(mask)
    for x0, y0, x1, y1 in regions:
        d.rounded_rectangle([x0 * W, y0 * H, x1 * W, y1 * H], radius=int(W / 50), fill=255)
    return Image.composite(soft, img, mask.filter(ImageFilter.GaussianBlur(W / 90)))


NATIVE = Path(__file__).parent / "native"
_SR_STATE: dict = {}


def _vlsr(log=print) -> Path | None:
    """Apple's built-in AI super-resolution tool (native/vlsr.swift), built on first use. None = not available."""
    if "exe" in _SR_STATE:
        return _SR_STATE["exe"]
    src, exe = NATIVE / "vlsr.swift", NATIVE / "bin" / "vlsr"
    ok = None
    try:
        if not (exe.exists() and exe.stat().st_mtime >= src.stat().st_mtime):
            swiftc = shutil.which("swiftc")
            if swiftc:
                exe.parent.mkdir(exist_ok=True)
                subprocess.run([swiftc, "-O", str(src), "-o", str(exe)], capture_output=True, check=True)
        if exe.exists():
            st = subprocess.run([str(exe), "--status"], capture_output=True, text=True, timeout=60).stdout.strip()
            if st == "download-required":  # one-time system model download (managed by macOS)
                log("  thumbnails: downloading Apple's upscaler model (one time)…")
                st = subprocess.run([str(exe), "--download"], capture_output=True, text=True, timeout=1800).stdout.strip()
            ok = exe if st == "ready" else None
            if not ok:
                log(f"  ! Apple upscaler not available ({st or 'error'}) — thumbnails use normal scaling")
    except (subprocess.SubprocessError, OSError) as e:
        log(f"  ! Apple upscaler not available ({e.__class__.__name__}) — thumbnails use normal scaling")
    _SR_STATE["exe"] = ok
    return ok


def upscale(img: Image.Image, work: Path, key: str, cfg: dict, log=print) -> Image.Image:
    """4x AI upscale (Apple VTSuperResolutionScaler) so zoomed thumbnails get real detail, cached in work/."""
    if not cfg["thumbnail"].get("ai_upscale", True) or max(img.size) > 1920:
        return img
    out = work / f"sr_{key}.png"
    if out.exists():
        return Image.open(out).convert("RGB")
    exe = _vlsr(log)
    if not exe:
        return img
    inp = work / f"sr_{key}_in.png"
    img.save(inp)
    r = subprocess.run([str(exe), str(inp), str(out)], capture_output=True, text=True, timeout=300)
    inp.unlink(missing_ok=True)
    if r.returncode or not out.exists():
        log(f"  ! upscale failed: {r.stderr.strip()[-200:]}")
        return img
    return Image.open(out).convert("RGB")


def _scan(src: Path, t0: float, dur: float) -> tuple[list[np.ndarray], float]:
    """Every frame in [t0, t0+dur] as small 320x180 RGB arrays (one fast ffmpeg pass), and the fps."""
    info = ff.probe(src)
    fps = info.fps or 60.0
    r = subprocess.run([ff.FFMPEG, "-v", "error", "-ss", f"{t0:.3f}", "-i", str(src), "-t", f"{dur:.3f}", "-map", "0:v:0",
                        "-vf", "scale=320:180", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    n = len(r.stdout) // (320 * 180 * 3)
    return [np.frombuffer(r.stdout, np.uint8, 320 * 180 * 3, i * 320 * 180 * 3).reshape(180, 320, 3) for i in range(n)], fps


def quality_curve(src: Path, work: Path) -> list[float]:
    """frame_quality() for one frame per second of the whole video (cached in work/quality.json).
    Lets the planner choose thumbnails/covers by how sharp + bright the picture is, not how loud it is."""
    work.mkdir(parents=True, exist_ok=True)
    st = Path(src).stat()
    key = f"q2:{Path(src).name}:{st.st_size}"  # bump when the scoring changes
    cache = work / "quality.json"
    if cache.exists():
        c = json.loads(cache.read_text())
        if c.get("key") == key:
            return c["q"]
    r = subprocess.run([ff.FFMPEG, "-v", "error", "-i", str(src), "-map", "0:v:0", "-vf", "fps=1,scale=320:180",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    n = len(r.stdout) // (320 * 180 * 3)
    q = []
    for i in range(n):
        a = np.frombuffer(r.stdout, np.uint8, 320 * 180 * 3, i * 320 * 180 * 3).reshape(180, 320, 3)
        g = a.mean(axis=2)
        # near-black / washed-out (fades, loading, menus) are never thumbnails
        if g.mean() < 25 or g.mean() > 235:
            q.append(0.0)
            continue
        gf = g.astype(np.float32)
        grad = np.abs(np.diff(gf, axis=1))[:-1] + np.abs(np.diff(gf, axis=0))[:, :-1]
        flat = float((grad < 0.5).mean())  # map / pause menus are big perfectly flat panels (>0.45; gameplay ≤0.3)
        q.append(round(frame_quality(Image.fromarray(a)) * (0.2 if flat > 0.45 else 1.0), 2))
    cache.write_text(json.dumps({"key": key, "q": q}))
    return q


def brighten(im: Image.Image, cfg: dict) -> Image.Image:
    """Bright, punchy picture like the Jason's House thumbnail (user 2026-11-24 picked "D: brighter +
    punchier"): levels stretch + midtone lift to a target brightness, a little contrast and colour.
    The same global adjustment on the whole frame: no AI, nothing face-specific."""
    tc = cfg["thumbnail"]
    if not tc.get("brighten", True):
        return im
    a = np.asarray(im.convert("RGB"), np.float32)
    g = a.mean(2)
    lo, hi = np.percentile(g, 0.5), np.percentile(g, 99.7)
    a = np.clip((a - lo) / max(1.0, hi - lo), 0, 1)
    m = float(a.mean())
    if 1e-3 < m < tc.get("brighten_target", 128) / 255:  # only lift dark frames, never darken bright ones
        a = a ** (np.log(tc.get("brighten_target", 128) / 255) / np.log(m))
    out = Image.fromarray((a * 255).clip(0, 255).astype(np.uint8))
    out = ImageEnhance.Contrast(out).enhance(tc.get("brighten_contrast", 1.15))
    return ImageEnhance.Color(out).enhance(tc.get("brighten_colour", 1.08))


def hero_frame(src: Path, t: float, analysis: dict, cfg: dict, work: Path, span: float = 1.0) -> Image.Image | None:
    """Sharpest frame within ±span s of the title moment (never a random part of the video): every frame is
    scored (motion blur loses), the winner is grabbed losslessly at full size, HUD-blurred and AI-upscaled."""
    work.mkdir(parents=True, exist_ok=True)
    dur = analysis["duration"]
    t0 = max(0.0, t - span)
    t1 = min(max(0.0, dur - 0.05), t + span)
    small, fps = _scan(src, t0, max(0.05, t1 - t0))
    if not small:
        return None
    scores = [frame_quality(Image.fromarray(a)) * (1.0 - 0.08 * abs(t0 + i / fps - t)) for i, a in enumerate(small)]
    i = int(np.argmax(scores))
    p = work / f"hero_{i:03}.png"
    try:
        ff.run(["-ss", f"{t0:.3f}", "-i", src, "-map", "0:v:0", "-vf", f"select=eq(n\\,{i})", "-frames:v", "1",
                "-fps_mode", "passthrough", p])
    except ff.FFmpegError:
        return None
    if not p.exists():
        return None
    im = Image.open(p).convert("RGB")
    if im.width > 1920:
        im = im.resize((1920, int(im.height * 1920 / im.width)), Image.LANCZOS)
    im = brighten(im, cfg)
    im = blur_hud(im, cfg)
    regions = json.dumps(cfg["thumbnail"].get("hud_regions") or [])
    st = Path(src).stat()
    key = hashlib.sha1(f"hud2:{Path(src).name}:{st.st_size}:{t0 + i / fps:.3f}:{regions}".encode()).hexdigest()[:12]
    return upscale(im, work, key, cfg)


def _zoom(fr: Image.Image, size: tuple[int, int], zoom: float, xy, place) -> tuple[Image.Image, tuple[float, float]]:
    """Crop (zoom x, matching the output aspect) so the subject at xy (0-1) lands at place (0-1)."""
    W, H = size
    s = max(W / fr.width, H / fr.height)
    cw, ch = W / s / zoom, H / s / zoom
    sx, sy = xy[0] * fr.width, xy[1] * fr.height
    x0 = min(max(sx - place[0] * cw, 0), fr.width - cw)
    y0 = min(max(sy - place[1] * ch, 0), fr.height - ch)
    out = fr.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((W, H), Image.LANCZOS)
    if fr.width > 1920:  # AI-upscaled frame: real detail, crisp it up gently at the output size
        out = out.filter(ImageFilter.UnsharpMask(radius=max(1.0, W / 1400), percent=110, threshold=2))
    # no extra sharpening on plain frames: keep the original game look (user 2026-11-24, "B: original, no AI")
    return out, ((sx - x0) * W / cw, (sy - y0) * H / ch)


def _spot(img: Image.Image, c, r_in: float, r_out: float, dark: float = 0.55, k: float = 1.0) -> None:
    W, H = img.size
    yy, xx = np.mgrid[0:H, 0:W]
    a = np.clip((np.hypot(xx - c[0], yy - c[1]) - r_in) / (r_out - r_in), 0, 1)
    m = Image.fromarray((a * 255).astype(np.uint8))
    lit = ImageEnhance.Contrast(ImageEnhance.Brightness(img).enhance(1.4)).enhance(1.15)
    img.paste(Image.composite(img, lit, m))
    img.paste(Image.composite(img.filter(ImageFilter.GaussianBlur(7 * k)), img, m))
    img.alpha_composite(Image.merge("RGBA", [Image.new("L", (W, H), 0)] * 3 + [m.point(lambda v: int(v * dark))]))


def _ring(img: Image.Image, c, r: float, width: int, k: float = 1.0) -> None:
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    box = [c[0] - r, c[1] - r, c[0] + r, c[1] + r]
    d.ellipse(box, outline=(0, 0, 0, 200), width=width + int(8 * k))
    d.ellipse(box, outline=RED, width=width)
    img.alpha_composite(lay)


def _arrow(img: Image.Image, tail, head, w: int, k: float = 1.0) -> None:
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    v = np.subtract(head, tail)
    u = v / np.hypot(*v)
    n = np.array([-u[1], u[0]])
    base = np.array(head) - u * w * 3
    for col, extra in (((0, 0, 0, 200), int(8 * k)), (RED, 0)):
        d.line([tuple(tail), tuple(base)], fill=col, width=w + extra)
        d.polygon([tuple(np.array(head) + u * extra), tuple(base + n * (w * 1.8 + extra)),
                   tuple(base - n * (w * 1.8 + extra))], fill=col)
    img.alpha_composite(lay)


def _shade(img: Image.Image, side: str, start: float = 0.5, strength: float = 0.75) -> None:
    W, H = img.size
    if side in ("left", "right"):
        x = np.linspace(0, 1, W)
        x = x if side == "right" else x[::-1]
        a = np.clip((x - start) / (1 - start), 0, 1) ** 0.9 * strength
        m = np.repeat(a[None, :], H, 0)
    else:  # bottom
        y = np.linspace(0, 1, H)
        a = np.clip((y - start) / (1 - start), 0, 1) * strength
        m = np.repeat(a[:, None], W, 1)
    img.alpha_composite(Image.merge("RGBA", [Image.new("L", (W, H), 0)] * 3
                                    + [Image.fromarray((m * 255).astype(np.uint8))]))


def _title(img: Image.Image, lines: list[str], x: int, y: int, max_w: int, sizes: list[int], anchor: str,
           cols: list | None = None) -> int:
    """Impact title: line 1 white, last line (the key words) yellow. Shrinks to fit max_w. Returns bottom y."""
    d = ImageDraw.Draw(img)
    cols = cols or ([YELLOW] if len(lines) == 1 else [WHITE, YELLOW])
    for line, col, sz in zip(lines, cols, sizes if len(lines) > 1 else [max(sizes)]):
        f = ImageFont.truetype(IMPACT, sz)
        while d.textlength(line, font=f) > max_w and sz > 40:
            sz -= 6
            f = ImageFont.truetype(IMPACT, sz)
        draw_outlined(img, (x, y), line, f, fill=col, stroke=max(8, sz // 11), shadow=max(8, sz // 13), anchor=anchor)
        y += int(sz * 1.0)
    return y


# Per-option design settings, changed by the one-click fixes in the VideoLab Library and kept in
# <output>/design.json so every re-render (and the pipeline) uses them:
#   {"thumbs": {"order": [1, 2, 3], "tweaks": {"2": {"text_scale": 1.15, ...}}},
#    "covers": {"01_wait-for-it": {"order": [...], "tweaks": {...}}}}
# order[k-1] = which option is saved as file k (file 1 = the main one).
TWEAK_DEFAULT = {"text_scale": 1.0, "text_dy": 0.0, "zoom": 1.0, "pointer": None, "dt": 0.0}


def _k(cfg: dict) -> float:
    """Output scale for title thumbnails/covers: 2 = 3840x2160 thumbnails, 2160x3840 covers (layout grid x2)."""
    return float(cfg["thumbnail"].get("output_scale", 2))


def save_jpg(img: Image.Image, path: Path, max_bytes: int = 1_950_000) -> None:
    """Best JPEG quality that stays under YouTube's 2 MB thumbnail limit (4:4:4 colour, no smearing on red/yellow)."""
    import io
    for q in (95, 93, 91, 89, 87, 85, 82, 79, 75):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, subsampling=0 if q >= 89 else 2, optimize=True)
        if buf.tell() <= max_bytes:
            break
    path.write_bytes(buf.getvalue())


def _tw(t: dict | None) -> dict:
    return {**TWEAK_DEFAULT, **(t or {})}


def _thumb_specs(hero_xy, hero_small):
    # zoom, subject placement, text side, spotlight, circle+arrow
    return [
        ((2.0 if hero_small else 1.25) if hero_xy else 1.0, (0.33, 0.55), "right", bool(hero_xy) and hero_small, False),
        ((2.6 if hero_small else 1.6) if hero_xy else 1.3, (0.33, 0.56), "right", bool(hero_xy), False),
        (1.35 if hero_xy else 1.12, (0.64, 0.55), "left", bool(hero_xy), bool(hero_xy) and hero_small),
    ]


def _cover_specs(hero_xy, hero_small):
    """3 cover options (user 2026-11-23: "1 as previous, 1 like this [reference], 1 with red circle"):
    1 full-frame, title at the top under the GTA VI logo; 2 the Short's own look (blurred background,
    game strip in the middle, small logo); 3 full-frame with spotlight + red circle + arrow on the action."""
    small = bool(hero_xy) and hero_small
    return [  # zoom, subject placement, layout, spotlight, circle+arrow
        (1.3 if small else 1.15, (0.5, 0.64), "full", False, False),
        (1.0, (0.5, 0.5), "strip", False, False),
        ((1.6 if small else 1.25) if hero_xy else 1.15, (0.5, 0.62), "full", bool(hero_xy), bool(hero_xy)),
    ]


def title_thumbnail(frame: Image.Image, lines: list[str] | None, cfg: dict, option: int, hero_xy=None,
                    hero_small: bool = False, tweak: dict | None = None) -> Image.Image:
    """One option (1 main text right, 2 close-up, 3 wide text left) with its saved tweaks. Laid out on a
    1920x1080 grid and drawn at output_scale (2 = 3840x2160)."""
    k = _k(cfg)
    W, H = int(1920 * k), int(1080 * k)
    tw = _tw(tweak)
    zoom, place, side, spot, point = _thumb_specs(hero_xy, hero_small)[option - 1]
    zoom = max(1.0, zoom * tw["zoom"])
    # red circle + arrow only when asked for (user 2026-11-23: "don't make red circle unnecessarily, ask me"):
    # config thumbnail.circle: true, or the one-click "Circle + arrow on/off" fix for that option
    point = (point and bool(cfg["thumbnail"].get("circle", False))) if tw["pointer"] is None else tw["pointer"]
    fr, c = _zoom(frame, (W, H), zoom, hero_xy or (0.5, 0.55), place)
    img = compose_brand(fr, None, (W, H), cfg).convert("RGBA")
    if spot:
        r = (170 * (zoom / 1.3) if hero_small else 300) * k
        _spot(img, c, r, r * 3.2, 0.5, k)
    if point:
        _ring(img, c, 105 * k, int(12 * k), k)
        _arrow(img, (c[0] - 470 * k if side == "left" else c[0] + 470 * k, c[1] + 300 * k),
               (c[0] - 110 * k if side == "left" else c[0] + 110 * k, c[1] + 75 * k), int(22 * k), k)
    if lines:
        _shade(img, side, 0.5 if side == "right" else 0.45, 0.75)
        x = int(W - 70 * k) if side == "right" else int(70 * k)
        sz = [int(150 * k * tw["text_scale"]), int(170 * k * tw["text_scale"])]
        top = (300 if side == "right" else 210) * k  # right-side text must stay under the GTA VI logo
        y = int(min(max(330 * k + tw["text_dy"] * H, top), H - 2.2 * sz[1]))
        _title(img, lines, x, y, int(W * 0.5 * max(1.0, tw["text_scale"])), sz, "ra" if side == "right" else "la")
    _brand_corners(img, cfg)  # PS5 banner + GTA VI logo always last and clearly visible
    return img.convert("RGB")


def title_thumbnails(frame: Image.Image, lines: list[str] | None, cfg: dict, hero_xy=None,
                     hero_small: bool = False) -> list[Image.Image]:
    return [title_thumbnail(frame, lines, cfg, k, hero_xy, hero_small) for k in (1, 2, 3)]


def _full_cover(frame, lines, cfg, hero_xy, small, zoom, place, spot, point, tw) -> Image.Image:
    """Full-frame vertical cover: title at the top under the GTA VI logo, subject in the lower part."""
    k = _k(cfg)
    W, H = int(1080 * k), int(1920 * k)
    tc = cfg["thumbnail"]
    fr, c = _zoom(frame, (W, H), zoom, hero_xy or (0.5, 0.5), place)
    img = _grade(_cover(fr, W, H), tc).convert("RGBA")
    if spot:
        r = (190 * (zoom / 1.15) if small else 330) * k
        _spot(img, c, r, r * 3.6, 0.5, k)
    if point:  # small subject: tight circle; a person/face close up: a face-sized circle around it
        rr = (125 if small else 215) * k
        _ring(img, c, rr, int(13 * k), k)
        _arrow(img, (c[0] + rr * 2.64, c[1] + rr * 2.64), (c[0] + rr * 0.76, c[1] + rr * 0.96), int(24 * k), k)
    if lines:
        top = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        _shade(top, "bottom", 0.45, 0.8)
        img.alpha_composite(top.transpose(Image.FLIP_TOP_BOTTOM))
        sz = int(180 * k * tw["text_scale"])
        y = int(min(max(440 * k + tw["text_dy"] * H, 400 * k), 1700 * k - 2 * sz))  # under the logo, inside the 3:4 area
        _title(img, lines, W // 2, y, int(W * 0.88), [sz, sz], "ma")
    _brand_corners(img, cfg, right_scale=0.30)  # full-size GTA VI logo, no PS5 banner
    return img.convert("RGB")


COVER_STRIP_TOP = 660  # strip a little lower than in the Short, to make room for the logo + 2-line title


def title_cover_option(frame: Image.Image, lines: list[str] | None, cfg: dict, option: int, hero_xy=None,
                       hero_small: bool = False, tweak: dict | None = None) -> Image.Image:
    """One vertical cover option (1080x1920 grid, drawn at output_scale) with its saved tweaks."""
    k = _k(cfg)
    W, H = int(1080 * k), int(1920 * k)
    tw = _tw(tweak)
    small = bool(hero_xy) and hero_small
    zoom, place, layout, spot, point = _cover_specs(hero_xy, hero_small)[option - 1]
    zoom = max(1.0, zoom * tw["zoom"])
    # red circle + arrow only when asked for (user 2026-11-23: "don't make red circle unnecessarily, ask me"):
    # config thumbnail.circle: true, or the one-click "Circle + arrow on/off" fix for that option
    point = (point and bool(cfg["thumbnail"].get("circle", False))) if tw["pointer"] is None else tw["pointer"]
    if layout == "full":
        return _full_cover(frame, lines, cfg, hero_xy, small, zoom, place, spot, point, tw)
    zs = float(cfg["shorts"].get("zoom", 1.25))
    # background: the same frame, blurred and darkened (as in shorts.py's blur layout)
    bg = _cover(frame, W // 4, H // 4).filter(ImageFilter.GaussianBlur(10 * k)).resize((W, H), Image.BILINEAR)
    bg = Image.fromarray(np.clip(np.asarray(bg, dtype=np.float32) - 30, 0, 255).astype(np.uint8))
    img = ImageEnhance.Color(bg).enhance(1.15).convert("RGBA")
    # the game picture as a strip (natural colours, like the video)
    sh = int(W * zs * 1080 / 1920) // 2 * 2
    strip, c = _zoom(frame, (W, sh), zs * zoom, hero_xy or (0.5, 0.5), place)
    tc = cfg["thumbnail"]
    strip = ImageEnhance.Color(ImageEnhance.Contrast(strip).enhance(tc.get("contrast", 1.0))).enhance(
        tc.get("saturation", 1.0)).convert("RGBA")
    if spot:
        r = (55 if small else 160) * zoom * k
        _spot(strip, c, r, r * 3.4, 0.45, k)
    if point:
        rr = (62 * min(zoom, 1.8) if small else 120) * k
        _ring(strip, c, rr, int(10 * k), k)
        _arrow(strip, (c[0] + 300 * k, c[1] + 230 * k), (c[0] + rr * 0.95, c[1] + rr * 0.75), int(18 * k), k)
    top = int(COVER_STRIP_TOP * k)
    img.alpha_composite(strip, (0, top))
    if lines:
        # line 1 yellow, line 2 white (the Short's hook colours), big Impact, under the small logo
        cols = [hex_rgba(x) for x in (tc.get("colors") or ["#FFE100", "#FFFFFF"])[:2]]
        if len(lines) == 1:
            cols = cols[:1]
        # the title must stay in the blurred band above the game strip (never over the picture):
        # draw it on its own layer, measure the real ink (outline + shadow) and shrink until it fits
        band_top, band_bot = int(330 * k), top - int(36 * k)  # under the small logo .. gap above the strip
        sz = int(168 * k * tw["text_scale"])
        while True:
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            _title(lay, lines, W // 2, 0, int(W * 0.9), [sz, sz], "ma", cols)
            bb = lay.getbbox() or (0, 0, W, 1)
            if bb[3] - bb[1] <= band_bot - band_top or sz <= 70 * k:
                break
            sz -= int(6 * k)
        h_ink = bb[3] - bb[1]
        y = (band_top + band_bot - h_ink) / 2 + tw["text_dy"] * H     # centred in the band (+ "text up/down")
        y = int(min(max(y, band_top - 40 * k), band_bot - h_ink))     # never into the strip
        img.alpha_composite(lay.crop((0, bb[1], W, bb[3])), (0, y))
    _brand_corners(img, cfg)  # GTA VI logo (small) top-right; no PS5 banner on vertical covers
    return img.convert("RGB")


def title_covers(frame: Image.Image, lines: list[str] | None, cfg: dict, hero_xy=None,
                 hero_small: bool = False) -> list[Image.Image]:
    return [title_cover_option(frame, lines, cfg, k, hero_xy, hero_small) for k in (1, 2, 3)]


def title_cover(frame: Image.Image, lines: list[str] | None, cfg: dict, hero_xy=None,
                hero_small: bool = False) -> Image.Image:
    return title_cover_option(frame, lines, cfg, 1, hero_xy, hero_small)


def load_design(out: Path) -> dict:
    p = out / "design.json"
    try:
        return json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        return {}


def save_design(out: Path, d: dict) -> None:
    (out / "design.json").write_text(json.dumps(d, indent=1))


def _unit(d: dict) -> tuple[list[int], dict]:
    order = d.get("order") or [1, 2, 3]
    return order, d.get("tweaks") or {}


class _Frames:
    """Hero frames by time offset (a fix like 'later frame' moves the moment by ±0.5 s)."""

    def __init__(self, src, t, analysis, cfg, work, span):
        self.args, self.cache = (src, t, analysis, cfg, work, span), {}

    def get(self, dt: float):
        src, t, analysis, cfg, work, span = self.args
        if is_image(src):  # Thumbnails project: a screenshot has one picture ("earlier/later" = same)
            dt = 0.0
        dt = round(float(dt), 2)
        if dt not in self.cache:
            if is_image(src):
                self.cache[dt] = picture_frame(Path(src), cfg, work)
                return self.cache[dt]
            self.cache[dt] = hero_frame(src, t + dt, analysis, cfg, work / f"dt{dt:+.2f}",
                                        span=span if dt == 0 else 0.2)
        return self.cache[dt]


def hook_lines(hook: str) -> list[str] | None:
    if "|" in (hook or ""):
        return [x.strip().upper() for x in hook.split("|") if x.strip()][:2]
    return _balance((hook or "").upper().split(), first_longer=True)  # "LOSING THE / COPS" (user's reference)


def make_title_thumbnails(src: Path, analysis: dict, plan, cfg: dict, out_dir: Path, work: Path,
                          files: set[int] | None = None) -> list[Path]:
    """thumbnail_1..3.jpg (1 = main). Uses the saved per-option tweaks from <output>/design.json."""
    t = plan.hero_time
    if t is None:
        t = plan.thumbnail_times[0] if plan.thumbnail_times else float(np.argmax(analysis["score"]))
    # option 1 = hero_time; options 2/3 = their own moment from plan.thumb_moments (3 DIFFERENT pictures),
    # or the same moment as option 1 when the plan has none
    moments = {1: (t, plan.hero_xy, plan.hero_small)}
    for i, m in enumerate(getattr(plan, "thumb_moments", None) or [], 1):
        if i > 1 and 0 <= m.time < analysis["duration"]:
            moments[i] = (m.time, m.xy, m.small)
    frame_sets: dict[float, _Frames] = {}

    def frames_for(opt):
        mt = moments.get(opt, moments[1])[0]
        if mt not in frame_sets:
            frame_sets[mt] = _Frames(src, mt, analysis, cfg, work / ("hero" if mt == t else f"hero_{mt:.1f}"), 1.0)
        return frame_sets[mt]

    if frames_for(1).get(0) is None:
        return []
    lines = title_lines(plan.thumbnail_text, plan.titles[0] if plan.titles else None, cfg)
    out_dir.mkdir(parents=True, exist_ok=True)
    order, tweaks = _unit(load_design(out_dir.parent).get("thumbs", {}))
    paths = []
    for k, opt in enumerate(order, 1):
        p = out_dir / f"thumbnail_{k}.jpg"
        if files is None or k in files:
            tw = _tw(tweaks.get(str(opt)))
            fs = frames_for(opt)
            fr = fs.get(tw["dt"]) or fs.get(0) or frames_for(1).get(0)
            _, xy, small = moments.get(opt, moments[1])
            save_jpg(title_thumbnail(fr, lines, cfg, opt, xy, small, tw), p)
        paths.append(p)
    return paths


def make_title_cover(src: Path, clip, analysis: dict, cfg: dict, out: Path, work: Path,
                     files: set[int] | None = None) -> Path | None:
    """<short>_cover.jpg (main) + _cover_2 / _cover_3, from the clip's own moment and hook."""
    t = clip.hero_time
    if t is None or not (clip.start <= t <= clip.end):
        seg = analysis["score"][int(clip.start): max(int(clip.start) + 1, int(clip.end))] or [0]
        t = int(clip.start) + int(np.argmax(seg))
    frames = _Frames(src, t, analysis, cfg, work / "cover_hero", 0.8)
    if frames.get(0) is None:
        return None
    stem = out.stem[: -len("_cover")] if out.stem.endswith("_cover") else out.stem
    order, tweaks = _unit(load_design(out.parent.parent).get("covers", {}).get(stem, {}))
    lines = hook_lines(clip.hook)
    for k, opt in enumerate(order, 1):
        if files is None or k in files:
            tw = _tw(tweaks.get(str(opt)))
            fr = frames.get(tw["dt"]) or frames.get(0)
            img = title_cover_option(fr, lines, cfg, opt, clip.hero_xy, clip.hero_small, tw)
            save_jpg(img, out if k == 1 else out.with_name(f"{out.stem}_{k}{out.suffix}"))
    return out


# ---------------------------------------------------------------- one-click fixes (VideoLab Library)

QUICK_FIXES = {
    "main": "Use as main", "bigger": "Text bigger", "smaller": "Text smaller", "up": "Text up", "down": "Text down",
    "earlier": "Earlier frame", "later": "Later frame", "zoom_in": "Zoom in", "zoom_out": "Zoom out",
    "pointer": "Circle + arrow on/off", "reset": "Reset this option",
}
_THUMB_RE = _re.compile(r"^thumbnails/thumbnail_([123])\.jpg$")
_COVER_RE = _re.compile(r"^shorts/(.+)_cover(?:_([23]))?\.jpg$")


def fixable(out: Path, rel: str) -> bool:
    """True if this image is a title thumbnail/cover that the one-click fixes can rebuild."""
    if not (_THUMB_RE.match(rel) or _COVER_RE.match(rel)):
        return False
    return (out / "plan.json").exists() and (out / ".work" / "analysis.json").exists()


def quick_fix(out: Path, rel: str, action: str, cfg: dict) -> list[str]:
    """Apply one fix to one thumbnail/cover option and re-render what changed. Returns changed files."""
    from .planner import Plan

    if action not in QUICK_FIXES:
        raise ValueError(f"unknown fix {action}")
    m_t, m_c = _THUMB_RE.match(rel), _COVER_RE.match(rel)
    if not (m_t or m_c):
        raise ValueError("Only the title thumbnails and Short covers have one-click fixes.")
    plan = Plan.model_validate_json((out / "plan.json").read_text())
    analysis = json.loads((out / ".work" / "analysis.json").read_text())
    src = Path(analysis["source"])
    if not src.exists():
        raise FileNotFoundError(f"The original recording is gone ({src.name}) — the fixes need it to grab frames.")
    design = load_design(out)
    clip = ci = None
    if m_t:
        k, unit = int(m_t.group(1)), design.setdefault("thumbs", {})
    else:
        stem, k = m_c.group(1), int(m_c.group(2) or 1)
        unit = design.setdefault("covers", {}).setdefault(stem, {})
        made = json.loads((out / "shorts" / "shorts.json").read_text())
        ci = next((i for i, mm in enumerate(made) if mm.get("cover") == f"{stem}_cover.jpg"), None)
        if ci is None or ci >= len(plan.shorts):
            raise ValueError("Couldn't find this Short in the plan.")
        clip = plan.shorts[ci]
    order = unit.setdefault("order", [1, 2, 3])
    tweaks = unit.setdefault("tweaks", {})
    opt = order[k - 1]
    tw = _tw(tweaks.get(str(opt)))
    changed = {k}
    if action == "main":
        if k == 1:
            return []
        order[0], order[k - 1] = order[k - 1], order[0]
        changed = {1, k}
    elif action == "bigger":
        tw["text_scale"] = round(min(tw["text_scale"] * 1.15, 1.8), 3)
    elif action == "smaller":
        tw["text_scale"] = round(max(tw["text_scale"] / 1.15, 0.55), 3)
    elif action in ("up", "down"):
        tw["text_dy"] = round(tw["text_dy"] + (-0.04 if action == "up" else 0.04), 3)
    elif action in ("earlier", "later"):
        tw["dt"] = round(tw["dt"] + (-0.5 if action == "earlier" else 0.5), 2)
    elif action in ("zoom_in", "zoom_out"):
        tw["zoom"] = round(min(max(tw["zoom"] * (1.2 if action == "zoom_in" else 1 / 1.2), 0.5), 3.0), 3)
    elif action == "pointer":
        specs = _thumb_specs(plan.hero_xy, plan.hero_small) if m_t else _cover_specs(clip.hero_xy, clip.hero_small)
        cur = tw["pointer"] if tw["pointer"] is not None else specs[opt - 1][4]
        tw["pointer"] = not cur
    if action == "reset":
        tweaks.pop(str(opt), None)
    elif action != "main":
        tweaks[str(opt)] = {key: v for key, v in tw.items() if v != TWEAK_DEFAULT[key]}
    save_design(out, design)
    work = out / ".work"
    if m_t:
        paths = make_title_thumbnails(src, analysis, plan, cfg, out / "thumbnails", work, files=changed)
        return [str(p.relative_to(out)) for i, p in enumerate(paths, 1) if i in changed]
    make_title_cover(src, clip, analysis, cfg, out / "shorts" / f"{stem}_cover.jpg", work / f"short_{ci + 1:02}",
                     files=changed)
    return [f"shorts/{stem}_cover{'' if n == 1 else f'_{n}'}.jpg" for n in sorted(changed)]


# ---------------------------------------------------------------- Thumbnails project (thumbnails only)
# User 2026-11-29: a separate "Thumbnails" category — drop a screenshot or a clip + the title and get only
# the 3 YouTube thumbnails + 3 Shorts/Reels covers (same approved looks), no video edit.

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
COVER_STEM = "short"  # covers are shorts/short_cover.jpg, _2, _3 (so the one-click fixes work as usual)


def is_image(src) -> bool:
    return Path(src).suffix.lower() in IMAGE_EXTS


def picture_frame(src: Path, cfg: dict, work: Path) -> Image.Image | None:
    """A screenshot used as the thumbnail picture: same treatment as a video frame (HUD blur etc.)."""
    try:
        im = Image.open(src)
        im.load()
    except OSError:
        return None
    from PIL import ImageOps
    im = ImageOps.exif_transpose(im).convert("RGB")
    if im.width > 3840:
        im = im.resize((3840, int(im.height * 3840 / im.width)), Image.LANCZOS)
    im = blur_hud(brighten(im, cfg), cfg)
    work.mkdir(parents=True, exist_ok=True)
    st = src.stat()
    key = hashlib.sha1(f"pic:{src.name}:{st.st_size}:{st.st_mtime}".encode()).hexdigest()[:12]
    return upscale(im, work, key, cfg)


def style_config(cfg: dict, out: Path | None = None) -> dict:
    """Thumbnails project: the look comes from a channel project (thumb.style, default gta6), so logos,
    fonts and HUD regions are exactly that channel's. Other projects: cfg unchanged."""
    if str(cfg["source"].get("type")) != "thumb":
        return cfg
    from . import projects
    from .config import load_config

    style = (cfg.get("thumb") or {}).get("style") or "gta6"
    if out is not None and (out / "brief.json").exists():
        try:
            style = json.loads((out / "brief.json").read_text()).get("style") or style
        except ValueError:
            pass
    p = projects.PROJECTS / style / "config.yaml"
    return load_config(p) if p.exists() else cfg


def parse_time(s: str | None) -> float | None:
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


def make_only_thumbnails(src: Path, cfg: dict, out: Path, title: str, thumb_text: str = "",
                         moment: str = "", log=print) -> Path:
    """Thumbnails + covers only, into out/: thumbnails/thumbnail_1..3.jpg and shorts/short_cover(_2,_3).jpg.
    Writes a small plan.json + .work/analysis.json so the Library's one-click fixes work like on a video."""
    from .planner import Plan, ShortClip

    src = Path(src).resolve()
    work = out / ".work"
    if work.exists():  # a new picture/clip for the same title: start clean (old frames, old tweaks)
        shutil.rmtree(work)
    (out / "design.json").unlink(missing_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    if is_image(src):
        dur, t = 1.0, 0.0
        log(f"▶ Picture: {src.name}")
    else:
        dur = ff.probe(src).duration or 1.0
        t = parse_time(moment)
        t = dur / 2 if t is None else min(max(0.0, t), max(0.0, dur - 0.1))
        log(f"▶ Clip: {src.name} ({dur:.1f}s) · frame at {int(t // 60)}:{t % 60:04.1f}")
    lines = title_lines(thumb_text, title, cfg)
    hook = " | ".join(lines) if lines else title.upper()
    analysis = {"source": str(src), "duration": dur, "score": [0.0] * max(1, int(dur))}
    plan = Plan(titles=[title], description="", tags=[], chapters=[], thumbnail_text=thumb_text, hero_time=t,
                cuts=[], shorts=[ShortClip(start=0, end=dur, hook=hook, title=title, description="", hashtags=[],
                                           reason="cover", hero_time=t)])
    (work / "analysis.json").write_text(json.dumps(analysis))
    (out / "plan.json").write_text(plan.model_dump_json(indent=1))
    log("  making YouTube thumbnails (3 options)…")
    thumbs = make_title_thumbnails(src, analysis, plan, cfg, out / "thumbnails", work)
    if not thumbs:
        raise SystemExit("Couldn't read a picture from that file.")
    log("  making Shorts/Reels covers (3 options)…")
    (out / "shorts").mkdir(exist_ok=True)
    (out / "shorts" / "shorts.json").write_text(json.dumps([{"cover": f"{COVER_STEM}_cover.jpg"}]))
    make_title_cover(src, plan.shorts[0], analysis, cfg, out / "shorts" / f"{COVER_STEM}_cover.jpg",
                     work / "short_01")
    log("✔ done")
    return out
