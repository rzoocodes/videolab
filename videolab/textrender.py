"""Bold outlined text rendered with Pillow (used for captions, hooks and thumbnails)."""
from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FALLBACK_FONTS = [
    "/System/Library/Fonts/Supplemental/Impact.ttf",
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
]


@lru_cache(maxsize=64)
def font(path: str | None, size: int) -> ImageFont.FreeTypeFont:
    for p in ([path] if path else []) + FALLBACK_FONTS:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def wrap(text: str, fnt, max_width: int, draw: ImageDraw.ImageDraw) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=fnt) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_font(text: str, font_path: str | None, max_w: int, max_h: int, max_lines: int = 3,
             start: int = 220, min_size: int = 28):
    """Largest font size where `text` wraps into <= max_lines and fits the box."""
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    size = start
    while size > min_size:
        f = font(font_path, size)
        lines = wrap(text, f, max_w, probe)
        lh = int(size * 1.05)
        if len(lines) <= max_lines and lh * len(lines) <= max_h and all(
                probe.textlength(l, font=f) <= max_w for l in lines):
            return f, lines, lh
        size -= 6
    f = font(font_path, min_size)
    return f, wrap(text, f, max_w, probe), int(min_size * 1.05)


def draw_outlined(img: Image.Image, xy: tuple[int, int], text: str, fnt, fill, stroke: int,
                  stroke_fill=(0, 0, 0, 255), shadow: int = 0, anchor: str = "la") -> None:
    if shadow:
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.text((xy[0] + shadow, xy[1] + shadow), text, font=fnt, fill=(0, 0, 0, 200),
               stroke_width=stroke, stroke_fill=(0, 0, 0, 200), anchor=anchor)
        layer = layer.filter(ImageFilter.GaussianBlur(shadow / 2))
        img.alpha_composite(layer)
    ImageDraw.Draw(img).text(xy, text, font=fnt, fill=fill, stroke_width=stroke,
                             stroke_fill=stroke_fill, anchor=anchor)


def hex_rgba(h: str, a: int = 255) -> tuple[int, int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a
