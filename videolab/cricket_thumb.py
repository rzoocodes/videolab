"""YouTube thumbnail for a live cricket stream: the two sides in their kit colours, big names, VS, LIVE.

Colours come from the stream page's own table (live/static/live.html), so the thumbnail matches the scoreboard.
No logos or flags (copyright); text only, big enough to read on a phone.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720
LIVE_HTML = Path(__file__).resolve().parent / "live" / "static" / "live.html"
IMPACT = "/System/Library/Fonts/Supplemental/Impact.ttf"
BLACK = "/System/Library/Fonts/Supplemental/Arial Black.ttf"
PALETTE = [("#0f766e", "#fde047"), ("#7c2d12", "#fdba74"), ("#312e81", "#a5b4fc"), ("#14532d", "#86efac"),
           ("#831843", "#f9a8d4"), ("#1e3a8a", "#7dd3fc"), ("#713f12", "#fde68a"), ("#3f3f46", "#f4f4f5")]


@lru_cache(maxsize=1)
def _table() -> dict[str, tuple[str, str]]:
    try:
        src = LIVE_HTML.read_text(encoding="utf-8")
    except OSError:
        return {}
    return {k: (a, b) for k, a, b in re.findall(r'(\w+):\["(#[0-9a-fA-F]{6})","(#[0-9a-fA-F]{6})"\]', src)}


def colours(code: str) -> tuple[str, str]:
    """Same rule as the stream page: exact code, then without women's / A / U19 suffix, then a steady pick."""
    c = str(code or "").upper().strip()
    t = _table()
    if c in t:
        return t[c]
    base = re.sub(r"[-\s]*(WMN|WOMEN|W|A|U19)$", "", c)
    if base in t:
        return t[base]
    h = 0
    for ch in c:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return PALETTE[h % len(PALETTE)]


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _shade(c, k: float):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def _font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default(size)


def _fit(draw, text: str, path: str, max_w: int, start: int, min_size: int = 40):
    s = start
    while s > min_size:
        f = _font(path, s)
        if draw.textlength(text, font=f) <= max_w:
            return f
        s -= 4
    return _font(path, min_size)


def _outlined(draw, xy, text, font, fill="white", stroke=8, anchor="mm"):
    draw.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=(10, 12, 20))


def _names(full: str, short: str) -> str:
    """Full name when it fits nicely ("Sri Lanka A"), else the short code ("PAK A", "RCB")."""
    if len(full) <= 16:
        return full.upper()
    s = short.upper()
    if full.endswith(" A") and s.endswith("A") and not s.endswith(" A"):
        s = s[:-1] + " A"
    return s


