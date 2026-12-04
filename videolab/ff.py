"""Thin wrappers around ffmpeg / ffprobe."""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


class FFmpegError(RuntimeError):
    pass


def _find(name: str) -> str:
    """Prefer a native Apple Silicon build (/opt/homebrew) over an Intel one running under Rosetta."""
    override = os.environ.get(f"VIDEOLAB_{name.upper()}")
    if override:
        return override
    native = Path("/opt/homebrew/bin") / name
    if native.exists() and platform.machine() == "arm64":
        return str(native)
    return shutil.which(name) or name


FFMPEG = _find("ffmpeg")
FFPROBE = _find("ffprobe")


def run(args: list[str], *, capture: bool = False) -> subprocess.CompletedProcess:
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *map(str, args)]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        tail = proc.stderr.decode(errors="replace")[-2000:]
        raise FFmpegError(f"ffmpeg failed ({proc.returncode}):\n{tail}")
    return proc


def pipe(args: list[str]) -> subprocess.Popen:
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", *map(str, args)]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


@dataclass
class MediaInfo:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool


def probe(path: str | Path) -> MediaInfo:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, check=True,
    ).stdout
    data = json.loads(out)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if v is None:
        raise FFmpegError(f"{path} has no video stream")
    num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    w, h = int(v["width"]), int(v["height"])
    if abs(rot) in (90, 270):
        w, h = h, w
    return MediaInfo(
        duration=float(data["format"].get("duration") or v.get("duration") or 0),
        width=w,
        height=h,
        fps=round(fps, 3) if fps > 0 else 30.0,
        has_audio=any(s["codec_type"] == "audio" for s in data["streams"]),
    )


def video_codec_args(cfg: dict, width: int = 1920, height: int = 1080, fps: float = 30) -> list[str]:
    r = cfg["render"]
    if r.get("encoder") == "x264":
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"]
    scale = float(r.get("bitrate_scale", 1.0))
    big = height >= 2000 or width >= 3000
    if big and r.get("hevc_for_4k", True) and hevc_hw_available():
        # HEVC needs roughly half the bits of H.264: 4K30 ≈ 17 Mbps, 4K60 ≈ 35 Mbps (YouTube accepts HEVC).
        # No -allow_sw: Apple's software HEVC fallback is extremely slow.
        kbps = int(width * height * min(fps, 60) * 0.07 * scale / 1000)
        return ["-c:v", "hevc_videotoolbox", "-tag:v", "hvc1", "-b:v", f"{kbps}k",
                "-maxrate", f"{int(kbps * 1.5)}k", "-bufsize", f"{kbps * 2}k", "-pix_fmt", "yuv420p"]
    # H.264: ~0.13 bits/pixel up to 1080p (1080p60 ≈ 16 Mbps); 0.10 at 4K (4K60 ≈ 50 Mbps), in line
    # with YouTube's recommended upload bitrates
    kbps = int(width * height * min(fps, 60) * (0.10 if big else 0.13) * scale / 1000)
    return ["-c:v", "h264_videotoolbox", "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.5)}k",
            "-bufsize", f"{kbps * 2}k", "-pix_fmt", "yuv420p", "-allow_sw", "1"]


_HEVC_OK: bool | None = None


def hevc_hw_available() -> bool:
    """True if the HEVC hardware encoder opens (it doesn't in Intel ffmpeg builds under Rosetta)."""
    global _HEVC_OK
    if _HEVC_OK is None:
        proc = subprocess.run(
            [FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:d=0.2",
             "-c:v", "hevc_videotoolbox", "-b:v", "5M", "-f", "null", "-"], capture_output=True)
        _HEVC_OK = proc.returncode == 0
    return _HEVC_OK


AUDIO_ARGS = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
