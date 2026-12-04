from __future__ import annotations

import copy
from pathlib import Path

import yaml

DEFAULTS: dict = {
    "channel": {
        "name": "My Channel",
        "game": "GTA 6",
        "style": "gameplay highlights",
        "hashtags": ["#GTA6", "#gaming"],
        "tags": ["gta 6"],
    },
    "source": {
        "type": "flat",            # flat | 360 | story | tech
        "lens_fov": 193,
        "prefer_original": True,
        "views": {
            "road": {"yaw": 0, "pitch": -6, "fov": 100},
            "rider": {"yaw": 180, "pitch": -2, "fov": 100},
        },
        "moves": ["orbit", "rider", "pan"],
        "move_gap": 11,
        "move_gap_short": 4.5,
        "rider_hold": 5,
        "autopan": True,
        "tiny_planet_intro": False,
    },
    "music": {"folder": None, "loudness": -14, "volume": 0.22, "duck": 0.07},
    "story": {
        "language": "auto",        # auto = language the story is written in; or en / hi / es / fr / it / pt
        "voices": {},              # per language Kokoro voice override, e.g. {en: am_michael}
        "speed": 0.95,
        "minutes": None,           # None = narrate the story's content as is; a number = expand/condense to it
        "grade": "warm",           # warm | cool | neutral | sepia | bw
        "accent": "#d6aa5a",
        "grain": True,
        "captions_long": False,    # burn captions into the long video (an .srt is always written)
        "resolution": "1080",      # 1080 | 4k
        "shorts": 2,
    },
    "stock": {"pexels_key": None},
    "tech": {
        "minutes": 6,              # target length of scripts written by `idea`
        "accent": "#22d3ee",
        "accent2": "#a78bfa",
        "captions": True,          # word-highlight captions on the long video (Shorts always have them)
        "resolution": "1080",      # 1080 | 4k
        "shorts": 3,
        "thumbnail_tag": None,     # small label on thumbnails, e.g. "HINDI"
        "pause_keep": 0.3,         # pauses inside a part are shortened to this (seconds)
        "part_pause": 1.0,         # a pause at least this long is treated as a break between parts
        "part_pause_keep": 0.45,
    },
    "ai": {"enabled": True, "model": "claude-opus-5-5", "effort": "high"},
    "transcribe": {"commentary": "auto", "model": "small", "language": None},
    "edit": {
        "enabled": True,
        "cut_silence": True,
        "max_pause": 1.2,
        "cut_static": True,
        "static_min": 5.0,
        "apply_ai_cuts": True,
        "max_ai_cut_ratio": 0.20,
        "loudness": -14,
        "upscale": None,
        "denoise": True,
        "sharpen": 0.4,
        "enhance": False,
        "intro": None,
        "outro": None,
    },
    "shorts": {
        "enabled": True,
        "count": 5,
        "min_seconds": 15,
        "max_seconds": 59,
        "layout": "blur",
        "zoom": 1.25,
        "crop_x": 0.5,
        "facecam": None,
        "captions": True,
        "hook_text": True,
        "watermark": None,
    },
    "thumbnail": {
        "count": 3,
        "style": "text",
        "corner_left": None,
        "corner_right": None,
        "edge_glow": None,
        "brand_text": False,
        "brand_text_on_covers": True,
        "font": "/System/Library/Fonts/Supplemental/Impact.ttf",
        "colors": ["#FFE100", "#FFFFFF", "#FF3B3B"],
        "overlay_image": None,
        "logo": None,
        "default_text": "INSANE MOMENT",
    },
    # burned-in subtitles on the long video + every Short (user's "clean box" Helvetica Neue style)
    "subtitles": {"enabled": True, "model": "large-v3", "language": None,
                  "size": 0.031, "bottom": 0.07, "max_chars": 46, "align": True, "word_sync": False,                  # long video (fractions of height)
                  "size_vertical": 0.044, "bottom_vertical": 0.22, "max_chars_vertical": 28},  # Shorts (of width / height)
    "render": {"encoder": "videotoolbox", "bitrate_scale": 1.0, "hevc_for_4k": True},
    "paths": {"inbox": "inbox", "output": "output"},
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | Path | None = None) -> dict:
    path = Path(path) if path else Path("config.yaml")
    user = {}
    if path.exists():
        user = yaml.safe_load(path.read_text()) or {}
    cfg = _merge(DEFAULTS, user)
    cfg["_root"] = str(path.resolve().parent)
    return cfg
