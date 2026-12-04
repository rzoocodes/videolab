"""Long-form YouTube edit: remove dead air / frozen screens / boring stretches, normalise loudness."""
from __future__ import annotations

import bisect
from pathlib import Path

from . import ff
from .planner import Plan


def _merge(ranges: list[list[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + 0.05:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def keep_ranges(analysis: dict, plan: Plan, cfg: dict) -> list[list[float]]:
    e = cfg["edit"]
    dur = analysis["duration"]
    words = [(w["start"], w["end"]) for s in analysis["transcript"]["segments"] for w in s["words"]]
    starts = [w[0] for w in words]

    def has_speech(a: float, b: float) -> bool:
        i = bisect.bisect_left(starts, a) - 1
        for s, t in words[max(i, 0):]:
            if s >= b:
                break
            if s < b and t > a:
                return True
        return False

    remove: list[list[float]] = []
    pad = min(0.3, e["max_pause"] / 2)
    if e["cut_silence"]:
        for a, b in analysis["quiet"]:
            if b - a > e["max_pause"] and not has_speech(a + pad, b - pad):
                remove.append([a + pad, b - pad])
    if e["cut_static"]:
        for a, b in analysis["static"]:
            if not has_speech(a, b):
                remove.append([a + 0.5, b - 0.5])
    if e["apply_ai_cuts"]:
        remove += [[c.start, c.end] for c in plan.cuts]

    remove = _merge([[max(0, a), min(dur, b)] for a, b in remove if b - a > 0.2])
    keep, t = [], 0.0
    for a, b in remove:
        if a - t > 0.3:
            keep.append([round(t, 3), round(a, 3)])
        t = b
    if dur - t > 0.3:
        keep.append([round(t, 3), round(dur, 3)])
    return keep or [[0.0, dur]]


class TimeMap:
    """Maps original-video timestamps to timestamps in the edited video."""

    def __init__(self, keep: list[list[float]]):
        self.keep = keep
        self.offsets = []
        acc = 0.0
        for a, b in keep:
            self.offsets.append(acc)
            acc += b - a
        self.total = acc

    def __call__(self, t: float) -> float | None:
        for (a, b), off in zip(self.keep, self.offsets):
            if a <= t <= b:
                return off + (t - a)
            if t < a:
                return off  # t was cut: snap to the next kept moment
        return None


def _fit_args(w: int, h: int) -> str:
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"


UPSCALE_TARGETS = {"4k": (3840, 2160), "2160p": (3840, 2160), "1440p": (2560, 1440)}


def output_size(analysis: dict, cfg: dict) -> tuple[int, int]:
    """Final long-form resolution: the source size, or the upscale target if that is bigger."""
    w, h = analysis["width"], analysis["height"]
    target = UPSCALE_TARGETS.get(str(cfg["edit"].get("upscale") or "").lower())
    if target and h < w and target[1] > h:
        return target
    if target and h >= w and target[1] > w:  # vertical source: scale the short side
        return target[1], target[0]
    return w, h


def enhance_chain(analysis: dict, cfg: dict) -> str:
    """Optional denoise -> sharpen -> Lanczos upscale (denoise first so compression blocks
    don't get magnified; sharpen before scaling because it's 4x cheaper at the source size)."""
    e = cfg["edit"]
    w, h = output_size(analysis, cfg)
    steps = []
    if (w, h) != (analysis["width"], analysis["height"]) or e.get("enhance"):
        if e.get("denoise", True):
            steps.append("hqdn3d=1.2:1.2:2.5:2.5")
        if float(e.get("sharpen", 0.4)) > 0:
            # unsharp is ~2x faster than cas here; luma only so colour noise isn't boosted
            steps.append(f"unsharp=5:5:{float(e.get('sharpen', 0.4)) * 1.5:.2f}:5:5:0.0")
    if (w, h) != (analysis["width"], analysis["height"]):
        steps.append(f"scale={w}:{h}:flags=lanczos:force_original_aspect_ratio=decrease,"
                     f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    return ("," + ",".join(steps)) if steps else ""


def render_edit(src: Path, out: Path, analysis: dict, keep: list[list[float]], cfg: dict, work: Path) -> None:
    """Render into a temporary file and swap it in at the end, so the finished video is never half-written
    (the Library / a player keeps the previous version until the new one is complete)."""
    tmp = out.with_name(out.stem + ".rendering.mp4")
    tmp.unlink(missing_ok=True)
    _render_edit(src, tmp, analysis, keep, cfg, work)
    tmp.replace(out)


def _render_edit(src: Path, out: Path, analysis: dict, keep: list[list[float]], cfg: dict, work: Path) -> None:
    fps = analysis["fps"] or 30
    has_audio = analysis["has_audio"]
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in keep)
    lufs = cfg["edit"]["loudness"]
    ow, oh = output_size(analysis, cfg)
    graph = [f"[0:v]fps={fps},select='{expr}',setpts=N/FRAME_RATE/TB{enhance_chain(analysis, cfg)}[v]"]
    if has_audio:
        graph.append(f"[0:a]aselect='{expr}',asetpts=N/SR/TB,"
                     f"loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000[a]")
    script = work / "edit_filter.txt"
    script.write_text(";\n".join(graph))

    body = work / "edit_body.mp4" if (cfg["edit"]["intro"] or cfg["edit"]["outro"]) else out
    maps = ["-map", "[v]"] + (["-map", "[a]"] if has_audio else [])
    ff.run(["-i", src, "-/filter_complex", script, *maps,
            *ff.video_codec_args(cfg, ow, oh, fps),
            *(ff.AUDIO_ARGS if has_audio else []), "-movflags", "+faststart", body])

    if body != out:
        _wrap_intro_outro(body, out, analysis, cfg)


def _wrap_intro_outro(body: Path, out: Path, analysis: dict, cfg: dict) -> None:
    root = Path(cfg["_root"])
    parts = [p for p in (cfg["edit"]["intro"], None, cfg["edit"]["outro"])]
    inputs, labels = [], []
    (w, h), fps = output_size(analysis, cfg), analysis["fps"]
    graph = []
    for p in parts:
        path = body if p is None else (root / p)
        idx = len(inputs) // 2
        inputs += ["-i", path]
        info = ff.probe(path)
        graph.append(f"[{idx}:v]{_fit_args(w, h)},fps={fps},format=yuv420p[v{idx}]")
        if info.has_audio:
            graph.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo[a{idx}]")
        else:
            graph.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{info.duration}[a{idx}]")
        labels.append(f"[v{idx}][a{idx}]")
    n = len(labels)
    graph.append(f"{''.join(labels)}concat=n={n}:v=1:a=1[v][a]")
    ff.run([*inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
            *ff.video_codec_args(cfg, w, h, fps), *ff.AUDIO_ARGS, "-movflags", "+faststart", out])


def _ts(t: float) -> str:
    h, rem = divmod(int(t), 3600)
    m, s = divmod(rem, 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def write_srt(analysis: dict, tmap: TimeMap, path: Path) -> bool:
    entries = []
    for seg in analysis["transcript"]["segments"]:
        a, b = tmap(seg["start"]), tmap(seg["end"])
        if a is None or b is None or b - a < 0.2:
            continue
        entries.append((a, b, seg["text"]))
    if not entries:
        return False
    path.write_text("\n".join(f"{i}\n{_ts(a)} --> {_ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(entries, 1)))
    return True


def chapter_lines(plan: Plan, tmap: TimeMap) -> list[str]:
    """YouTube chapters: first at 0:00, >= 3 entries, each >= 10 s apart."""
    out: list[tuple[float, str]] = []
    for c in plan.chapters:
        t = tmap(c.start)
        if t is None:
            continue
        t = 0.0 if not out else t
        if out and t - out[-1][0] < 10:
            continue
        out.append((t, c.title))
    if len(out) < 3:
        return []

    def fmt(t: float) -> str:
        h, rem = divmod(int(t), 3600)
        m, s = divmod(rem, 60)
        return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"

    return [f"{fmt(t)} {title}" for t, title in out]
