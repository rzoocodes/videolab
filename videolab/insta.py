"""Insta360 / dual-fisheye 360 footage: pairing, analysis, virtual-camera planning and rendering.

Layout convention used everywhere: a side-by-side dual fisheye with the rider-facing lens on the left
and the road-facing lens on the right (that is how .lrv proxies are stored; .insv originals carry the
two lenses as separate streams and get stacked into the same layout). With v360 input=dfisheye this
puts the road at yaw 0 and the rider at yaw 180.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from fractions import Fraction
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import ff, music

SECTORS = 12          # 30-degree slices around the horizon
A_FPS = 4             # analysis frame rate
EQ_W, EQ_H = 192, 96  # analysis equirect size


# ---------------------------------------------------------------- files

@dataclass
class Source360:
    render: Path          # file used for final rendering (full-res .insv when available)
    proxy: Path           # file used for analysis (fast .lrv when available)
    render_is_pair: bool  # render file stores the lenses as two streams


def _streams(path: Path) -> int:
    out = __import__("subprocess").run(
        [ff.FFPROBE, "-v", "error", "-select_streams", "v", "-show_entries", "stream=index", "-of", "csv=p=0",
         str(path)], capture_output=True, text=True).stdout
    return len([l for l in out.splitlines() if l.strip()])


def locate(path: Path, cfg: dict) -> Source360:
    """Given an .lrv or .insv, find its partner (VID_<ts>_00_<n>.insv <-> LRV_<ts>_01_<n>.lrv)."""
    m = re.match(r"(?:VID|LRV)_(\d{8}_\d{6})_\d{2}_(\d+)", path.name)
    insv = lrv = None
    if path.suffix.lower() == ".insv":
        insv = path
    else:
        lrv = path
    if m:
        ts, n = m.groups()
        if insv is None:
            cand = path.with_name(f"VID_{ts}_00_{n}.insv")
            insv = cand if cand.exists() else None
        if lrv is None:
            cand = path.with_name(f"LRV_{ts}_01_{n}.lrv")
            lrv = cand if cand.exists() else None
    render = insv if (insv and cfg["source"]["prefer_original"]) else (lrv or path)
    proxy = lrv or render
    return Source360(render=render, proxy=proxy, render_is_pair=_streams(render) >= 2)


def stitch_input(pair: bool, idx: int = 0) -> str:
    """Filter snippet producing [dfe] in the rider-left / road-right layout."""
    if pair:
        return f"[{idx}:v:1][{idx}:v:0]hstack=inputs=2[dfe]"
    return f"[{idx}:v:0]null[dfe]"


def v360(cfg: dict, w: int, h: int, yaw: float, pitch: float, fov: float, out: str = "flat",
         name: str = "cam", interp: str = "cubic") -> str:
    lens = cfg["source"]["lens_fov"]
    if out == "flat":
        hf, vf = _fovs(fov, w, h)
    else:
        hf, vf = _sg_fovs(fov, w, h)
    return (f"v360@{name}=input=dfisheye:output={out}:ih_fov={lens}:iv_fov={lens}:"
            f"h_fov={hf:.2f}:v_fov={vf:.2f}:yaw={yaw:.2f}:pitch={pitch:.2f}:w={w}:h={h}:interp={interp}:"
            # without reset_rot, yaw/pitch commands ADD to the current rotation; with it they're absolute
            f"reset_rot=1")


def _fovs(fov: float, w: int, h: int) -> tuple[float, float]:
    """`fov` is the field of view across the LONGER side; derive the other from the aspect ratio."""
    long_, short = max(w, h), min(w, h)
    other = math.degrees(2 * math.atan(math.tan(math.radians(fov / 2)) * short / long_))
    return (fov, other) if w >= h else (other, fov)


def _sg_fovs(fov: float, w: int, h: int) -> tuple[float, float]:
    """Stereographic: `fov` across the shorter side, the longer side scaled up (max 359)."""
    k = max(w, h) / min(w, h)
    other = min(350.0, 4 * math.degrees(math.atan(math.tan(math.radians(min(fov, 340) / 4)) * k)))
    return (fov, other) if w <= h else (other, fov)


def view_filter(cfg: dict, pair: bool, view: str, w: int, h: int) -> str:
    """Complete filter_complex for grabbing a still from a named view (thumbnails)."""
    if view == "planet":
        return f"{stitch_input(pair)};[dfe]{v360(cfg, w, h, 0, -90, 290, out='sg')}"
    v = cfg["source"]["views"][view]
    return f"{stitch_input(pair)};[dfe]{v360(cfg, w, h, v['yaw'], v['pitch'], v['fov'])}"


# ---------------------------------------------------------------- analysis

def analyze360(src: Path, work: Path, cfg: dict, log=print) -> dict:
    cache = work / "analysis.json"
    if cache.exists():
        log("  analysis: cached")
        return json.loads(cache.read_text())
    s = locate(src, cfg)
    rinfo = ff.probe(s.render)
    pinfo = ff.probe(s.proxy)
    log(f"  360 source: render={s.render.name} ({'2 lenses' if s.render_is_pair else 'side-by-side'}), "
        f"analysis={s.proxy.name}")
    if s.render == s.proxy and s.render.suffix.lower() == ".lrv":
        log("  ! no full-res .insv found next to this .lrv — output will be low resolution")

    log("  analysing 360 motion…")
    pair = _streams(s.proxy) >= 2
    lens = cfg["source"]["lens_fov"]
    proc = ff.pipe(["-i", s.proxy, "-an", "-filter_complex",
                    f"{stitch_input(pair)};[dfe]fps={A_FPS},v360=input=dfisheye:output=equirect:ih_fov={lens}:"
                    f"iv_fov={lens}:w={EQ_W}:h={EQ_H},format=gray[o]", "-map", "[o]", "-f", "rawvideo", "-"])
    size = EQ_W * EQ_H
    band = slice(int(EQ_H * 0.30), int(EQ_H * 0.80))  # horizon band: skip sky and the bike/body
    prev, sector_rows, novelty = None, [], []
    hist_hist = []
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        f = np.frombuffer(buf, dtype=np.uint8).reshape(EQ_H, EQ_W).astype(np.int16)
        if prev is None:
            sector_rows.append(np.zeros(SECTORS))
        else:
            d = np.abs(f - prev)[band]
            sector_rows.append(d.reshape(d.shape[0], SECTORS, EQ_W // SECTORS).mean(axis=(0, 2)))
        h = np.bincount((f[band] // 16).ravel(), minlength=16) / f[band].size
        hist_hist.append(h)
        back = hist_hist[-A_FPS * 5] if len(hist_hist) > A_FPS * 5 else hist_hist[0]
        novelty.append(float(np.abs(h - back).sum()))
        prev = f
    proc.wait()

    sec = np.array(sector_rows)                     # frames x 12; column 6 = yaw 0 (equirect centre)
    duration = pinfo.duration
    seconds = max(1, int(math.ceil(duration)))

    def per_sec(x):
        out = np.zeros((seconds,) + x.shape[1:])
        for i in range(seconds):
            c = x[i * A_FPS:(i + 1) * A_FPS]
            out[i] = c.mean(axis=0) if len(c) else (out[i - 1] if i else 0)
        return out

    sps = per_sec(sec)                              # seconds x 12
    road = sps[:, [5, 6]].mean(1)
    rider = sps[:, [0, 11]].mean(1)
    sides = sps[:, [1, 2, 3, 4, 7, 8, 9, 10]]
    nov = per_sec(np.array(novelty)[:, None])[:, 0]

    def rank(x):
        if np.ptp(x) == 0:
            return np.zeros_like(x)
        return x.argsort().argsort() / max(len(x) - 1, 1)

    score = 0.45 * rank(road) + 0.30 * rank(sides.max(1)) + 0.15 * rank(nov) + 0.10 * rank(rider)
    score = np.convolve(score, np.ones(3) / 3, mode="same") if len(score) >= 3 else score
    if np.ptp(score) > 0:
        score = (score - score.min()) / np.ptp(score)

    # stops: road barely moving compared with this ride's typical speed
    thresh = 0.25 * float(np.median(road[road > 0])) if (road > 0).any() else 0
    static, start = [], None
    for i, v in enumerate(np.append(road, 1e9)):
        if v < thresh and start is None:
            start = i
        elif v >= thresh and start is not None:
            if i - start >= cfg["edit"]["static_min"]:
                static.append([float(start), float(i)])
            start = None

    out_w, out_h = 1920, 1080
    analysis = {
        "source": str(src), "render": str(s.render), "proxy": str(s.proxy), "render_is_pair": s.render_is_pair,
        "is360": True, "duration": duration, "width": out_w, "height": out_h,
        "fps": min(60.0, rinfo.fps), "has_audio": False, "has_commentary": False,
        "speech_ratio": 0.0, "words_per_minute": 0.0, "scene_cuts": [],
        "score": [round(float(x), 3) for x in score],
        "loudness": [], "motion": [round(float(x), 2) for x in road],
        "sector_motion": [[round(float(v), 1) for v in row] for row in sps],
        "quiet": [], "static": static, "transcript": {"segments": [], "language": None},
    }
    cache.write_text(json.dumps(analysis))
    log(f"  stops found: {len(static)}; render fps {analysis['fps']:.2f}")
    return analysis


# ---------------------------------------------------------------- virtual camera

def _sector_yaw(i: int) -> float:
    return -180 + 15 + 30 * i  # centre of equirect column i (column 6 -> yaw 15, 5 -> -15)


def plan_camera(analysis: dict, cfg: dict, t0: float, t1: float, beats: list[float] | None = None,
                short: bool = False) -> list[tuple]:
    """Keyframes (time relative to t0, yaw, pitch, fov, ease, fov_bump) for an Insta360-style edit: the
    road view between moves, and a rotating set of moves (full orbit around the bike, the rider view, a
    swing to the side with the most action). Yaw is UNWRAPPED (an orbit really goes 0 -> 360), so every
    move is one continuous curve. `ease` describes the segment that ENDS at that key; `fov_bump` widens
    the view in the middle of that segment (sin curve) and returns to normal at its end."""
    sc = cfg["source"]
    road, rider = sc["views"]["road"], sc["views"]["rider"]
    base = (float(road["yaw"]), float(road["pitch"]), float(road["fov"]))
    rid = (float(rider["yaw"]), float(rider["pitch"]), float(rider["fov"]))
    sm = np.array(analysis["sector_motion"]) if analysis.get("sector_motion") else np.zeros((0, SECTORS))
    dur = t1 - t0
    beats = beats or []
    moves = list(sc.get("moves") or ["orbit", "rider", "pan"])
    gap = float(sc.get("move_gap_short" if short else "move_gap", 4.5 if short else 11.0))
    orbit_len = float(sc.get("orbit_seconds_short" if short else "orbit_seconds", 5.0 if short else 7.0))
    move = float(sc.get("turn_seconds_short" if short else "turn_seconds", 1.3 if short else 1.7))
    cur = base[0]
    keys: list[tuple] = [(0.0, *base, "smooth", 0.0)]

    def near(target: float) -> float:
        """`target` yaw expressed closest to the current (unwrapped) yaw: turn the short way round."""
        return cur + ((target - cur + 180) % 360) - 180

    def key(t: float, yaw: float, pitch: float, fov: float, bump: float = 0.0) -> None:
        nonlocal cur
        cur = yaw
        keys.append((t, yaw, pitch, fov, "smooth", bump))

    def side_action(a: float, b: float) -> tuple[float, float] | None:
        """(time, yaw) of the strongest side action in [a, b] (relative seconds), if any."""
        lo, hi = int(t0 + a), min(len(sm), int(t0 + b))
        if hi - lo < 1:
            return None
        seg = sm[lo:hi]
        cols = [1, 2, 3, 4, 7, 8, 9, 10]
        side = seg[:, cols]
        k = int(np.argmax(side.max(1)))
        return float(lo + k - t0) - 0.6, _sector_yaw(cols[int(np.argmax(side[k]))])

    t = 0.6 if short else 2.0       # Shorts open with a move straight away (the hook)
    i = 0
    direction = 1
    while True:
        kind = moves[i % len(moves)]
        i += 1
        if kind == "orbit":
            need = orbit_len
        elif kind == "rider":
            need = 2 * move + float(sc["rider_hold"] if not short else 2.5)
        else:
            need = 2 * move + (2.5 if short else 3.0)
        if t + need > dur - (0.8 if short else 2.0):
            break
        if kind == "pan":
            found = side_action(t, t + gap)
            if found:
                t = max(t, found[0])
                target_yaw = found[1]
            else:
                target_yaw = 70.0 * direction
            if t + need > dur - 0.8:
                break
        t = music.snap(t, beats)
        y0, p0, f0 = base
        if kind == "orbit":
            # one continuous full turn around the bike (ease in/out), a little wider mid-spin,
            # alternating direction
            key(t, near(y0), p0, f0)
            key(t + orbit_len, cur + 360 * direction, p0, f0)
            direction = -direction
        else:
            # only yaw changes: every changed value makes ffmpeg's v360 rebuild its map for that frame
            view = (rid[0] if kind == "rider" else target_yaw, p0, f0)
            hold = need - 2 * move
            key(t, near(y0), p0, f0)
            key(t + move, near(view[0]), view[1], view[2])
            key(t + move + hold, cur, view[1], view[2])
            key(t + 2 * move + hold, near(y0), p0, f0)
        t += need + gap
    return keys


def _ease(x: float, mode: str = "smooth") -> float:
    if mode == "linear":
        return x
    if mode == "in":
        return x * x
    if mode == "out":
        return 1 - (1 - x) * (1 - x)
    # smootherstep: speed AND acceleration start/end at zero, so moves glide in and out (no jolt)
    return x * x * x * (x * (6 * x - 15) + 10)


def _wrap(y: float) -> float:
    return ((y + 180) % 360) - 180


def camera_at(keys: list[tuple], t: float) -> tuple[float, float, float]:
    """(yaw, pitch, fov) of the camera path at time t (yaw unwrapped)."""
    if t <= keys[0][0]:
        return keys[0][1:4]
    for ka, kb in zip(keys, keys[1:]):
        if ka[0] <= t <= kb[0] and kb[0] > ka[0]:
            x = (t - ka[0]) / (kb[0] - ka[0])
            e = _ease(x, kb[4] if len(kb) > 4 else "smooth")
            bump = kb[5] if len(kb) > 5 else 0.0
            return (ka[1] + (kb[1] - ka[1]) * e, ka[2] + (kb[2] - ka[2]) * e,
                    ka[3] + (kb[3] - ka[3]) * e + bump * math.sin(math.pi * x))
    return keys[-1][1:4]


def sendcmd_file(keys: list[tuple], path: Path, rate: float = 60, name: str = "cam",
                 w: int = 1920, h: int = 1080, offset: float = 0.0, blur: str | None = None) -> None:
    """sendcmd commands for the moving parts of the camera path, one per output frame (smooth motion;
    static parts send nothing). With `blur`, a tmix@<blur> filter after v360 gets motion-blur weights
    that follow the turning speed: none when still, more on fast spins (like a real camera shutter)."""
    lines = []
    dt = 1.0 / rate
    last = camera_at(keys, 0.0)
    last_blur = "0 1 0"
    moving = [(ka[0], kb[0]) for ka, kb in zip(keys, keys[1:])
              if kb[0] > ka[0] and (ka[1:4] != kb[1:4] or (len(kb) > 5 and kb[5]))]
    for a, b in moving:
        n0, n1 = int(math.floor(a * rate)), int(math.ceil(b * rate)) + 1
        for n in range(n0, n1 + 1):
            t = n * dt
            yaw, pitch, fov = camera_at(keys, t)
            speed = abs(yaw - camera_at(keys, t - dt)[0]) * rate  # degrees per second
            cmds = []
            if abs(yaw - last[0]) > 0.005:
                cmds.append(f"v360@{name} yaw {_wrap(yaw):.3f}")
            if abs(pitch - last[1]) > 0.005:
                cmds.append(f"v360@{name} pitch {pitch:.3f}")
            if abs(fov - last[2]) > 0.01:
                hf, vf = _fovs(fov, w, h)
                cmds += [f"v360@{name} h_fov {hf:.3f}", f"v360@{name} v_fov {vf:.3f}"]
            if blur:
                wts = "0 1 0" if speed < 45 else "1 4 1" if speed < 90 else "1 2 1" if speed < 160 else "1 1 1"
                if wts != last_blur:
                    cmds.append(f"tmix@{blur} weights '{wts}'")
                    last_blur = wts
            if cmds:
                lines.append(f"{t + offset:.4f} " + ", ".join(cmds) + ";")
            last = (yaw, pitch, fov)
    path.write_text("\n".join(lines) + ("\n" if lines else ""))


def planet_cmds(path: Path, dur: float, end_view: tuple[float, float, float], w: int, h: int,
                rate: int = 15) -> None:
    """Tiny planet that spins and unrolls toward the road view (stereographic projection)."""
    lines = []
    steps = int(dur * rate)
    for i in range(steps + 1):
        x = i / steps
        e = _ease(min(1.0, max(0.0, (x - 0.35) / 0.65)))  # hold the planet, then unroll
        pitch = -90 + (end_view[1] + 90) * e
        fov = 290 + (end_view[2] + 20 - 290) * e
        yaw = -120 * (1 - e) * (1 - x) + end_view[0] * e
        hf, vf = _sg_fovs(fov, w, h)
        lines.append(f"{x * dur:.3f} v360@pl yaw {yaw:.2f}, v360@pl pitch {pitch:.2f}, "
                     f"v360@pl h_fov {hf:.2f}, v360@pl v_fov {vf:.2f};")
    path.write_text("\n".join(lines) + "\n")


# ---------------------------------------------------------------- rendering

# ---------------------------------------------------------------- GPU renderer (Metal)
# Like Insta360 Studio: hardware decode -> vl360 (every output pixel computes its ray for THAT frame's
# camera on the GPU, so the camera moves every frame for free) -> hardware encode. ~10x faster than
# ffmpeg's v360, which rebuilds its remap table on every camera change. Falls back to v360.

NATIVE = Path(__file__).resolve().parent / "native"


def _vl360(log=print) -> Path | None:
    """Path to the compiled vl360 tool (built with swiftc on first use / after source changes)."""
    src, exe = NATIVE / "vl360.swift", NATIVE / "bin" / "vl360"
    if exe.exists() and exe.stat().st_mtime >= src.stat().st_mtime:
        return exe
    swiftc = shutil.which("swiftc")
    if not swiftc:
        log("  ! swiftc not found — using the slower ffmpeg 360 renderer")
        return None
    exe.parent.mkdir(exist_ok=True)
    r = subprocess.run([swiftc, "-O", str(src), "-o", str(exe), "-framework", "Metal"], capture_output=True, text=True)
    if r.returncode:
        log(f"  ! couldn't build the GPU 360 renderer — using ffmpeg:\n{r.stderr[-800:]}")
        return None
    return exe


def _dfe_size(src: Path, pair: bool) -> tuple[int, int]:
    r = subprocess.run([ff.FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", str(src)], capture_output=True, text=True, check=True)
    w, h = (int(x) for x in r.stdout.strip().splitlines()[0].split(",")[:2])
    return (2 * w if pair else w), h


def _gpu_render(cfg: dict, src: Path, pair: bool, rows: list[str], size: tuple[int, int], fps: float,
                out: Path, work: Path, extra_inputs: list, graph: list[str], maps: list[str], total: float,
                ss: float | None = None, dur: float | None = None, log=print) -> bool:
    """Decode -> vl360 -> encode. `rows`: one camera line per decoded frame ("keep yaw pitch hfov vfov").
    The encoder's input 0 is the reframed video; `extra_inputs` (music, overlay) follow. False = not possible."""
    exe = _vl360(log)
    if not exe:
        return False
    iw, ih = _dfe_size(src, pair)
    if iw % 64 or ih % 2:
        return False  # GPU texture rows must be 64-byte aligned
    W, H = size
    cam = work / f"{out.stem}.vlcam.txt"
    cam.write_text("\n".join(rows) + "\n")
    rate = Fraction(fps).limit_denominator(1001)
    seek = ["-ss", f"{ss:.3f}"] if ss is not None else []
    length = ["-t", f"{dur:.3f}"] if dur is not None else []
    dec = [ff.FFMPEG, "-v", "error", "-hwaccel", "videotoolbox", *seek, *length, "-i", str(src),
           "-filter_complex", f"{stitch_input(pair)};[dfe]format=yuv420p[d]", "-map", "[d]", "-f", "rawvideo", "-"]
    vl = [str(exe), "--in", f"{iw}x{ih}", "--out", f"{W}x{H}", "--lens", str(cfg["source"]["lens_fov"]),
          "--cam", str(cam), "--blend", str(cfg["source"].get("seam_blend", 3))]
    script = work / f"{out.stem}.enc_filter.txt"
    script.write_text(";\n".join(graph))
    enc = [ff.FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{W}x{H}",
           "-r", f"{rate.numerator}/{rate.denominator}", "-i", "-", *map(str, extra_inputs),
           "-/filter_complex", str(script), *maps, *map(str, ff.video_codec_args(cfg, W, H, fps)),
           *(ff.AUDIO_ARGS if "[music]" in maps else []), "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)]
    p1 = subprocess.Popen(dec, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p2 = subprocess.Popen(vl, stdin=p1.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p1.stdout.close()
    p3 = subprocess.run(enc, stdin=p2.stdout, capture_output=True, text=True)
    p2.stdout.close()
    e2 = p2.wait() and p2.stderr.read().decode(errors="replace")
    p1.wait()
    # the encoder stops at -t and closes the pipe, so vl360/decoder exiting on "output closed" is normal;
    # only the encoder's result (and a file that exists) decides success
    if p3.returncode or not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"GPU 360 render failed: {p3.stderr[-1500:]} {e2 or ''}")
    return True


def _cam_row(keys: list[tuple], t: float, size: tuple[int, int], keep: bool = True) -> str:
    yaw, pitch, fov = camera_at(keys, t)
    hf, vf = _fovs(fov, *size)
    return f"{1 if keep else 0} {_wrap(yaw):.4f} {pitch:.4f} {hf:.4f} {vf:.4f}"


def render_long(analysis: dict, keep: list[list[float]], cfg: dict, out: Path, work: Path,
                size: tuple[int, int], log=print) -> None:
    src = Path(analysis["render"])
    pair = analysis["render_is_pair"]
    fps = analysis["fps"]
    total = sum(b - a for a, b in keep)
    m_inputs, m_graph, beats_out = music.soundtrack(cfg, Path(analysis["source"]).name, total, 1, hot=False)
    if not m_inputs:
        log("  ! no music in the project's music folder — rendering silent")
    keys = plan_camera(analysis, cfg, 0.0, analysis["duration"], _out_to_src(beats_out, keep))
    n = int(analysis["duration"] * fps) + 2
    rows = [_cam_row(keys, i / fps, size, any(a <= i / fps < b for a, b in keep)) for i in range(n)]
    graph = ["[0:v]setsar=1[v]"] + ([m_graph] if m_graph else [])
    maps = ["-map", "[v]"] + (["-map", "[music]"] if m_graph else [])
    try:
        if _gpu_render(cfg, src, pair, rows, size, fps, out, work, m_inputs, graph, maps, total, log=log):
            return
    except RuntimeError as e:
        log(f"  ! {e}\n  falling back to the ffmpeg 360 renderer")
    _render_long_v360(analysis, keep, cfg, out, work, size, log)


def _render_long_v360(analysis: dict, keep: list[list[float]], cfg: dict, out: Path, work: Path,
                      size: tuple[int, int], log=print) -> None:
    src = Path(analysis["render"])
    pair = analysis["render_is_pair"]
    fps = analysis["fps"]
    w, h = size
    total = sum(b - a for a, b in keep)
    m_inputs, m_graph, beats_out = music.soundtrack(cfg, Path(analysis["source"]).name, total, 1, hot=False)
    if not m_inputs:
        log("  ! no music in the project's music folder — rendering silent")
    # camera path in SOURCE time; beats are in OUTPUT time, so map them back onto the source timeline
    beats_src = _out_to_src(beats_out, keep)
    keys = plan_camera(analysis, cfg, 0.0, analysis["duration"], beats_src)
    cmds = work / "long_cam.txt"
    sendcmd_file(keys, cmds, rate=fps, w=w, h=h)
    road = cfg["source"]["views"]["road"]
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in keep)
    graph = [stitch_input(pair),
             f"[dfe]sendcmd=f='{cmds}',{v360(cfg, w, h, road['yaw'], road['pitch'], road['fov'], interp='linear')},"
             f"fps={fps},select='{expr}',setpts=N/FRAME_RATE/TB,format=yuv420p[v]"]
    maps = ["-map", "[v]"]
    if m_graph:
        graph.append(m_graph)
        maps += ["-map", "[music]"]
    script = work / "long_filter.txt"
    script.write_text(";\n".join(graph))
    ff.run(["-i", src, *m_inputs, "-/filter_complex", script, *maps, *ff.video_codec_args(cfg, w, h, fps),
            *(ff.AUDIO_ARGS if m_graph else []), "-t", f"{total:.3f}", "-movflags", "+faststart", out])


def _out_to_src(ts: list[float], keep: list[list[float]]) -> list[float]:
    out, acc = [], 0.0
    bounds = []
    for a, b in keep:
        bounds.append((acc, acc + (b - a), a))
        acc += b - a
    for t in ts:
        for o0, o1, a in bounds:
            if o0 <= t <= o1:
                out.append(a + (t - o0))
                break
    return out


def render_short(analysis: dict, clip, cfg: dict, out: Path, work: Path, overlay_png: Path | None,
                 log=print) -> None:
    """Vertical 1080x1920: the planned camera path, music, hook text (GPU renderer; ffmpeg fallback)."""
    if not (cfg["source"]["tiny_planet_intro"] and clip.end - clip.start > 8):
        src = Path(analysis["render"])
        fps = min(60.0, analysis["fps"])
        W, H = 1080, 1920
        work.mkdir(parents=True, exist_ok=True)
        dur = clip.end - clip.start
        m_inputs, m_graph, beats = music.soundtrack(cfg, f"{Path(analysis['source']).name}:{clip.start}", dur, 1, hot=True)
        keys = plan_camera(analysis, cfg, clip.start, clip.end, beats, short=True)
        rows = [_cam_row(keys, i / analysis["fps"], (W, H)) for i in range(int(dur * analysis["fps"]) + 2)]
        n_music = len(m_inputs) // 4  # each track is: -ss X -i path
        extra = list(m_inputs)
        if overlay_png:
            extra += ["-loop", "1", "-t", f"{dur:.3f}", "-i", overlay_png]
            graph = [f"[0:v]setsar=1[base];[base][{1 + n_music}:v]overlay=0:0:format=auto,format=yuv420p[v]"]
        else:
            graph = ["[0:v]setsar=1[v]"]
        graph += [m_graph] if m_graph else []
        maps = ["-map", "[v]"] + (["-map", "[music]"] if m_graph else [])
        try:
            if _gpu_render(cfg, src, analysis["render_is_pair"], rows, (W, H), fps, out, work, extra, graph, maps,
                           dur, ss=clip.start, dur=dur + 0.2, log=log):
                return
        except RuntimeError as e:
            log(f"  ! {e}\n  falling back to the ffmpeg 360 renderer")
    _render_short_v360(analysis, clip, cfg, out, work, overlay_png)


def _render_short_v360(analysis: dict, clip, cfg: dict, out: Path, work: Path, overlay_png: Path | None) -> None:
    """Vertical 1080x1920: optional tiny-planet intro, then the planned camera path, music, hook text."""
    src = Path(analysis["render"])
    pair = analysis["render_is_pair"]
    fps = min(60.0, analysis["fps"])
    W, H = 1080, 1920
    work.mkdir(parents=True, exist_ok=True)
    dur = clip.end - clip.start
    sc = cfg["source"]
    road = sc["views"]["road"]
    intro = 1.6 if sc["tiny_planet_intro"] and dur > 8 else 0.0
    xf = 0.35
    main_start = clip.start + (intro - xf if intro else 0.0)
    main_dur = clip.end - main_start

    m_inputs, m_graph, beats = music.soundtrack(cfg, f"{Path(analysis['source']).name}:{clip.start}", dur,
                                                2 if intro else 1, hot=True)  # music follows the video inputs
    keys = plan_camera(analysis, cfg, main_start, clip.end,
                       [b - (main_start - clip.start) for b in beats], short=True)
    cmds = work / "cam.txt"
    sendcmd_file(keys, cmds, rate=fps, w=W, h=H)

    vid_inputs = ["-ss", f"{main_start:.3f}", "-t", f"{main_dur:.3f}", "-i", src]
    graph = [stitch_input(pair, 0),
             f"[dfe]sendcmd=f='{cmds}',{v360(cfg, W, H, road['yaw'], road['pitch'], road['fov'], interp='linear')},"
             f"fps={fps},format=yuv420p,setsar=1[main]"]
    last = "main"
    if intro:
        pcmds = work / "planet.txt"
        planet_cmds(pcmds, intro, (road["yaw"], road["pitch"], road["fov"]), W, H)
        vid_inputs += ["-ss", f"{clip.start:.3f}", "-t", f"{intro:.3f}", "-i", src]
        graph.append(stitch_input(pair, 1).replace("[dfe]", "[dfe1]"))
        graph.append(f"[dfe1]sendcmd=f='{pcmds}',{v360(cfg, W, H, -120, -90, 290, out='sg', name='pl', interp='linear')},"
                     f"fps={fps},format=yuv420p,setsar=1[intro]")
        graph.append(f"[intro][main]xfade=transition=fade:duration={xf}:offset={intro - xf:.3f}[joined]")
        last = "joined"
    # input order: video input(s), then music track(s), then the text overlay
    n_video = 2 if intro else 1
    n_music = len(m_inputs) // 4  # each track is: -ss X -i path
    ov_inputs = []
    if overlay_png:
        ov_inputs = ["-loop", "1", "-t", f"{dur:.3f}", "-i", overlay_png]
        graph.append(f"[{last}][{n_video + n_music}:v]overlay=0:0:format=auto,format=yuv420p[v]")
    else:
        graph.append(f"[{last}]null[v]")
    maps = ["-map", "[v]"]
    if m_graph:
        graph.append(m_graph)
        maps += ["-map", "[music]"]
    script = work / "filter.txt"
    script.write_text(";\n".join(graph))
    ff.run([*vid_inputs, *m_inputs, *ov_inputs, "-/filter_complex", script, *maps, "-t", f"{dur:.3f}",
            *ff.video_codec_args(cfg, W, H, fps), *(ff.AUDIO_ARGS if m_graph else []),
            "-movflags", "+faststart", out])
