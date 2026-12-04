from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import load_config
from .pipeline import STAGES, process, watch
from . import projects


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="videolab", description="Auto-edit videos (or turn stories into "
                                "documentaries) into YouTube uploads, thumbnails, Shorts and Reels.")
    p.add_argument("-p", "--project", help="project name (folder in projects/), e.g. gta6 or moto")
    p.add_argument("--config", help="explicit path to a config.yaml (overrides --project)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("projects", help="list projects")
    n = sub.add_parser("new", help="create a new project")
    n.add_argument("name")
    n.add_argument("--type", choices=["game", "360", "story", "tech", "thumb", "cricket"], default="game")

    pr = sub.add_parser("process", help="process video files (or story .txt files in a story project)")
    pr.add_argument("files", nargs="+", type=Path)
    pr.add_argument("--no-ai", action="store_true", help="don't call Claude; use local heuristics")
    pr.add_argument("--fresh", action="store_true", help="re-analyse and re-plan (ignore cached plan.json)")
    pr.add_argument("--only", help=f"comma list of stages to render: {','.join(STAGES)}")
    pr.add_argument("--shorts", type=int, help="number of Shorts/Reels to make")
    pr.add_argument("--layout", choices=["blur", "crop", "facecam"], help="Shorts layout")

    i = sub.add_parser("idea", help="tech projects: write a script for a topic (then record it)")
    i.add_argument("topic", nargs="+")
    i.add_argument("--lang", choices=["english", "hinglish"], help="this video's language (default: tech.language)")
    i.add_argument("--minutes", type=float, help="target length")
    i.add_argument("--notes", help="points you want covered (text, or @file.txt)")

    pv = sub.add_parser("preview", help="tech projects: open the video's custom animation in Remotion Studio")
    pv.add_argument("folder", type=Path, help="inbox/<video> folder (with plan.json or script.md, optional voice)")
    pv.add_argument("--port", type=int, default=3123)

    rc = sub.add_parser("record", help="cricket projects: record a live match from the Stream Desk score feed")
    rc.add_argument("name", help="match folder name, e.g. nz-vs-ind-2nd-test-day4 (created in the inbox)")
    rc.add_argument("--feed", help="score feed URL (default: cricket.feed_url in config)")
    rc.add_argument("--interval", type=float, default=60.0, help="seconds between polls")
    rc.add_argument("--keep-going", action="store_true", help="don't stop at stumps / result")
    rc.add_argument("--then-process", action="store_true", help="write + render the recap when recording stops")

    lv = sub.add_parser("live", help="cricket projects: live score stream page with Hindi commentary (for OBS)")
    lv.add_argument("url", nargs="?", help="Cricbuzz live score URL (cricbuzz.com/live-cricket-scores/...)")
    lv.add_argument("--demo", action="store_true", help="simulated T20 chase instead of a real match")
    lv.add_argument("--port", type=int, default=8020)
    lv.add_argument("--interval", type=float, help="seconds between score checks (default 10; demo 6)")
    lv.add_argument("--no-voice", action="store_true", help="no spoken commentary (text only)")
    lv.add_argument("--no-browser", action="store_true")

    rp = sub.add_parser("replay", help="cricket projects: replay a match through the live commentary and score it")
    rp.add_argument("match", help="Cricbuzz link of a recent match, or espn:LEAGUE:EVENT")
    rp.add_argument("--innings", type=int, help="innings to replay (default: the latest)")
    rp.add_argument("--from-over", type=float, default=0, help="start after this many overs")
    rp.add_argument("--overs", type=float, help="how many overs to replay (default: to the end)")
    rp.add_argument("--writer", default="auto", choices=["auto", "gemini", "local", "claude", "builtin"],
                    help="who writes the lines (default: the same chain as live)")

    u = sub.add_parser("ui", help="open the upload page in your browser (this Mac only)")
    u.add_argument("--port", type=int, default=8000)
    u.add_argument("--no-browser", action="store_true")

    sub.add_parser("app", help="build + install the VideoLab menu-bar app (/Applications/VideoLab.app)")

    w = sub.add_parser("watch", help="watch the inbox folder and process new videos")
    w.add_argument("--no-ai", action="store_true")
    w.add_argument("--interval", type=float, default=10.0)

    a = p.parse_args(argv)
    if a.cmd == "app":
        import subprocess
        return subprocess.call([str(Path(__file__).resolve().parent.parent / "macapp" / "build.sh")])
    if a.cmd == "ui":
        from .ui import serve
        serve(a.port, open_browser=not a.no_browser)
        return 0
    if a.cmd == "projects":
        for name in projects.list_projects():
            c = load_config(projects.PROJECTS / name / "config.yaml")
            print(f"{name:12} {c['source']['type']:5} {c['channel']['name']}")
        return 0
    if a.cmd == "new":
        d = projects.create(a.name, a.type)
        print(f"created {d}\nedit {d / 'config.yaml'}" + ("; put music in " + str(d / "music") if a.type in ("360", "story", "tech") else ""))
        return 0
    cfg = load_config(a.config or projects.resolve(a.project))
    print(f"project: {Path(cfg['_root']).name}")

    if a.cmd == "idea":
        if str(cfg["source"].get("type")) != "tech":
            p.error("idea works in tech projects (videolab new NAME --type tech)")
        from .tech import idea
        notes = a.notes
        if notes and notes.startswith("@"):
            notes = Path(notes[1:]).read_text()
        idea(" ".join(a.topic), cfg, a.minutes, notes, language=a.lang)
        return 0
    if a.cmd == "preview":
        if str(cfg["source"].get("type")) != "tech":
            p.error("preview works in tech projects")
        from .tech import preview
        preview(a.folder.resolve(), cfg, port=a.port)
        return 0
    if a.cmd == "live":
        if str(cfg["source"].get("type")) != "cricket":
            p.error("live works in cricket projects (videolab new NAME --type cricket)")
        from .live.server import serve
        serve(cfg, a.url, demo=a.demo, port=a.port, interval=a.interval, voice=not a.no_voice,
              open_browser=not a.no_browser)
        return 0
    if a.cmd == "replay":
        if str(cfg["source"].get("type")) != "cricket":
            p.error("replay works in cricket projects")
        from .live.replay import run as replay
        replay(cfg, a.match, innings=a.innings, from_over=a.from_over, overs=a.overs, writer=a.writer)
        return 0
    if a.cmd == "record":
        if str(cfg["source"].get("type")) != "cricket":
            p.error("record works in cricket projects (videolab new NAME --type cricket)")
        from .cricket_feed import DEFAULT_FEED, record
        folder = Path(cfg["_root"]) / cfg["paths"]["inbox"] / a.name
        try:
            record(folder, a.feed or cfg.get("cricket", {}).get("feed_url") or DEFAULT_FEED, a.interval,
                   stop_at_end=not a.keep_going)
        except KeyboardInterrupt:
            print("\nstopped")
        if a.then_process:
            process(folder, cfg)
        else:
            print(f"next: videolab -p {Path(cfg['_root']).name} process {folder}")
        return 0
    if a.cmd == "process":
        if a.shorts is not None:
            cfg["shorts"]["count"] = a.shorts
        if a.layout:
            cfg["shorts"]["layout"] = a.layout
        only = set(a.only.split(",")) if a.only else None
        if only and not only <= set(STAGES):
            p.error(f"--only accepts: {', '.join(STAGES)}")
        for f in a.files:
            if not f.exists():
                print(f"not found: {f}", file=sys.stderr)
                return 1
            process(f, cfg, use_ai=not a.no_ai, fresh=a.fresh, only=only)
    else:
        try:
            watch(cfg, use_ai=not a.no_ai, interval=a.interval)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
