"""Vertical 9:16 Shorts / Reels with hook title and word-by-word captions."""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw

from . import ff
from .planner import ShortClip
from .textrender import draw_outlined, fit_font, font, hex_rgba

W, H = 1080, 1920
CAP_H = 360  # caption band height


def _layout(analysis: dict, cfg: dict) -> tuple[str, dict]:
    """Return the video filter (input [0:v] -> [base]) and where to place text."""
    sc = cfg["shorts"]
    layout = sc["layout"]
    sw, sh = analysis["width"], analysis["height"]

    if layout == "facecam" and sc.get("facecam"):
        fc = sc["facecam"]
        top_h = 768
        bot_h = H - top_h
        cx = sc["crop_x"]
        g = (f"[0:v]split=2[f][g];"
             f"[f]crop={fc['w']}:{fc['h']}:{fc['x']}:{fc['y']},scale={W}:{top_h}:force_original_aspect_ratio=increase,"
             f"crop={W}:{top_h}[top];"
             f"[g]scale=-2:{bot_h},crop={W}:{bot_h}:(iw-{W})*{cx}:0[bot];"
             f"[top][bot]vstack=inputs=2,setsar=1[base]")
        return g, {"hook_box": (60, 60, W - 120, 300), "cap_y": top_h - CAP_H // 2}

    if layout == "crop" or sh >= sw:
        cx = sc["crop_x"]
        g = (f"[0:v]scale=-2:{H},crop={W}:{H}:(iw-{W})*{cx}:0,setsar=1[base]")
        return g, {"hook_box": (60, 170, W - 120, 380), "cap_y": int(H * 0.66)}

    # blur (default): gameplay strip over a blurred, darkened full-screen copy
    zoom = float(sc["zoom"])
    fg_w = int(W * zoom) // 2 * 2
    fg_h = int(fg_w * sh / sw) // 2 * 2
    top = (H - fg_h) // 2
    g = (f"[0:v]split=2[bg][fg];"
         f"[bg]scale=-2:{H},crop={W}:{H},gblur=sigma=40,eq=brightness=-0.12:saturation=1.2[bgb];"
         f"[fg]scale={fg_w}:{fg_h},crop={W}:{fg_h}[fgc];"
         f"[bgb][fgc]overlay=0:{top},setsar=1[base]")
    hook_top = 150
    return g, {"hook_box": (60, hook_top, W - 120, max(200, top - hook_top - 40)),
               "cap_y": top + fg_h + 40 + CAP_H // 2 if top + fg_h + CAP_H < H - 200 else int(H * 0.7)}


def overlay_png(clip: ShortClip, boxes: dict, cfg: dict, path: Path) -> None:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sc = cfg["shorts"]
    fpath = cfg["thumbnail"]["font"]
    if sc["hook_text"] and clip.hook:
        x, y, bw, bh = boxes["hook_box"]
        f, lines, lh = fit_font(clip.hook.upper(), fpath, bw, bh, max_lines=3, start=150)
        total = lh * len(lines)
        cy = y + (bh - total) // 2
        colors = [hex_rgba(c) for c in cfg["thumbnail"]["colors"]] or [(255, 255, 255, 255)]
        for i, line in enumerate(lines):
            draw_outlined(img, (W // 2, cy + i * lh), line, f, fill=colors[i % 2 if len(colors) > 1 else 0],
                          stroke=max(6, f.size // 12), shadow=8, anchor="ma")
    if sc.get("watermark"):
        f = font(fpath, 44)
        draw_outlined(img, (W // 2, H - 150), sc["watermark"], f, fill=(255, 255, 255, 200), stroke=3,
                      anchor="ma")
    img.save(path)


def _chunks(words: list[dict]) -> list[list[dict]]:
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= 3 or w["start"] - cur[-1]["end"] > 0.5 or w["end"] - cur[0]["start"] > 1.6):
            chunks.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?,]$", w["word"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def _caption_track(words: list[dict], dur: float, cfg: dict, d: Path) -> Path | None:
    """Render one PNG per spoken word (its chunk, with that word highlighted) and a concat list."""
    if not words:
        return None
    d.mkdir(parents=True, exist_ok=True)
    fpath = cfg["thumbnail"]["font"]
    hi = hex_rgba(cfg["thumbnail"]["colors"][0])
    blank = d / "blank.png"
    Image.new("RGBA", (W, CAP_H), (0, 0, 0, 0)).save(blank)

    entries: list[tuple[Path, float]] = []
    t = 0.0
    chunks = _chunks(words)
    n = 0
    for ci, chunk in enumerate(chunks):
        text_words = [re.sub(r"[^\w'’!?$%-]", "", w["word"]).upper() or w["word"].upper() for w in chunk]
        f, lines, lh = fit_font(" ".join(text_words), fpath, W - 140, CAP_H - 40, max_lines=2, start=110,
                                min_size=48)
        next_start = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else dur
        # hold the caption through short pauses so it doesn't flicker
        chunk_end = next_start if next_start - chunk[-1]["end"] < 0.7 else chunk[-1]["end"] + 0.25
        chunk_end = min(chunk_end, dur)
        if chunk[0]["start"] > t + 0.01:
            entries.append((blank, chunk[0]["start"] - t))
            t = chunk[0]["start"]
        for wi, w in enumerate(chunk):
            img = Image.new("RGBA", (W, CAP_H), (0, 0, 0, 0))
            dr = ImageDraw.Draw(img)
            space = dr.textlength(" ", font=f)
            idx = 0
            total_h = lh * len(lines)
            y = (CAP_H - total_h) // 2
            for line in lines:
                lw = line.split()
                width = sum(dr.textlength(x, font=f) for x in lw) + space * (len(lw) - 1)
                x = (W - width) / 2
                for token in lw:
                    colour = hi if idx == wi else (255, 255, 255, 255)
                    draw_outlined(img, (int(x), y), token, f, fill=colour, stroke=max(5, f.size // 11), shadow=5)
                    x += dr.textlength(token, font=f) + space
                    idx += 1
                y += lh
            p = d / f"w{n:05}.png"
            img.save(p)
            n += 1
            end = chunk[wi + 1]["start"] if wi + 1 < len(chunk) else chunk_end
            entries.append((p, max(0.04, end - t)))
            t = end
    if t < dur:
        entries.append((blank, dur - t))
    lst = d / "captions.txt"
    body = "".join(f"file '{p.name}'\nduration {du:.3f}\n" for p, du in entries)
    body += f"file '{entries[-1][0].name}'\n"
    lst.write_text(body)
    return lst


def clip_words(src: Path, clip: ShortClip, analysis: dict, cfg: dict, work: Path, log=print) -> list[dict]:
    """Everything said in the clip — the player's commentary AND in-game dialogue — with word times relative
    to the clip. Transcribed from the clip's own audio with the subtitle model (large-v3, VAD off, forced
    alignment): the old version only captioned videos with commentary, so dialogue-only Shorts had none."""
    if not analysis.get("has_audio"):
        return []
    from .subtitles import transcribe_dialogue
    d = work / "speech"
    d.mkdir(parents=True, exist_ok=True)
    wav = d / f"clip_{clip.start:.2f}_{clip.end:.2f}.wav"
    if not wav.exists():
        for old in d.glob("clip_*.wav"):
            old.unlink()
        ff.run(["-ss", f"{clip.start:.3f}", "-t", f"{clip.end - clip.start:.3f}", "-i", src, "-vn", "-ac", "1",
                "-ar", "16000", "-c:a", "pcm_s16le", wav])
    words = transcribe_dialogue(wav, d / "words", cfg, log)
    dur = clip.end - clip.start
    return [{"start": round(w["start"], 3), "end": round(min(w["end"], dur), 3), "word": w["word"]}
            for w in words if w["start"] < dur]


def render_short(src: Path, clip: ShortClip, analysis: dict, cfg: dict, out: Path, work: Path) -> None:
    dur = clip.end - clip.start
    work.mkdir(parents=True, exist_ok=True)
    vf, boxes = _layout(analysis, cfg)
    overlay = work / "overlay.png"
    overlay_png(clip, boxes, cfg, overlay)

    # word-by-word captions (big, uppercase, spoken word in yellow) — the user's Shorts style
    # (ref: "GTA6 doesn't want you to fly"). The boxed subtitles are only for the long video.
    words = clip_words(src, clip, analysis, cfg, work) if cfg["shorts"]["captions"] else []
    cap_list = _caption_track(words, dur, cfg, work / "captions")

    fps = min(60, analysis["fps"] or 30)
    inputs = ["-ss", f"{clip.start:.3f}", "-t", f"{dur:.3f}", "-i", src,
              "-loop", "1", "-t", f"{dur:.3f}", "-i", overlay]
    graph = [vf, "[base][1:v]overlay=0:0[o1]"]
    last = "o1"
    if cap_list:
        inputs += ["-f", "concat", "-safe", "0", "-i", cap_list]
        graph.append(f"[2:v]format=rgba[cap];[o1][cap]overlay=0:{boxes['cap_y'] - CAP_H // 2}:eof_action=pass[o2]")
        last = "o2"
    fade_out = max(0, dur - 0.25)
    graph.append(f"[{last}]fps={fps},format=yuv420p[v]")
    maps = ["-map", "[v]"]
    if analysis["has_audio"]:
        graph.append(f"[0:a]loudnorm=I={cfg['edit']['loudness']}:TP=-1.5:LRA=11,aresample=48000,"
                     f"afade=t=in:d=0.08,afade=t=out:st={fade_out:.3f}:d=0.25[a]")
        maps += ["-map", "[a]"]
    script = work / "filter.txt"
    script.write_text(";\n".join(graph))
    ff.run([*inputs, "-/filter_complex", script, *maps, "-t", f"{dur:.3f}",
            *ff.video_codec_args(cfg, W, H, fps), *(ff.AUDIO_ARGS if analysis["has_audio"] else []),
            "-movflags", "+faststart", out])