def make(info: dict, out: Path, channel: str = "RZOO LIVE", badge: str = "LIVE", tag: str = "HINDI COMMENTARY",
         out_size: tuple[int, int] | None = None) -> Path:
    teams = info.get("teams") or {}
    codes, fulls = list(teams.keys())[:2], list(teams.values())[:2]
    if len(codes) < 2:
        raise ValueError("no teams yet")
    c1, c2 = colours(codes[0]), colours(codes[1])
    a, b = _rgb(c1[0]), _rgb(c2[0])
    if sum(abs(x - y) for x, y in zip(a, b)) < 120:        # two greens / two blues: right side wears its second colour
        b = _rgb(c2[1]) if sum(_rgb(c2[1])) < 600 else _shade(_rgb(c2[1]), .55)

    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    # two halves with a slanted split, each lit from its outer edge
    for x in range(W):
        k = 1.0 - 0.35 * abs(x - (W * .25 if x < W / 2 else W * .75)) / (W / 2)
        d.line([(x, 0), (x, H)], fill=_shade(a, k))
    right = Image.new("RGB", (W, H))
    rd = ImageDraw.Draw(right)
    for x in range(W):
        k = 1.0 - 0.35 * abs(x - W * .75) / (W / 2)
        rd.line([(x, 0), (x, H)], fill=_shade(b, k))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon([(W / 2 + 70, 0), (W, 0), (W, H), (W / 2 - 70, H)], fill=255)
    img.paste(right, (0, 0), mask)
    d = ImageDraw.Draw(img)
    # bright seam down the split
    seam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(seam).line([(W / 2 + 70, 0), (W / 2 - 70, H)], fill=(255, 255, 255, 230), width=10)
    img.paste(seam.filter(ImageFilter.GaussianBlur(3)), (0, 0), seam.filter(ImageFilter.GaussianBlur(3)))
    # dark band at the bottom for the event line
    band = Image.new("RGBA", (W, 150), (8, 10, 18, 215))
    img.paste(band, (0, H - 150), band)
    d = ImageDraw.Draw(img)

    # team names, one per half
    n1, n2 = _names(fulls[0], codes[0]), _names(fulls[1], codes[1])
    def split(name):
        sub = None
        m = re.match(r"^(.*\S)\s+(A|U19|WOMEN|W)$", name)          # "PAKISTAN A" -> big PAKISTAN, small "A TEAM"
        if m:
            name, sub = m.group(1), {"A": "A TEAM", "W": "WOMEN"}.get(m.group(2), m.group(2))
        words = name.split()
        lines = [name] if len(name) <= 9 or len(words) == 1 else [" ".join(words[:(len(words) + 1) // 2]), " ".join(words[(len(words) + 1) // 2:])]
        return lines, sub
    sides = [(split(n1), W * .245), (split(n2), W * .755)]
    size = min(_fit(d, ln, IMPACT, int(W * .36), 200).size for (lines, _), _ in sides for ln in lines)   # same size both sides
    f, sf = _font(IMPACT, size), _font(BLACK, max(30, size // 3))
    for (lines, sub), cx in sides:
        lh = size * 1.0
        block = lh * len(lines) + (size * .45 if sub else 0)
        top = 300 - block / 2 + lh / 2
        for i, ln in enumerate(lines):
            _outlined(d, (cx, top + i * lh), ln, f, stroke=max(6, size // 22))
        if sub:
            _outlined(d, (cx, top + len(lines) * lh - lh * .2), sub, sf, fill=(250, 204, 21), stroke=5)

    # VS badge
    r = 78
    d.ellipse([W / 2 - r - 8, 300 - r - 8, W / 2 + r + 8, 300 + r + 8], fill=(10, 12, 20))
    d.ellipse([W / 2 - r, 300 - r, W / 2 + r, 300 + r], fill=(250, 204, 21))
    d.text((W / 2, 300), "VS", font=_font(IMPACT, 92), fill=(10, 12, 20), anchor="mm")

    # LIVE badge (top left) and HINDI COMMENTARY (top right)
    lf = _font(BLACK, 46)
    tw = d.textlength(badge, font=lf)
    d.rounded_rectangle([36, 32, 36 + tw + 96, 106], radius=14, fill=(220, 38, 38))
    d.ellipse([58, 55, 86, 83], fill="white")
    d.text((104, 69), badge, font=lf, fill="white", anchor="lm")
    hf = _font(BLACK, 30)
    ht = tag
    hw = d.textlength(ht, font=hf)
    d.rounded_rectangle([W - 36 - hw - 40, 38, W - 36, 100], radius=12, fill=(250, 204, 21))
    d.text((W - 36 - 20 - hw / 2, 69), ht, font=hf, fill=(10, 12, 20), anchor="mm")

    # event line: series · match
    series = re.sub(r",?\s*20\d\d(-\d\d)?", "", str(info.get("series") or "")).strip()
    series = re.sub(r"^(ACC|ICC)\s+Men'?s\s+", r"\1 ", series)
    desc = str(info.get("desc") or "").split(",")[0].strip()      # "1st Match, Super League, Group B" -> "1st Match"
    big = re.search(r"final|semi|qualifier|eliminator", desc, re.I)
    ev = " · ".join(x for x in (series, desc) if x).upper() or "LIVE CRICKET"
    ef = _fit(d, ev, BLACK, W - 340, 54, 26)
    d.text((48, H - 75), ev, font=ef, fill=(250, 204, 21) if big else "white", anchor="lm")
    cf = _font(BLACK, 26)
    d.text((W - 44, H - 75), channel, font=cf, fill=(203, 213, 225), anchor="rm")

    out.parent.mkdir(parents=True, exist_ok=True)
    if out_size:
        img = img.resize(out_size, Image.LANCZOS)
    if out.suffix.lower() == ".png":
        img.save(out, "PNG")
        return out
    img.save(out, "JPEG", quality=92, optimize=True)        # YouTube's limit is 2 MB; this is ~150 KB
    return out
