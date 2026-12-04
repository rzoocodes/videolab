"""Signal analysis: loudness, motion, scene cuts, speech -> per-second excitement score."""
from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np

from . import ff

SR = 16000            # analysis audio sample rate
HOP = 0.1             # seconds per loudness frame
MOTION_FPS = 4        # frames per second sampled for motion
MOTION_W, MOTION_H = 64, 36


def extract_audio(src: Path, wav: Path) -> None:
    ff.run(["-i", src, "-vn", "-ac", "1", "-ar", SR, "-c:a", "pcm_s16le", wav])


def loudness_db(wav: Path) -> np.ndarray:
    """RMS level in dBFS for every HOP-second frame."""
    with wave.open(str(wav)) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    n = int(SR * HOP)
    frames = len(pcm) // n
    if frames == 0:
        return np.zeros(0)
    rms = np.sqrt(np.mean(pcm[: frames * n].reshape(frames, n) ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-9)


def motion(src: Path, duration: float) -> tuple[np.ndarray, list[float]]:
    """Mean abs frame difference (0-255) per sampled frame, plus detected hard scene cuts."""
    proc = ff.pipe(["-hwaccel", "auto", "-i", src, "-map", "0:v:0", "-an", "-vf",
                    f"fps={MOTION_FPS},scale={MOTION_W}:{MOTION_H},format=gray",
                    "-f", "rawvideo", "-"])
    size = MOTION_W * MOTION_H
    prev = None
    diffs, cuts = [], []
    i = 0
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        f = np.frombuffer(buf, dtype=np.uint8).astype(np.int16)
        if prev is None:
            diffs.append(0.0)
        else:
            d = float(np.mean(np.abs(f - prev)))
            diffs.append(d)
            # Histogram distance is robust to camera pans; a big jump means a hard cut.
            h1 = np.bincount(prev // 16, minlength=16) / size
            h2 = np.bincount(f // 16, minlength=16) / size
            if np.abs(h1 - h2).sum() > 0.6 and d > 25:
                cuts.append(round(i / MOTION_FPS, 2))
        prev = f
        i += 1
    proc.wait()
    return np.array(diffs), cuts


def _per_second(arr: np.ndarray, rate: float, seconds: int, fn=np.mean) -> np.ndarray:
    out = np.zeros(seconds)
    for s in range(seconds):
        chunk = arr[int(s * rate): int((s + 1) * rate)]
        out[s] = fn(chunk) if len(chunk) else (out[s - 1] if s else 0)
    return out


def _rank(x: np.ndarray) -> np.ndarray:
    """Percentile-rank normalise to 0..1 (robust to very loud or very quiet recordings)."""
    if len(x) == 0 or np.ptp(x) == 0:
        return np.zeros_like(x, dtype=float)
    order = x.argsort().argsort()
    return order / max(len(x) - 1, 1)


def _smooth(x: np.ndarray, k: int = 3) -> np.ndarray:
    if len(x) < k:
        return x
    return np.convolve(x, np.ones(k) / k, mode="same")


def quiet_ranges(db: np.ndarray, threshold: float, min_len: float) -> list[list[float]]:
    out, start = [], None
    for i, v in enumerate(np.append(db, 0.0)):  # sentinel closes the last run
        t = i * HOP
        if v < threshold and start is None:
            start = t
        elif v >= threshold and start is not None:
            if t - start >= min_len:
                out.append([round(start, 2), round(t, 2)])
            start = None
    return out


def static_ranges(mot: np.ndarray, threshold: float, min_len: float) -> list[list[float]]:
    out, start = [], None
    for i, v in enumerate(np.append(mot, 999.0)):
        t = i / MOTION_FPS
        if v < threshold and start is None:
            start = t
        elif v >= threshold and start is not None:
            if t - start >= min_len:
                out.append([round(start, 2), round(t, 2)])
            start = None
    return out


def analyze(src: Path, work: Path, cfg: dict, log=print) -> dict:
    cache = work / "analysis.json"
    if cache.exists():
        log("  analysis: cached")
        return json.loads(cache.read_text())

    info = ff.probe(src)
    seconds = max(1, int(np.ceil(info.duration)))
    log(f"  video: {info.width}x{info.height} @ {info.fps}fps, {info.duration:.1f}s")

    db = np.full(int(info.duration / HOP), -90.0)
    wav = work / "audio.wav"
    if info.has_audio:
        log("  analysing audio…")
        extract_audio(src, wav)
        db = loudness_db(wav)

    log("  analysing motion & scene cuts…")
    mot, cuts = motion(src, info.duration)

    transcript = {"segments": [], "language": None}
    if info.has_audio and cfg["transcribe"]["commentary"] != "no":
        from .transcribe import transcribe
        log(f"  transcribing (whisper {cfg['transcribe']['model']})…")
        transcript = transcribe(wav, cfg["transcribe"]["model"], cfg["transcribe"]["language"])

    words = [w for s in transcript["segments"] for w in s["words"]]
    speech_sec = np.zeros(seconds)
    for w in words:
        for s in range(int(w["start"]), min(seconds, int(w["end"]) + 1)):
            speech_sec[s] = 1
    speech_ratio = float(speech_sec.mean()) if seconds else 0.0
    wpm = len(words) / max(info.duration / 60, 1e-6)
    mode = cfg["transcribe"]["commentary"]
    has_commentary = mode == "yes" or (mode == "auto" and speech_ratio > 0.25 and wpm > 40)

    # Per-second features
    loud = _per_second(db, 1 / HOP, seconds, fn=lambda c: np.percentile(c, 90))
    onset = np.maximum(0, np.diff(loud, prepend=loud[:1]))
    mov = _per_second(mot, MOTION_FPS, seconds)
    cut_density = np.zeros(seconds)
    for c in cuts:
        if int(c) < seconds:
            cut_density[int(c)] += 1
    word_rate = np.zeros(seconds)
    for w in words:
        if int(w["start"]) < seconds:
            word_rate[int(w["start"])] += 1

    score = (0.40 * _rank(loud) + 0.20 * _rank(onset) + 0.25 * _rank(mov)
             + 0.05 * _rank(_smooth(cut_density, 5))
             + (0.10 * _rank(word_rate) if has_commentary else 0))
    score = _smooth(score, 3)
    if np.ptp(score) > 0:
        score = (score - score.min()) / np.ptp(score)

    speech_floor = float(np.percentile(db, 20)) if len(db) else -60
    analysis = {
        "source": str(src),
        "duration": info.duration,
        "width": info.width,
        "height": info.height,
        "fps": info.fps,
        "has_audio": info.has_audio,
        "has_commentary": bool(has_commentary),
        "speech_ratio": round(speech_ratio, 3),
        "words_per_minute": round(wpm, 1),
        "scene_cuts": cuts,
        "score": [round(float(x), 3) for x in score],
        "loudness": [round(float(x), 1) for x in loud],
        "motion": [round(float(x), 2) for x in mov],
        # dead air = quiet relative to this recording's own floor and absolute silence
        "quiet": quiet_ranges(db, min(-45.0, speech_floor - 3), cfg["edit"]["max_pause"]),
        "static": static_ranges(mot, 0.6, cfg["edit"]["static_min"]),
        "transcript": transcript,
    }
    cache.write_text(json.dumps(analysis))
    log(f"  commentary detected: {has_commentary} (speech {speech_ratio:.0%}, {wpm:.0f} wpm)")
    return analysis
