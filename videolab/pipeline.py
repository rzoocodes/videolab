"""End-to-end: analyse -> plan -> long-form edit -> thumbnails -> Shorts/Reels -> metadata."""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from . import edit, ff, insta, shorts, subtitles, thumbnail
from .analyze import analyze
from .planner import make_plan, format_title

STAGES = ("edit", "thumbnails", "shorts", "subtitles")


def slug(s: str, n: int = 40) -> str:
    s = re.sub(r"[^\w\s-]", "", s).strip().lower()
    return re.sub(r"[\s_-]+", "-", s)[:n].strip("-") or "clip"


def output_name(src: Path) -> str:
    """Insta360 VID_/LRV_ pairs share one output folder named after the recording time."""
    m = re.match(r"(?:VID|LRV)_(\d{8})_(\d{6})_\d{2}_(\d+)", src.name)
    return f"ride-{m.group(1)}-{m.group(2)}" if m else slug(src.stem, 80)


def process(src: Path, cfg: dict, *, use_ai: bool = True, fresh: bool = False,
            only: set[str] | None = None, log=print) -> Path:
    if str(cfg["source"].get("type")) == "tech":
        from .tech import make_tech
        return make_tech(src, cfg, use_ai=use_ai, fresh=fresh, only=only, log=log)
    if str(cfg["source"].get("type")) == "cricket":
        from .cricket import make_cricket
        return make_cricket(src, cfg, use_ai=use_ai, fresh=fresh, only=only, log=log)
    if str(cfg["source"].get("type")) == "story":
        from .story import make_story
        return make_story(src, cfg, use_ai=use_ai, fresh=fresh, only=only, log=log)
    t0 = time.time()
    src = src.resolve()
    out = Path(cfg["_root"]) / cfg["paths"]["output"] / output_name(src)
    work = out / ".work"
    if fresh and out.exists():
        for p in (work / "analysis.json", out / "plan.json"):
            p.unlink(missing_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    only = only or set(STAGES)
    log(f"▶ {src.name}   (ffmpeg: {ff.FFMPEG})")

    is360 = str(cfg["source"].get("type")) == "360"
    analysis = insta.analyze360(src, work, cfg, log) if is360 else analyze(src, work, cfg, log)
    plan = make_plan(analysis, out, cfg, use_ai=use_ai, log=log)

    # ---- long-form YouTube edit
    yt = out / "youtube"
    yt.mkdir(exist_ok=True)
    keep = edit.keep_ranges(analysis, plan, cfg) if cfg["edit"]["enabled"] else [[0.0, analysis["duration"]]]
    tmap = edit.TimeMap(keep)
    if "edit" in only and cfg["edit"]["enabled"]:
        removed = analysis["duration"] - tmap.total
        log(f"  rendering long-form edit ({len(keep)} segments, removing {removed:.1f}s)…")
        target = yt / f"{output_name(src)}_edited.mp4"
        if is360:
            insta.render_long(analysis, keep, cfg, target, work, edit.output_size(analysis, cfg), log)
        else:
            edit.render_edit(src, target, analysis, keep, cfg, work)
    use_subs = cfg["subtitles"]["enabled"] and not is360 and analysis["has_audio"]
    # with subtitles on, youtube/subtitles.srt is written from the finished video's own audio instead
    has_srt = False if use_subs else edit.write_srt(analysis, tmap, yt / "captions.srt")

    chapters = edit.chapter_lines(plan, tmap)
    desc = plan.description.strip()
    if chapters:
        desc += "\n\n" + "\n".join(chapters)
    tags_line = " ".join(dict.fromkeys(cfg["channel"]["hashtags"]))
    if tags_line and tags_line not in desc:
        desc += "\n\n" + tags_line
    (yt / "description.txt").write_text(desc + "\n")
    titles = [format_title(t, cfg) for t in plan.titles]  # channel format: "<hook> | <tag> GTA 6 #GTA6 …"
    (yt / "titles.txt").write_text("\n".join(titles) + "\n")
    (yt / "tags.txt").write_text(", ".join(plan.tags) + "\n")

    # ---- thumbnails
    thumbs = []
    title_thumbs = cfg["thumbnail"].get("style") == "brand" and not is360
    if "thumbnails" in only:
        log("  making thumbnails…")
        if title_thumbs:  # text from the title, frames from the title's moment (no random frames/text)
            thumbs = thumbnail.make_title_thumbnails(src, analysis, plan, cfg, out / "thumbnails", work)
        else:
            thumbs = thumbnail.make_thumbnails(src, analysis, plan.thumbnail_texts, plan.thumbnail_times, cfg,
                                               out / "thumbnails", work)

    # ---- Shorts / Reels
    made = []
    if "shorts" in only and cfg["shorts"]["enabled"]:
        sd = out / "shorts"
        sd.mkdir(exist_ok=True)  # old files stay playable until their replacement is complete
        for i, clip in enumerate(plan.shorts, 1):
            name = f"{i:02}_{slug(clip.hook)}"
            log(f"  short {i}/{len(plan.shorts)}: {clip.start:.1f}-{clip.end:.1f}s “{clip.hook}”")
            if is360:
                cw = work / f"short_{i:02}"
                cw.mkdir(parents=True, exist_ok=True)
                ov = cw / "overlay.png"
                shorts.overlay_png(clip, {"hook_box": (60, 140, 960, 330)}, cfg, ov)
                insta.render_short(analysis, clip, cfg, sd / f"{name}.mp4", cw, ov)
            else:
                tmp = sd / f"{name}.rendering.mp4"
                shorts.render_short(src, clip, analysis, cfg, tmp, work / f"short_{i:02}")
                tmp.replace(sd / f"{name}.mp4")
            if title_thumbs:
                thumbnail.make_title_cover(src, clip, analysis, cfg, sd / f"{name}_cover.jpg", work / f"short_{i:02}")
            else:
                thumbnail.make_cover(src, clip, analysis, cfg, sd / f"{name}_cover.jpg", work / f"short_{i:02}")
            made.append({"file": f"{name}.mp4", "cover": f"{name}_cover.jpg", **clip.model_dump()})
        keep_names = {m["file"][:-4] for m in made}
        for old in sd.iterdir():  # Shorts / covers from an older plan
            stem = old.name.split(".")[0]
            base = re.sub(r"_cover(_\d)?$", "", stem)
            if old.is_file() and base not in keep_names and old.name not in ("shorts.json", "posting.txt"):
                old.unlink()
        (sd / "shorts.json").write_text(json.dumps(made, indent=2, ensure_ascii=False))
        lines = []
        for m in made:
            lines += [f"## {m['file']}", m["title"], "", m["description"], " ".join(m["hashtags"]), ""]
        (sd / "posting.txt").write_text("\n".join(lines))

    # ---- burned-in subtitles (long video + every Short), clean-box style
    subs = {}
    if use_subs and "subtitles" in only:
        subs = subtitles.add_subtitles(out, cfg, log)
        has_srt = (yt / "subtitles.srt").exists()

    summary = {
        "source": str(src),
        "duration": analysis["duration"],
        "edited_duration": round(tmap.total, 2),
        "has_commentary": analysis["has_commentary"],
        "titles": titles,
        "chapters": chapters,
        "captions_srt": has_srt,
        "subtitles": subs,
        "thumbnails": [p.name for p in thumbs],
        "shorts": [m["file"] for m in made],
        "seconds_taken": round(time.time() - t0, 1),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    log(f"✔ done in {summary['seconds_taken']}s → {out}")
    return out


VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".insv", ".lrv"}


def _partner(f: Path) -> Path | None:
    """VID_<ts>_00_<n>.insv <-> LRV_<ts>_01_<n>.lrv"""
    import re
    m = re.match(r"(VID|LRV)_(\d{8}_\d{6})_\d{2}_(\d+)", f.name)
    if not m:
        return None
    kind, ts, n = m.groups()
    other = f.with_name(f"LRV_{ts}_01_{n}.lrv" if kind == "VID" else f"VID_{ts}_00_{n}.insv")
    return other if other.exists() else None


def watch(cfg: dict, *, use_ai: bool = True, interval: float = 10.0, log=print) -> None:
    root = Path(cfg["_root"])
    inbox = root / cfg["paths"]["inbox"]
    done, failed = inbox / "done", inbox / "failed"
    for d in (inbox, done, failed):
        d.mkdir(parents=True, exist_ok=True)
    log(f"watching {inbox} (Ctrl+C to stop)")
    sizes: dict[Path, int] = {}
    exts = {".txt", ".md"} if str(cfg["source"].get("type")) == "story" else \
        {".json", ".txt", ".md"} if str(cfg["source"].get("type")) == "cricket" else VIDEO_EXT
    if str(cfg["source"].get("type")) == "tech":
        return _watch_tech(cfg, inbox, done, failed, use_ai, interval, log)
    while True:
        for f in sorted(inbox.iterdir()):
            if not f.is_file() or f.suffix.lower() not in exts:
                continue
            partner = _partner(f)
            if f.suffix.lower() == ".lrv" and partner:  # handled together with its .insv
                continue
            size = f.stat().st_size
            if sizes.get(f) != size:  # still being copied / recorded
                sizes[f] = size
                continue
            sizes.pop(f, None)
            try:
                process(f, cfg, use_ai=use_ai, log=log)
                dest = done
            except Exception as e:  # keep watching even if one video fails
                log(f"✘ {f.name} failed: {e}")
                dest = failed
            for moved in filter(None, (f, partner)):
                shutil.move(str(moved), dest / moved.name)
        time.sleep(interval)


def _watch_tech(cfg: dict, inbox: Path, done: Path, failed: Path, use_ai: bool, interval: float, log) -> None:
    """Tech projects: each inbox/<topic>/ folder is processed once it has a script and a finished recording."""
    from .tech import find_audio, make_tech
    sizes: dict[Path, int] = {}
    while True:
        for d in sorted(inbox.iterdir()):
            if not d.is_dir() or d in (done, failed) or not ((d / "plan.json").exists() or (d / "script.md").exists()):
                continue
            audio = find_audio(d)
            if not audio:
                continue
            size = sum(f.stat().st_size for f in d.iterdir() if f.is_file())
            if sizes.get(d) != size:  # still copying
                sizes[d] = size
                continue
            sizes.pop(d, None)
            try:
                make_tech(d, cfg, use_ai=use_ai, log=log)
                dest = done
            except (Exception, SystemExit) as e:
                log(f"✘ {d.name} failed: {e}")
                dest = failed
            shutil.move(str(d), dest / d.name)
        time.sleep(interval)
