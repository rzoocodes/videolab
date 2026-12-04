"""Background music for silent footage: pick tracks, find beats, build the soundtrack filter."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import ff

AUDIO_EXT = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg"}
SR = 11025
HOP = 128


def tracks(cfg: dict) -> list[Path]:
    folder = cfg["music"].get("folder")
    if not folder:
        return []
    d = Path(cfg["_root"]) / folder
    return sorted(p for p in d.glob("*") if p.suffix.lower() in AUDIO_EXT) if d.exists() else []


def pick(cfg: dict, key: str, n: int = 1) -> list[Path]:
    """Deterministic per video (same video -> same music on re-render), different across videos."""
    ts = tracks(cfg)
    if not ts:
        return []
    start = int(hashlib.md5(key.encode()).hexdigest(), 16) % len(ts)
    return [ts[(start + i) % len(ts)] for i in range(min(n, len(ts)))]


def _decode(path: Path) -> np.ndarray:
    proc = ff.pipe(["-i", path, "-vn", "-ac", "1", "-ar", SR, "-f", "s16le", "-"])
    raw = proc.stdout.read()
    proc.wait()
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def analyse(path: Path) -> dict:
    """Beat times, tempo, duration and a 'loud section' start (skips quiet intros). Cached per track."""
    cache = path.with_name(f".{path.name}.beats.json")
    if cache.exists() and cache.stat().st_mtime >= path.stat().st_mtime:
        return json.loads(cache.read_text())
    pcm = _decode(path)
    dur = len(pcm) / SR
    n = len(pcm) // HOP
    if n < 16:
        info = {"duration": dur, "bpm": 0, "beats": [], "hot_start": 0.0}
        cache.write_text(json.dumps(info))
        return info
    energy = np.log1p(np.square(pcm[: n * HOP].reshape(n, HOP)).sum(1) * 100)
    onset = np.maximum(0, np.diff(energy, prepend=energy[0]))
    onset -= onset.mean()
    fps = SR / HOP
    # tempo: autocorrelation peak between 70 and 180 BPM
    ac = np.correlate(onset, onset, mode="full")[len(onset) - 1:]
    lo, hi = int(fps * 60 / 180), int(fps * 60 / 70)
    k = lo + int(np.argmax(ac[lo:hi]))
    # parabolic interpolation around the peak: sub-frame tempo, so beats don't drift over a long track
    y0, y1, y2 = ac[k - 1], ac[k], ac[k + 1]
    denom = y0 - 2 * y1 + y2
    lag = float(k + (0.5 * (y0 - y2) / denom if denom else 0.0))
    period = lag / fps
    count = int((n - 1) / lag)
    idx = np.arange(count) * lag

    def grid_energy(phase: float) -> float:
        pos = np.round(phase + idx).astype(int)
        return float(onset[pos[pos < n]].sum())

    best_phase = max(range(int(lag)), key=grid_energy)
    beats = [round(float((best_phase + i * lag) / fps), 3) for i in range(count) if best_phase + i * lag < n]
    # where the track gets going: first time the 8 s rolling energy reaches its 60th percentile
    win = int(8 * fps)
    roll = np.convolve(energy, np.ones(win) / win, mode="valid") if n > win else energy
    hot = int(np.argmax(roll >= np.percentile(roll, 60)))
    info = {"duration": round(dur, 2), "bpm": round(60 / period, 1), "beats": beats,
            "hot_start": round(hot / fps, 2)}
    cache.write_text(json.dumps(info))
    return info


def snap(t: float, beats: list[float], within: float = 0.6) -> float:
    """Move t to the nearest beat if one is close."""
    if not beats:
        return t
    i = int(np.searchsorted(beats, t))
    cands = [beats[j] for j in (i - 1, i) if 0 <= j < len(beats)]
    best = min(cands, key=lambda b: abs(b - t))
    return best if abs(best - t) <= within else t


def soundtrack(cfg: dict, key: str, duration: float, first_input: int, hot: bool) -> tuple[list, str, list[float]]:
    """ffmpeg inputs + filter producing [music] of exactly `duration` seconds, plus beat times
    (relative to the video). `hot` starts at the energetic part (for Shorts)."""
    n_needed = 1
    picks = pick(cfg, key, n=8)
    if not picks:
        return [], "", []
    infos = [analyse(p) for p in picks]
    offset = infos[0]["hot_start"] if hot else 0.0
    covered = infos[0]["duration"] - offset
    while covered < duration and n_needed < len(picks):
        covered += infos[n_needed]["duration"] - 3  # 3 s crossfades
        n_needed += 1
    inputs, labels, graph = [], [], []
    for i in range(n_needed):
        ss = offset if i == 0 else 0.0
        inputs += ["-ss", f"{ss:.2f}", "-i", picks[i]]
        labels.append(f"[{first_input + i}:a]")
    if n_needed == 1:
        chain = f"{labels[0]}aresample=48000,aformat=channel_layouts=stereo"
        loop = "" if covered >= duration else ",aloop=loop=-1:size=2e9"
        graph.append(chain + loop + "[m0]")
        cur = "[m0]"
    else:
        cur = labels[0]
        for i in range(1, n_needed):
            out = f"[x{i}]"
            graph.append(f"{cur}{labels[i]}acrossfade=d=3:c1=tri:c2=tri{out}")
            cur = out
    fade_out = max(0.0, duration - 2.0)
    graph.append(f"{cur}atrim=0:{duration:.3f},asetpts=N/SR/TB,afade=t=in:d=0.4,"
                 f"afade=t=out:st={fade_out:.3f}:d=2,loudnorm=I={cfg['music']['loudness']}:TP=-1.5:LRA=11,"
                 f"aresample=48000[music]")
    beats = [round(b - offset, 3) for b in infos[0]["beats"] if 0 <= b - offset <= duration]
    return inputs, ";".join(graph), beats
