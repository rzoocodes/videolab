"""Burned-in subtitles for finished videos and Shorts (user's choice 2026-11-23: style "C").

White Helvetica Neue Regular, up to 2 lines sharing ONE soft rounded dark box, centred near the bottom
(the earlier Medium/big/box-per-line style "takes more space and looks very bold"). Each output file is
transcribed from its OWN audio (so timings match the edit exactly) with faster-whisper large-v3 and
VAD off (the VAD filter drops dialogue under game music), then obvious hallucinations are removed.
The subtitles are burned into the file in place and an .srt is written next to the long video.
This ffmpeg has no libass/drawtext, so each cue is a PNG overlaid with the concat demuxer.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import ff

FONT = "/System/Library/Fonts/HelveticaNeue.ttc"
FONT_INDEX = 0  # Helvetica Neue Regular
BOX = (0, 0, 0, 140)

# phrases whisper invents over music / silence
HALLUCINATIONS = re.compile(
    r"(we'?ll be right back|thanks? (you )?for watching|please subscribe|like and subscribe|subtitles? by|"
    r"captions? by|transcribed by|amara\.org|copyright|all rights reserved|www\.|\.com\b|♪|music\]|\[music)", re.I)


# ---------------------------------------------------------------- transcription

def _audio(video: Path, wav: Path) -> Path:
    ff.run(["-i", video, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])
    return wav


def _key(video: Path) -> str:
    st = video.stat()
    return hashlib.sha1(f"{video.name}:{st.st_size}:{int(st.st_mtime)}".encode()).hexdigest()[:12]


def transcribe_dialogue(video: Path, work: Path, cfg: dict, log=print) -> list[dict]:
    """Words with timestamps for everything said in `video` (cached per file version)."""
    sc = cfg["subtitles"]
    work.mkdir(parents=True, exist_ok=True)
    cache = work / f"{video.stem}.{_key(video)}.a2.words.json"  # a2 = word times from forced alignment (emission frames)
    if cache.exists():
        return json.loads(cache.read_text())
    from .transcribe import _load_wav, _model

    wav = _audio(video, work / f"{video.stem}.wav")
    audio = _load_wav(wav)
    model = _model(sc["model"])
    # the prompt makes whisper write punctuation (needed to split sentences / speakers into separate subtitles)
    segs, _ = model.transcribe(audio, language=sc.get("language"), word_timestamps=True,
                               vad_filter=False, condition_on_previous_text=False, beam_size=5,
                               initial_prompt="Hey. So, what happened? I don't know, man. Okay, let's go!")
    kept, recent = [], []
    for s in segs:
        text = s.text.strip()
        norm = re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()
        if not norm or HALLUCINATIONS.search(text):
            continue
        if s.no_speech_prob > 0.6 and s.avg_logprob < -0.8:
            continue
        if s.compression_ratio > 2.4 or s.avg_logprob < -1.2:
            continue
        words = [w for w in (s.words or []) if w.word.strip()]
        if not words or sum(w.probability for w in words) / len(words) < 0.35:
            continue
        # the same short line over and over ("Stop!" x15) is a hallucination loop
        recent = (recent + [norm])[-4:]
        if recent.count(norm) >= 3:
            continue
        kept += [{"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word.strip()} for w in words]
    if sc.get("align", True) and kept:  # exact word times (whisper's own are up to ~0.4 s early)
        from .align import align_words
        kept = align_words(audio, kept, log)
    wav.unlink(missing_ok=True)
    for old in work.glob(f"{video.stem}.*.words.json"):
        old.unlink()
    cache.write_text(json.dumps(kept))
    log(f"    {video.name}: {len(kept)} words")
    return kept


# ---------------------------------------------------------------- cues

MAX_CUE_S = 3.5      # a subtitle never runs ahead of the speech for long
FILL = 0.8           # ≤ 2 lines of ≤ 0.8 x max_chars x 2 characters
PAUSE_WORD_S = 0.9   # whisper stretches a word over a pause / speaker change: break after it


def make_cues(words: list[dict], max_chars: int, dur: float) -> list[dict]:
    """Group words into readable subtitles that stay in sync: ≤ 2 short lines, ≤ 3.5 s, a new subtitle on
    every pause, sentence end or stretched word (= a different person talking)."""
    merged: list[dict] = []
    for w in words:  # whisper splits "Uh-huh" into "Uh" + "-huh": one word, timed from its first part
        if merged and re.match(r"[-'’]\w", w["word"]) and w["start"] - merged[-1]["end"] < 0.3:
            merged[-1] = {**merged[-1], "word": merged[-1]["word"] + w["word"], "end": w["end"]}
        else:
            merged.append(dict(w))
    words = [{**w, "end": min(w["end"], w["start"] + PAUSE_WORD_S)} | ({"pause": True} if w["end"] - w["start"] > PAUSE_WORD_S else {})
             for w in merged]
    cues, cur = [], []

    def flush():
        if cur:
            cues.append({"start": cur[0]["start"], "end": cur[-1]["end"], "words": [w["word"] for w in cur],
                         "times": [w["start"] for w in cur]})

    for w in words:
        text = " ".join(x["word"] for x in cur + [w])
        if cur and (w["start"] - cur[-1]["end"] > 0.6 or cur[-1].get("pause")):
            flush()
            cur = []
        elif cur and (len(text) > max_chars * 2 * FILL or w["end"] - cur[0]["start"] > MAX_CUE_S):
            # full: break after the last comma/full stop in the second half if there is one, so a
            # sentence isn't split in an awkward place; the rest carries over to the next subtitle
            cut = max((i for i, x in enumerate(cur[:-1]) if re.search(r"[.,!?;:]$", x["word"])
                       and len(" ".join(y["word"] for y in cur[:i + 1])) >= max_chars * 0.7), default=None)
            if cut is not None:
                rest = cur[cut + 1:]
                cur = cur[:cut + 1]
                flush()
                cur = rest
            else:
                flush()
                cur = []
        cur.append(w)
        if re.search(r"[.!?]$", w["word"]) and len(" ".join(x["word"] for x in cur)) > max_chars * 0.6:
            flush()
            cur = []
    flush()
    for i, c in enumerate(cues):
        nxt = cues[i + 1]["start"] if i + 1 < len(cues) else dur
        c["end"] = min(max(c["end"] + 0.35, c["start"] + 0.9), nxt - 0.05, dur)
        c["lines"] = _two_lines(" ".join(c["words"]), max_chars)
    return [c for c in cues if c["end"] - c["start"] > 0.2]


def _two_lines(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    words = text.split()
    best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    return [" ".join(words[:best]), " ".join(words[best:])]


def _ts(t: float) -> str:
    h, rem = divmod(int(t), 3600)
    m, s = divmod(rem, 60)
    return f"{h:02}:{m:02}:{s:02},{int(round((t - int(t)) * 1000)) % 1000:03}"


def write_srt(cues: list[dict], path: Path) -> None:
    path.write_text("\n".join(f"{i}\n{_ts(c['start'])} --> {_ts(c['end'])}\n" + "\n".join(c["lines"]) + "\n"
                              for i, c in enumerate(cues, 1)))


# ---------------------------------------------------------------- rendering

def _cue_png(lines: list[str], W: int, band_h: int, size: int, path: Path, upto: int | None = None) -> None:
    """Style C: white Helvetica Neue Regular in one rounded light-dark box, bottom-aligned.
    Word sync (user's choice "A"): with `upto`, only the first `upto` words are drawn, each in its final
    position (the line builds up word by word without jumping), and the box grows with the text."""
    f = ImageFont.truetype(FONT, size, index=FONT_INDEX)
    img = Image.new("RGBA", (W, band_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    asc, desc = f.getmetrics()
    lh, gap = asc + desc, int(size * 0.12)
    pad_y, pad_x = int(size * 0.24), int(size * 0.45)
    left = upto if upto is not None else 10 ** 6
    shown = []                                   # (x, text) per visible line
    for ln in lines:
        ws = ln.split()
        take, left = ws[: max(0, left)], left - len(ws)
        if not take:
            break
        shown.append(((W - d.textlength(ln, font=f)) / 2, " ".join(take)))
    if not shown:
        img.save(path)
        return
    text_h = lh * len(lines) + gap * (len(lines) - 1)
    vis_h = lh * len(shown) + gap * (len(shown) - 1)
    y = band_h - text_h - pad_y
    x0 = min(x for x, _ in shown)
    x1 = max(x + d.textlength(t, font=f) for x, t in shown)
    d.rounded_rectangle([x0 - pad_x, y - pad_y, x1 + pad_x, y + vis_h + pad_y * 0.6], int(size * 0.3), fill=BOX)
    for x, t in shown:
        d.text((x, y), t, font=f, fill=(255, 255, 255, 255))
        y += lh + gap
    img.save(path)


def burn(video: Path, cues: list[dict], cfg: dict, work: Path, vertical: bool, dest: Path | None = None) -> None:
    """Overlay the cues onto `video` (written to `dest`, default: replace `video`). With word sync each cue
    is shown word by word, every word appearing exactly at its (forced-aligned) start time."""
    dest = dest or video
    info = ff.probe(video)
    W, H = info.width, info.height
    sc = cfg["subtitles"]
    size = int(W * sc["size_vertical"]) if vertical else int(H * sc["size"])
    band_h = int(size * 3.6)
    bottom = int(H * (sc["bottom_vertical"] if vertical else sc["bottom"]))  # gap under the band
    d = work / f"{video.stem}_cues"
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("*.png"):
        old.unlink()
    blank = d / "blank.png"
    Image.new("RGBA", (W, band_h), (0, 0, 0, 0)).save(blank)
    entries, t = [], 0.0
    word_sync = sc.get("word_sync", False)  # user 2026-11-23: full sentences are fine
    for i, c in enumerate(cues):
        if c["start"] > t:
            entries.append((blank, c["start"] - t))
        times = c.get("times") if word_sync else None
        steps = list(enumerate(times, 1)) if times else [(None, c["start"])]
        for k, (n, ts) in enumerate(steps):
            p = d / f"c{i:04}_{k:02}.png"
            _cue_png(c["lines"], W, band_h, size, p, upto=n)
            a = max(t, ts if k else c["start"])
            b = steps[k + 1][1] if k + 1 < len(steps) else c["end"]
            b = min(max(b, a + 0.02), c["end"])
            entries.append((p, b - a))
            t = b
    entries.append((blank, max(0.1, info.duration - t)))
    lst = d / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\nduration {du:.3f}\n" for p, du in entries) + f"file '{blank.name}'\n")
    tmp = dest.with_name(dest.stem + ".subs-tmp.mp4")
    ff.run(["-i", video, "-f", "concat", "-safe", "0", "-i", lst,
            "-filter_complex", f"[1:v]format=rgba[s];[0:v][s]overlay=0:H-h-{bottom}:eof_action=pass,format=yuv420p[v]",
            "-map", "[v]", *(["-map", "0:a", "-c:a", "copy"] if info.has_audio else []),
            *ff.video_codec_args(cfg, W, H, info.fps), "-movflags", "+faststart", tmp])
    tmp.replace(dest)


# ---------------------------------------------------------------- whole output folder

STYLE = "C-sentence-aligned-2"  # bump when the look changes: videos are re-burned from their clean copies


def add_subtitles(out: Path, cfg: dict, log=print) -> dict:
    """Subtitle the long video and every Short in an output folder. A fresh video is moved to
    .work/subtitles/clean/ and the subtitled version is written in its place, so subtitles are never
    burned twice and a new subtitle style only needs a re-burn from the clean copy (no re-render)."""
    sc = cfg["subtitles"]
    work = out / ".work" / "subtitles"
    work.mkdir(parents=True, exist_ok=True)
    state_p = work / "burned.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {}
    report = {}
    videos = sorted((out / "youtube").glob("*.mp4"))  # Shorts have their own word-by-word captions (shorts.py)
    clean_dir = work / "clean"
    for v in videos:
        if ".subs-tmp." in v.name or ".rendering." in v.name:
            continue
        rel = str(v.relative_to(out))
        st = v.stat()
        rec = state.get(rel)
        clean = clean_dir / rel
        if isinstance(rec, list) and rec == [st.st_size, int(st.st_mtime)]:
            report[rel] = "already subtitled (old style; re-render to restyle)"
            continue
        if isinstance(rec, dict) and rec.get("out") == [st.st_size, int(st.st_mtime)]:
            if rec.get("style") == STYLE or not clean.exists():
                report[rel] = "already subtitled"
                continue
            log(f"  subtitles: new style, re-burning {v.name} from its clean copy…")
        else:  # a freshly rendered video: keep it as the clean copy
            clean.parent.mkdir(parents=True, exist_ok=True)
            v.replace(clean)
        vertical = "shorts" in v.parts
        if not ff.probe(clean).has_audio:
            shutil.copy2(clean, v)
            report[rel] = "no audio"
            continue
        log(f"  subtitles: transcribing {v.name}…")
        words = transcribe_dialogue(clean, work, cfg, log)
        dur = ff.probe(clean).duration
        cues = make_cues(words, sc["max_chars_vertical"] if vertical else sc["max_chars"], dur)
        if not vertical and cues:
            write_srt(cues, out / "youtube" / "subtitles.srt")
        if not cues:
            shutil.copy2(clean, v)
            report[rel] = "no speech"
            st = v.stat()
            state[rel] = {"out": [st.st_size, int(st.st_mtime)], "style": STYLE}
            continue
        log(f"  subtitles: burning {len(cues)} lines into {v.name} …")
        burn(clean, cues, cfg, work, vertical, dest=v)
        st = v.stat()
        state[rel] = {"out": [st.st_size, int(st.st_mtime)], "style": STYLE}
        state_p.write_text(json.dumps(state, indent=1))
        report[rel] = f"{len(cues)} lines"
    state_p.write_text(json.dumps(state, indent=1))
    (out / "youtube" / "captions.srt").unlink(missing_ok=True)  # replaced by subtitles.srt
    return report
