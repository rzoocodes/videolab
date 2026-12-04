"""Local web UI: upload a video / voice / story, watch it render, grab the results.

Run with `videolab ui`. Binds to 127.0.0.1 only (this Mac). Jobs run one at a time in a background
thread using the same pipeline as the CLI; results stay in projects/<name>/output.
"""
from __future__ import annotations

import io
import json
import os
import itertools
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from . import projects
from .config import load_config

STATIC = Path(os.environ.get("VIDEOLAB_UI_STATIC") or Path(__file__).resolve().parent / "ui_static")   # a test copy can use its own page
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".insv", ".lrv"}
AUDIO_EXT = {".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".aiff", ".aif", ".caf"}
TEXT_EXT = {".txt", ".md", ".srt", ".json"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def slug(s: str, n: int = 60) -> str:
    s = re.sub(r"[^\w\s-]", "", s, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", s)[:n].strip("-")


# ------------------------------------------------------------------ jobs

class Job:
    _ids = itertools.count(1)

    def __init__(self, project: str, kind: str, label: str, inputs: list[Path], opts: dict):
        self.id = next(self._ids)
        self.project, self.kind, self.label, self.inputs, self.opts = project, kind, label, inputs, opts
        self.status = "queued"  # queued | running | done | failed
        self.log: list[str] = []
        self.outputs: list[str] = []  # output folder names under projects/<p>/output
        self.error: str | None = None
        self.created = time.time()
        self.started: float | None = None
        self.finished: float | None = None

    def add(self, line: str) -> None:
        for ln in str(line).splitlines():
            if ln.strip():
                self.log.append(ln.rstrip())
        del self.log[:-2000]

    def view(self, full: bool = False) -> dict:
        d = {"id": self.id, "project": self.project, "kind": self.kind, "label": self.label,
             "status": self.status, "outputs": self.outputs, "error": self.error, "created": self.created,
             "started": self.started, "finished": self.finished, "last": self.log[-1] if self.log else ""}
        if full:
            d["log"] = self.log
        return d


JOBS: dict[int, Job] = {}
QUEUE: "queue.Queue[Job]" = queue.Queue()
_current: Job | None = None
_worker: threading.Thread | None = None


class _Tee(io.TextIOBase):
    """Send print() output from the worker thread into the running job's log as well."""

    def __init__(self, orig):
        self.orig = orig
        self.buf = ""

    def write(self, s: str) -> int:
        self.orig.write(s)
        if _current is not None and threading.current_thread() is _worker:
            self.buf += s
            *lines, self.buf = re.split(r"[\r\n]", self.buf)
            for ln in lines:
                _current.add(ln)
        return len(s)

    def flush(self) -> None:
        self.orig.flush()


def _run(job: Job) -> None:
    from .pipeline import process

    cfg = load_config(projects.resolve(job.project))
    if job.kind == "thumb":  # Thumbnails project: pictures only, in the chosen channel's look
        from .thumbnail import make_only_thumbnails, style_config

        o = job.opts
        out = projects.PROJECTS / job.project / cfg["paths"]["output"] / o["folder"]
        make_only_thumbnails(job.inputs[0], style_config(cfg, out), out, o["title"], o.get("thumb_text", ""),
                             o.get("moment", ""), log=job.add)
        job.outputs.append(out.name)
        return
    if job.kind == "recap_cc":       # cricket: an animated highlights video written by Claude Code (no stream needed)
        _make_recap_cc(job, cfg)
        return
    if job.kind == "match_shorts":   # cricket: Shorts & Reels for a match that wasn't streamed
        _make_match_shorts(job, cfg)
        return
    if job.kind == "built_short":    # cricket: one Short built part by part on Make from a match -> Build a Short
        from . import cricket_builder as cb
        from .story import slug
        o = job.opts
        root = Path(cfg["_root"])
        d = cb.load_cached(o["url"], root / cfg["paths"]["output"] / ".builder")
        T = d["teams"]
        name = slug(" vs ".join(T[d["totals"][i]["bat"]]["name"] for i in ("1", "2")) + " " + d["desc"].split(",")[0], 60) + "-short"
        out = cb.render(d, o["parts"], root / cfg["paths"]["output"] / name, cfg, look=o.get("look") or "navy",
                        music_on=o.get("music", True), log=job.add)
        job.outputs.append(out.name)
        return
    if job.kind == "template_short":   # cricket: a ready template + a topic (Make from a match -> Short from a template)
        from .catalog_shorts import make
        job.outputs.append(make(job.opts["tpl"], job.opts["topic"], cfg, log=job.add, music=job.opts.get("music", ""), look=job.opts.get("look", "")).name)
        return
    if job.kind == "highlights":   # cricket: big moments cut from OBS's recording of the stream
        from .cricket_highlights import make_highlights
        out = make_highlights(Path(job.inputs[0]), cfg, log=job.add)
        job.outputs.append(out.name)
        return
    n = job.opts.get("shorts")
    if n is not None:
        cfg["shorts"]["count"] = n
        if job.kind in ("story", "tech"):
            cfg[job.kind]["shorts"] = n
    for src in job.inputs:
        out = process(src, cfg, use_ai=not job.opts.get("no_ai"), fresh=bool(job.opts.get("fresh")), log=job.add)
        job.outputs.append(Path(out).name)


def _loop() -> None:
    global _current
    while True:
        job = QUEUE.get()
        _current = job
        job.status, job.started = "running", time.time()
        try:
            _run(job)
            job.status = "done"
        except BaseException as e:  # SystemExit carries friendly messages from the pipeline
            job.status = "failed"
            job.error = str(e) or e.__class__.__name__
            if not isinstance(e, SystemExit):
                job.add(traceback.format_exc())
            job.add(f"✘ {job.error}")
        finally:
            job.finished = time.time()
            _current = None


def _submit(job: Job) -> Job:
    JOBS[job.id] = job
    QUEUE.put(job)
    return job


# Jobs that wait for Claude: the video is rendered only after Claude has written plan.json (using the
# user's brief.json) into its output folder — or when the user clicks "Plan it now without Claude".

def _job_outs(job: Job) -> list[Path]:
    from .pipeline import output_name

    root, cfg = _project(job.project)
    return [root / cfg["paths"]["output"] / output_name(Path(src).resolve()) for src in job.inputs]


def _hold(job: Job) -> Job:
    JOBS[job.id] = job
    if all((o / "plan.json").exists() for o in _job_outs(job)):
        return _release(job)
    job.status = "waiting"
    job.add("Waiting for Claude to plan this video (tell Claude: “plan my new video”).")
    return job


def _release(job: Job, note: str = "") -> Job:
    for o in _job_outs(job):
        b = o / "brief.json"
        if b.exists():
            d = json.loads(b.read_text())
            d["waiting"] = False
            b.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    if note:
        job.add(note)
    job.status = "queued"
    QUEUE.put(job)
    return job


def _waiter() -> None:
    while True:
        time.sleep(3)
        for job in list(JOBS.values()):
            try:
                if job.status == "waiting" and all((o / "plan.json").exists() for o in _job_outs(job)):
                    _release(job, "Claude's plan is ready — rendering.")
            except Exception:  # a bad project/path must not stop the waiter
                pass


def _restore_waiting() -> None:
    """After a restart: videos whose brief.json still says waiting come back as waiting jobs."""
    for name in projects.list_projects():
        try:
            root, cfg = _project(name)
        except HTTPException:
            continue
        out = root / cfg["paths"]["output"]
        for b in sorted(out.glob("*/brief.json")) if out.exists() else []:
            try:
                d = json.loads(b.read_text())
            except ValueError:
                continue
            if d.get("waiting") and Path(d.get("source", "")).exists():
                _hold(Job(name, _kind(cfg), d.get("label") or b.parent.name, [Path(d["source"])],
                          {"no_ai": False, "fresh": False, "shorts": None, "wait": True}))


# ------------------------------------------------------------------ helpers

def _project(name: str) -> tuple[Path, dict]:
    if name not in projects.list_projects():
        raise HTTPException(404, f"no project {name}")
    cfg = load_config(projects.PROJECTS / name / "config.yaml")
    return projects.PROJECTS / name, cfg


def _kind(cfg: dict) -> str:
    return str(cfg["source"].get("type", "game"))


def _save(up: UploadFile, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    name = Path(up.filename or "upload").name
    target = dest / name
    tmp = target.with_name(target.name + ".part")
    with open(tmp, "wb") as f:
        shutil.copyfileobj(up.file, f, 8 * 1024 * 1024)
    tmp.replace(target)
    return target


def _video_inputs(files: list[Path]) -> list[Path]:
    """Process each video once; an Insta360 .lrv is skipped when its .insv partner is present."""
    names = {f.name for f in files}
    out = []
    for f in files:
        m = re.match(r"LRV_(\d{8}_\d{6})_01_(\d+)\.lrv$", f.name, re.I)
        if m and f"VID_{m.group(1)}_00_{m.group(2)}.insv" in names:
            continue
        out.append(f)
    return out


def _inside(base: Path, p: Path) -> bool:
    try:
        p.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


# ------------------------------------------------------------------ app

app = FastAPI(title="VideoLab")


# phone access (2026-12-02): the server listens on every network, but only this Mac and the user's own
# Tailscale devices (100.64.0.0/10, fd7a:115c:a1e0::/48) get in; home Wi-Fi and anything else gets 403
import ipaddress as _ip  # noqa: E402
_OK_NETS = [_ip.ip_network(n) for n in ("127.0.0.0/8", "::1/128", "100.64.0.0/10", "fd7a:115c:a1e0::/48")]


@app.middleware("http")
async def _only_mac_and_tailscale(request: Request, call_next):
    try:
        ok = any(_ip.ip_address((request.client.host or "").split("%")[0]) in n for n in _OK_NETS)
    except ValueError:
        ok = False
    if not ok:
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse("VideoLab: not allowed from this network", status_code=403)
    return await call_next(request)

from .media import router as _media_router  # noqa: E402  Library → Media (project / global / Photos)

app.include_router(_media_router)


@app.get("/", response_class=HTMLResponse)
def index():
    # never cached: an open tab / the menu-bar app always gets the newest page after an update
    return HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-store, max-age=0"})


@app.get("/api/projects")
def api_projects():
    res = []
    for name in projects.list_projects():
        cfg = load_config(projects.PROJECTS / name / "config.yaml")
        ideas = []
        if _kind(cfg) == "tech":
            inbox = projects.PROJECTS / name / cfg["paths"]["inbox"]
            if inbox.exists():
                ideas = sorted(d.name for d in inbox.iterdir() if d.is_dir() and d.name not in ("done", "failed")
                               and ((d / "plan.json").exists() or (d / "script.md").exists()))
        res.append({"name": name, "type": _kind(cfg), "channel": cfg["channel"].get("name", name), "ideas": ideas,
                    **({"styles": _style_projects()} if _kind(cfg) == "thumb" else {})})
    return res


def _style_projects() -> list[str]:
    """Channels whose thumbnail look the Thumbnails project can use (gameplay channels; gta6 first)."""
    names = [n for n in projects.list_projects()
             if _kind(load_config(projects.PROJECTS / n / "config.yaml")) in ("game", "flat")]
    return sorted(names, key=lambda n: (n != "gta6", n))


@app.post("/api/jobs")
def api_create_job(
    project: str = Form(...),
    title: str = Form(""),
    text: str = Form(""),
    disk_path: str = Form(""),
    idea: str = Form(""),
    shorts: str = Form(""),
    no_ai: bool = Form(False),
    fresh: bool = Form(False),
    files: list[UploadFile] = File(default=[]),
    brief_kind: str = Form("gameplay"),
    brief_title: str = Form(""),
    brief_thumb: str = Form(""),
    brief_moment: str = Form(""),
    brief_shorts: str = Form(""),
    brief_notes: str = Form(""),
    wait_claude: bool = Form(True),
    language: str = Form(""),
    style: str = Form(""),
):
    root, cfg = _project(project)
    kind = _kind(cfg)
    inbox = root / cfg["paths"]["inbox"]
    files = [f for f in files if f.filename]
    opts = {"no_ai": no_ai, "fresh": fresh, "shorts": int(shorts) if shorts.strip().isdigit() else None}

    if kind == "story":
        if not text.strip() and files:
            text = files[0].file.read().decode("utf-8", "replace")
        if not text.strip():
            raise HTTPException(400, "Paste the story (or upload a .txt file).")
        name = slug(title) or slug(text.strip().splitlines()[0], 40) or f"story-{int(time.time())}"
        src = inbox / "uploads" / f"{name}.txt"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(text.strip() + "\n", encoding="utf-8")
        return _submit(Job(project, kind, title or name, [src], opts)).view()

    if kind == "tech":
        if idea:
            folder = inbox / Path(idea).name
            if not folder.is_dir():
                raise HTTPException(400, f"No idea folder {idea}")
        else:
            name = slug(title)
            if not name:
                raise HTTPException(400, "Give the video a title (or pick an existing idea).")
            folder = inbox / name
            folder.mkdir(parents=True, exist_ok=True)
        if text.strip():
            (folder / "script.md").write_text(text.strip() + "\n", encoding="utf-8")
        for up in files:
            ext = Path(up.filename).suffix.lower()
            if ext in AUDIO_EXT or ext in VIDEO_EXT or ext in {".md", ".txt", ".json"}:
                saved = _save(up, folder)
                if ext == ".txt":
                    saved.replace(folder / "script.md")
        if not ((folder / "plan.json").exists() or (folder / "script.md").exists()):
            raise HTTPException(400, "Paste the script or upload script.md / plan.json.")
        if language in ("english", "hinglish"):  # per-video language
            _set_language(folder, language)
        if not any(f.suffix.lower() in AUDIO_EXT for f in folder.iterdir()):
            raise HTTPException(400, "Upload your voice recording (.m4a / .mp3 / .wav).")
        return _submit(Job(project, kind, title or folder.name, [folder], opts)).view()

    if kind == "thumb":  # thumbnails only: one screenshot or clip + the title
        title_ = brief_title.strip()
        if not title_:
            raise HTTPException(400, "Type the title (the thumbnail text comes from it).")
        src = None
        line = next((x.strip().strip("'\"") for x in disk_path.splitlines() if x.strip()), "")
        if line:
            src = Path(line).expanduser()
            if not src.is_file():
                raise HTTPException(400, f"Not found on disk: {src}")
        elif files:
            if len(files) > 1:
                raise HTTPException(400, "One picture or clip at a time.")
            ext = Path(files[0].filename).suffix.lower()
            if ext not in VIDEO_EXT and ext not in IMAGE_EXT | {".heic"}:
                raise HTTPException(400, f"{files[0].filename}: not a picture or video")
            src = _save(files[0], inbox / "uploads")
        if src is None:
            raise HTTPException(400, "Drop a screenshot or a clip.")
        styles = _style_projects()
        style = style if style in styles else (styles[0] if styles else "")
        folder = slug(title_) or f"thumb-{int(time.time())}"
        out = root / cfg["paths"]["output"] / folder
        out.mkdir(parents=True, exist_ok=True)
        (out / "brief.json").write_text(json.dumps(
            {"kind": "thumbnails", "title": title_, "thumbnail_text": brief_thumb.strip(),
             "best_moment": brief_moment.strip(), "style": style, "project": project, "source": str(src.resolve()),
             "label": title_, "waiting": False, "created": time.strftime("%Y-%m-%d %H:%M")},
            indent=1, ensure_ascii=False), encoding="utf-8")
        return _submit(Job(project, kind, title_, [src], {
            "folder": folder, "title": title_, "thumb_text": brief_thumb.strip(), "moment": brief_moment.strip()})).view()

    # game / 360: video files
    paths: list[Path] = []
    for line in disk_path.splitlines():
        line = line.strip().strip("'\"")
        if line:
            p = Path(line).expanduser()
            if not p.is_file():
                raise HTTPException(400, f"Not found on disk: {p}")
            paths.append(p)
    for up in files:
        if Path(up.filename).suffix.lower() not in VIDEO_EXT:
            raise HTTPException(400, f"{up.filename}: not a video file")
        paths.append(_save(up, inbox / "uploads"))
    if not paths:
        raise HTTPException(400, "Upload a video or give a file path on this Mac.")
    inputs = _video_inputs(paths)
    label = brief_title.strip() or title or ", ".join(p.name for p in inputs)
    brief = {"kind": "guide" if brief_kind == "guide" else "gameplay", "title": brief_title.strip(), "thumbnail_text": brief_thumb.strip(), "best_moment": brief_moment.strip(),
             "shorts": brief_shorts.strip(), "notes": brief_notes.strip()}
    from .pipeline import output_name

    for src in inputs:  # the user's input goes next to the video's plan, for Claude + the planner
        out = root / cfg["paths"]["output"] / output_name(src.resolve())
        out.mkdir(parents=True, exist_ok=True)
        if fresh:
            (out / "plan.json").unlink(missing_ok=True)
        (out / "brief.json").write_text(json.dumps(
            {**brief, "project": project, "source": str(src.resolve()), "label": label,
             "waiting": wait_claude, "created": time.strftime("%Y-%m-%d %H:%M")}, indent=1, ensure_ascii=False),
            encoding="utf-8")
    job = Job(project, kind, label, inputs, {**opts, "fresh": False, "wait": wait_claude})
    return (_hold(job) if wait_claude else _submit(job)).view()


@app.get("/api/jobs")
def api_jobs():
    return [j.view() for j in sorted(JOBS.values(), key=lambda j: -j.id)]


@app.get("/api/jobs/{jid}")
def api_job(jid: int):
    if jid not in JOBS:
        raise HTTPException(404)
    return JOBS[jid].view(full=True)


def _partial(p: Path) -> bool:
    """Files still being rendered (swapped in when complete) are not shown."""
    return ".rendering." in p.name or ".subs-tmp." in p.name or p.name.endswith(".part")


def _title(d: Path) -> str:
    """What the video is called: the user's own title from the New video form, else the plan's main title."""
    for f, get in (("brief.json", lambda j: j.get("title") or j.get("label")),
                   ("plan.json", lambda j: (j.get("titles") or [""])[0]),
                   ("match.json", lambda j: j.get("title") or "")):          # cricket: the match recap's name
        try:
            t = get(_json.loads((d / f).read_text())) if (d / f).exists() else ""
        except (ValueError, OSError):
            t = ""
        if t and not t.lower().startswith("elgato studio"):
            return t
    return ""


_VINFO: dict = {}


def _vinfo(p: Path) -> dict:
    """Duration + height of a finished video (Library tiles), cached by path/size/mtime."""
    st = p.stat()
    key = (str(p), st.st_size, st.st_mtime)
    if key not in _VINFO:
        try:
            from .ff import probe
            m = probe(p)
            _VINFO[key] = {"duration": round(m.duration, 1), "height": m.height}
        except Exception:
            _VINFO[key] = {}
    return _VINFO[key]


def _published(d: Path) -> int:
    """How many of a folder's videos VideoLab has uploaded to YouTube (uploaded.json)."""
    try:
        return len(json.loads((d / "uploaded.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return 0


@app.get("/api/outputs/{project}")
def api_outputs(project: str):
    root, cfg = _project(project)
    out = root / cfg["paths"]["output"]
    res, busy = [], _busy()
    if out.exists():
        for d in out.iterdir():
            if d.is_dir() and not d.name.startswith("."):
                vids = [p for p in d.rglob("*.mp4") if ".work" not in p.parts and not _partial(p)]
                thumb = next((p for pat in ("thumbnail.jpg", "thumbnails/*.jpg", "shorts/*_cover.jpg")
                              for p in sorted(d.glob(pat))), None)
                if not vids and not thumb and not _is_busy(d, busy):
                    continue        # nothing finished or rendering in it (e.g. a highlights folder that never got a video)
                long_v = sorted((v for v in vids if "shorts" not in v.relative_to(d).parts), key=lambda v: -v.stat().st_size)
                info = _vinfo(long_v[0]) if long_v else {}
                res.append({"name": d.name, "title": _title(d), "modified": max((p.stat().st_mtime for p in vids), default=d.stat().st_mtime),
                            "videos": len(vids), "shorts": len(vids) - len(long_v),
                            "duration": info.get("duration"), "height": info.get("height"),
                            "thumb": str(thumb.relative_to(root)) if thumb else None,
                            "open_notes": sum(n.get("status") == "open" for n in _notes(d)),
                            "published": _published(d)})
    return sorted(res, key=lambda r: -r["modified"])


@app.get("/api/outputs/{project}/{name}")
def api_output(project: str, name: str):
    root, cfg = _project(project)
    d = root / cfg["paths"]["output"] / name
    if not d.is_dir() or not _inside(root, d):
        raise HTTPException(404)
    files = sorted((p for p in d.rglob("*") if p.is_file() and ".work" not in p.relative_to(d).parts
                    and not _partial(p)),
                   key=lambda p: (len(p.relative_to(d).parts), str(p)))
    long_v, short_v, images, texts, every = [], [], [], [], []
    for p in files:
        rel = str(p.relative_to(root))
        ext = p.suffix.lower()
        if not p.name.startswith("."):
            every.append({"path": rel, "name": str(p.relative_to(d)), "size": p.stat().st_size})
        if ext == ".mp4":
            (short_v if "shorts" in p.relative_to(d).parts else long_v).append(
                {"path": rel, "name": p.name, "size": p.stat().st_size})
        elif ext in IMAGE_EXT:
            images.append({"path": rel, "name": p.name, "size": p.stat().st_size, "mtime": int(p.stat().st_mtime)})
        elif ext in {".txt", ".srt"}:
            texts.append({"path": rel, "name": str(p.relative_to(d)),
                          "text": p.read_text(encoding="utf-8", errors="replace")[:20000]})
    from .thumbnail import QUICK_FIXES, fixable

    for i in images:
        i["fix"] = fixable(d, str((root / i["path"]).relative_to(d)))
    fixes = dict(QUICK_FIXES)
    try:  # a screenshot has only one picture: no "earlier/later frame"
        from .thumbnail import is_image
        if is_image(_json.loads((d / ".work" / "analysis.json").read_text())["source"]):
            fixes.pop("earlier", None), fixes.pop("later", None)
    except (OSError, ValueError, KeyError):
        pass
    return {"name": name, "folder": str(d), "rel": str(d.relative_to(root)), "long": long_v, "shorts": short_v,
            "images": images, "texts": texts, "files": every, "busy": _is_busy(d, _busy()), "title": _title(d),
            "feedback": _notes(d), "fixes": fixes, "kind": _kind(cfg),
            "animation": (d / "animation.tsx").exists() or (root / cfg["paths"]["inbox"] / name / "animation.tsx").exists(),
            "language": _plan_language(d),
            "brief": _json.loads((d / "brief.json").read_text()) if (d / "brief.json").exists() else None}


@app.get("/files/{project}/{path:path}")
def api_file(project: str, path: str):
    root, _ = _project(project)
    p = root / path
    if not p.is_file() or not _inside(root, p):
        raise HTTPException(404)
    return FileResponse(p)


def _set_language(folder: Path, language: str) -> None:
    pj, md = folder / "plan.json", folder / "script.md"
    if pj.exists():
        data = _json.loads(pj.read_text())
        data["language"] = language
        pj.write_text(_json.dumps(data, indent=2, ensure_ascii=False))
    elif md.exists():
        import re as _re
        text = md.read_text()
        if _re.search(r"^language:", text, _re.M | _re.I):
            text = _re.sub(r"^language:.*$", f"language: {language}", text, count=1, flags=_re.M | _re.I)
        else:
            text = _re.sub(r"^(# .+)$", rf"\1\n\nlanguage: {language}", text, count=1, flags=_re.M)
        md.write_text(text)


def _plan_language(d: Path) -> str | None:
    try:
        return _json.loads((d / "plan.json").read_text()).get("language")
    except Exception:
        return None


_STUDIO: dict = {}


STUDIO_PORT = 3123


def _animations() -> list[dict]:
    """Every tech video that has its own animation.tsx (inbox folder)."""
    res = []
    for name in projects.list_projects():
        root, cfg = _project(name)
        if _kind(cfg) != "tech":
            continue
        for f in sorted((root / cfg["paths"]["inbox"]).glob("*/animation.tsx")):
            res.append({"project": name, "name": f.parent.name})
    return res


def _studio_state() -> dict:
    proc = _STUDIO.get("proc")
    running = bool(proc and proc.poll() is None)
    from .tech import studio_id

    video = _STUDIO.get("video") if running else None
    comp = studio_id(video["project"], video["name"]) if video else "Tech"
    return {"running": running, "video": video, "url": f"http://localhost:{STUDIO_PORT}/{comp}",
            "animations": _animations()}


@app.get("/api/studio")
def api_studio():
    return _studio_state()


@app.post("/api/studio/stop")
def api_studio_stop():
    old = _STUDIO.pop("proc", None)
    if old and old.poll() is None:
        old.terminate()
        old.wait(timeout=10)
    _STUDIO.pop("video", None)
    return _studio_state()


@app.post("/api/preview")
def api_preview(project: str = Form(...), name: str = Form(...)):
    """Tech videos: run Remotion Studio on this video's animation (real voice timing). VideoLab shows it in
    its Studio tab (iframe), so everything stays inside the app."""
    import socket

    root, cfg = _project(project)
    folder = root / cfg["paths"]["inbox"] / Path(name).name
    if not (folder / "animation.tsx").exists():
        raise HTTPException(404, "This video has no animation.tsx in its inbox folder.")
    from .tech import preview

    api_studio_stop()
    proc = preview(folder, cfg, block=False, port=STUDIO_PORT, log=lambda *a: None)
    _STUDIO.update(proc=proc, video={"project": project, "name": folder.name})
    for _ in range(120):  # wait until the studio answers
        with socket.socket() as sk:
            if sk.connect_ex(("127.0.0.1", STUDIO_PORT)) == 0:
                break
        if proc.poll() is not None:
            raise HTTPException(500, "Studio failed to start (see ~/Library/Logs/videolab-ui.log)")
        time.sleep(0.5)
    return _studio_state()


@app.post("/api/reveal")
def api_reveal(project: str = Form(...), path: str = Form("")):
    root, cfg = _project(project)
    p = (root / path) if path else root / cfg["paths"]["output"]
    if not p.exists() or not _inside(root, p):
        raise HTTPException(404)
    subprocess.run(["open", "-R", str(p)] if p.is_file() else ["open", str(p)], check=False)
    return {"ok": True}


# ------------------------------------------------------------------ file management
# Everything stays inside projects/<name>/{output,inbox}; deletes go to the macOS Trash.

FILEHUB_DIR = Path.home() / "FileHub"
KEEP_IN_WORK = {".py", ".json", ".srt", ".txt", ".md"}  # hand-made scripts, plan/transcripts


def _du(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())


def _managed(project: str, path: str) -> tuple[Path, Path, dict]:
    """Resolve a project-relative path that must live inside the project's output/ or inbox/ folder."""
    root, cfg = _project(project)
    p = (root / path).resolve() if path else root
    bases = [(root / cfg["paths"]["output"]).resolve(), (root / cfg["paths"]["inbox"]).resolve()]
    if not path or ".." in Path(path).parts or not any(_inside(b, p) and p != b for b in bases):
        raise HTTPException(400, "Only files inside this project's output or inbox can be changed.")
    if not p.exists():
        raise HTTPException(404, "File not found (already moved?)")
    return root, p, cfg


def _busy() -> list[Path]:
    """Inputs and output folders of queued/running jobs."""
    from .pipeline import slug as out_slug

    busy = []
    for j in list(JOBS.values()):
        if j.status in ("queued", "running"):
            root, cfg = _project(j.project)
            for src in j.inputs:
                busy.append(Path(src).resolve())
                busy.append((root / cfg["paths"]["output"] / out_slug(Path(src).stem, 80)).resolve())
    return busy


def _is_busy(p: Path, busy: list[Path]) -> bool:
    p = p.resolve()
    return any(p == b or _inside(b, p) or _inside(p, b) for b in busy)


def _check_free(p: Path) -> None:
    if _is_busy(p, _busy()):
        raise HTTPException(409, "That video is still rendering — wait for the job to finish.")


def _trash(p: Path) -> None:
    r = subprocess.run(["/usr/bin/trash", str(p)], capture_output=True, text=True)
    if r.returncode != 0 or p.exists():
        raise HTTPException(500, f"Couldn't move to Trash: {r.stderr.strip() or p.name}")


def _free_name(d: Path, name: str) -> Path:
    t = d / name
    stem, ext = Path(name).stem, Path(name).suffix
    i = 2
    while t.exists():
        t = d / f"{stem} ({i}){ext}"
        i += 1
    return t


@app.post("/api/files/delete")
def api_delete(project: str = Form(...), path: str = Form(...)):
    _, p, _ = _managed(project, path)
    _check_free(p)
    size = _du(p)
    _trash(p)
    return {"ok": True, "freed": size}


@app.post("/api/files/rename")
def api_rename(project: str = Form(...), path: str = Form(...), name: str = Form(...)):
    root, p, _ = _managed(project, path)
    _check_free(p)
    name = name.strip()
    if not name or "/" in name or name.startswith("."):
        raise HTTPException(400, "Give a plain name (no slashes).")
    if p.is_file() and not Path(name).suffix:
        name += p.suffix  # keep the extension if they left it off
    t = p.with_name(name)
    if t.exists():
        raise HTTPException(409, f"{name} already exists here.")
    p.rename(t)
    return {"ok": True, "path": str(t.relative_to(root.resolve())), "name": t.name}


@app.post("/api/files/to-filehub")
def api_to_filehub(project: str = Form(...), path: str = Form(...)):
    _, p, _ = _managed(project, path)
    if not p.is_file():
        raise HTTPException(400, "Pick a file, not a folder.")
    FILEHUB_DIR.mkdir(exist_ok=True)
    t = _free_name(FILEHUB_DIR, p.name)
    # APFS clone: instant and takes no extra space; plain copy as a fallback
    if subprocess.run(["/bin/cp", "-c", str(p), str(t)], capture_output=True).returncode != 0:
        shutil.copy2(p, t)
    return {"ok": True, "name": t.name}


def _work_junk(d: Path) -> list[Path]:
    w = d / ".work"
    if not w.is_dir():
        return []
    return [f for f in w.rglob("*") if f.is_file() and f.suffix.lower() not in KEEP_IN_WORK]


@app.get("/api/storage/{project}")
def api_storage(project: str):
    from .pipeline import slug as out_slug

    root, cfg = _project(project)
    out, inbox = root / cfg["paths"]["output"], root / cfg["paths"]["inbox"]
    busy = _busy()
    outputs = []
    if out.exists():
        for d in out.iterdir():
            if d.is_dir() and not d.name.startswith("."):
                total = _du(d)
                work = _du(d / ".work") if (d / ".work").exists() else 0
                outputs.append({"name": d.name, "path": str(d.relative_to(root)), "size": total - work, "work": work,
                                "junk": sum(f.stat().st_size for f in _work_junk(d)), "busy": _is_busy(d, busy),
                                "modified": d.stat().st_mtime})
    done = {o["name"] for o in outputs if any((out / o["name"] / s).exists() for s in ("youtube", "shorts"))}
    originals = []
    if inbox.exists():
        for f in inbox.rglob("*"):
            if f.is_file() and f.suffix.lower() in VIDEO_EXT | AUDIO_EXT:
                originals.append({"name": f.name, "path": str(f.relative_to(root)), "size": f.stat().st_size,
                                  "folder": str(f.parent.relative_to(inbox)) if f.parent != inbox else "",
                                  "processed": out_slug(f.stem, 80) in done, "busy": _is_busy(f, busy),
                                  "modified": f.stat().st_mtime})
    outputs.sort(key=lambda o: -o["modified"])
    originals.sort(key=lambda o: -o["modified"])
    return {"outputs": outputs, "originals": originals,
            "totals": {"outputs": sum(o["size"] for o in outputs), "work": sum(o["work"] for o in outputs),
                       "originals": sum(o["size"] for o in originals)}}


@app.post("/api/files/clean-work")
def api_clean_work(project: str = Form(...), name: str = Form("")):
    """Trash the scratch files in .work (frames, audio, previews); keeps scripts, plan and transcripts."""
    root, cfg = _project(project)
    out = root / cfg["paths"]["output"]
    if name:
        dirs = [out / Path(name).name]
        if not dirs[0].is_dir():
            raise HTTPException(404, f"No output {name}")
    else:
        dirs = [d for d in out.iterdir() if d.is_dir() and not d.name.startswith(".")] if out.exists() else []
    busy = _busy()
    freed, skipped = 0, []
    for d in dirs:
        if _is_busy(d, busy):
            skipped.append(d.name)
            continue
        junk = _work_junk(d)
        if not junk:
            continue
        freed += sum(f.stat().st_size for f in junk)
        for i in range(0, len(junk), 200):  # one trash call per batch, not per file
            subprocess.run(["/usr/bin/trash", *map(str, junk[i:i + 200])], capture_output=True)
        for sub in sorted((p for p in (d / ".work").rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
            if not any(sub.iterdir()):
                sub.rmdir()
    return {"ok": True, "freed": freed, "skipped": skipped}


# ------------------------------------------------------------------ feedback
# Notes on any file (or the whole video) are kept in <output>/feedback.json for the next Claude session
# ("check feedback"); title thumbnails and Short covers also have one-click fixes the app runs itself.

import json as _json
import uuid as _uuid

_FIX_LOCK = threading.Lock()


def _out_dir(project: str, name: str) -> tuple[Path, Path, dict]:
    root, cfg = _project(project)
    d = root / cfg["paths"]["output"] / name
    if not name or "/" in name or not d.is_dir() or not _inside(root, d):
        raise HTTPException(404, "Video not found")
    return root, d, cfg


def _notes(d: Path) -> list[dict]:
    try:
        return _json.loads((d / "feedback.json").read_text()) if (d / "feedback.json").exists() else []
    except ValueError:
        return []


def _save_notes(d: Path, notes: list[dict]) -> None:
    (d / "feedback.json").write_text(_json.dumps(notes, indent=1, ensure_ascii=False), encoding="utf-8")


@app.post("/api/feedback/add")
def api_feedback_add(project: str = Form(...), name: str = Form(...), file: str = Form(""),
                     note: str = Form(...), at: str = Form("")):
    _, d, _ = _out_dir(project, name)
    note = note.strip()
    if not note:
        raise HTTPException(400, "Write what should change first.")
    if file and (".." in Path(file).parts or not (d / file).is_file()):
        raise HTTPException(400, "That file isn't in this video's folder.")
    item = {"id": _uuid.uuid4().hex[:8], "file": file, "note": note[:4000],
            "at": round(float(at), 1) if at else None, "status": "open",
            "created": time.strftime("%Y-%m-%d %H:%M")}
    notes = _notes(d)
    notes.append(item)
    _save_notes(d, notes)
    return item


@app.post("/api/feedback/set")
def api_feedback_set(project: str = Form(...), name: str = Form(...), id: str = Form(...),
                     status: str = Form(""), delete: str = Form("")):
    _, d, _ = _out_dir(project, name)
    notes = _notes(d)
    if not any(n["id"] == id for n in notes):
        raise HTTPException(404, "Note not found")
    if delete:
        notes = [n for n in notes if n["id"] != id]
    elif status in ("open", "done"):
        for n in notes:
            if n["id"] == id:
                n["status"] = status
    _save_notes(d, notes)
    return {"ok": True}


@app.post("/api/quickfix")
def api_quickfix(project: str = Form(...), name: str = Form(...), file: str = Form(...), action: str = Form(...)):
    from . import thumbnail

    _, d, cfg = _out_dir(project, name)
    _check_free(d)
    if not _FIX_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Another fix is still running — try again in a few seconds.")
    try:
        changed = thumbnail.quick_fix(d, file, action, thumbnail.style_config(cfg, d))
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(400, str(e))
    finally:
        _FIX_LOCK.release()
    return {"ok": True, "changed": changed, "label": thumbnail.QUICK_FIXES[action]}


@app.post("/api/jobs/{jid}/plan-now")
def api_plan_now(jid: int):
    job = JOBS.get(jid)
    if not job or job.status != "waiting":
        raise HTTPException(404, "No waiting job")
    job.opts["wait"] = False
    _release(job, "Planning without Claude (your input + the local planner).")
    return job.view()


# ------------------------------------------------------------------ tech Studio (templates, live preview)
# The Studio page (ui_static/studio.html) edits a tech video's plan.json part by part: every part uses a scene
# template (src/deck/layouts.tsx) in a style (neon / sketch / 3d). The preview is the same Deck composition the
# final render uses, running in the browser (ui_static/player/player.js), fed with props from build_deck().
_TECH_LOCK = threading.Lock()


def _tech_folder(project: str, video: str) -> tuple[Path, dict, Path]:
    root, cfg = _project(project)
    if _kind(cfg) != "tech":
        raise HTTPException(400, f"{project} is not a tech project")
    folder = root / cfg["paths"]["inbox"] / Path(video).name
    if not folder.is_dir():
        raise HTTPException(404, f"no video {video}")
    return root, cfg, folder


def _tech_props(project: str, video: str) -> dict:
    from . import tech

    root, cfg, folder = _tech_folder(project, video)
    if (folder / "plan.json").exists():
        plan = tech.TechPlan.model_validate_json((folder / "plan.json").read_text())
    elif (folder / "script.md").exists():
        plan = tech.parse_script((folder / "script.md").read_text(), cfg)
    else:
        plan = tech.blank_plan(folder.name.replace("-", " ").title())
    work = root / cfg["paths"]["output"] / folder.name / ".work"
    work.mkdir(parents=True, exist_ok=True)
    log: list[str] = []
    with _TECH_LOCK:
        props = tech.build_deck(plan, folder, tech.find_audio(folder), cfg, work, log.append)
    props.pop("_captions", None)
    look = tech.look_of(plan, cfg)
    return {"plan": json.loads(plan.model_dump_json()), "look": json.loads(look.model_dump_json()), "props": props,
            "thumb": tech.thumb_props(plan, props, look),
            "base": f"/api/tech/pub/{project}/{folder.name}", "voice": bool(tech.find_audio(folder)), "log": log}


# ---------- Live: the cricket score stream (videolab live), started and stopped from the Cricket channel
LIVE_PORT = 8020
_LIVE: dict = {}
_KEYCHAIN = ("videolab-anthropic", "live")  # the Claude key lives in the macOS Keychain, never in project files


def _writers() -> list[str]:
    """The free commentary writers this Mac can use right now (Gemini keys in .env, the local model)."""
    try:
        from . import llm
        out = []
        if llm.gemini_keys():
            out.append(f"Gemini ({len(llm.gemini_keys())} keys)")
        if llm.local_ready(timeout=0.5):
            out.append(f"local {llm.LOCAL_MODEL}")
        return out
    except Exception:
        return []


def _keychain_key() -> str:
    r = subprocess.run(["security", "find-generic-password", "-s", _KEYCHAIN[0], "-a", _KEYCHAIN[1], "-w"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def _live_log() -> Path:
    return Path.home() / "Library" / "Logs" / "videolab-live.log"


def _live_state() -> dict:
    proc = _LIVE.get("proc")
    running = bool(proc and proc.poll() is None)
    other = False
    if not running:  # a stream started from the terminal (./live.sh) counts too
        other = subprocess.run(["pgrep", "-f", "videolab(\\.cli)? -p cricket live"], capture_output=True).returncode == 0
    out = {"running": running or other, "mine": running, "url": _LIVE.get("url") if running else None,
           "started": _LIVE.get("started") if running else None,
           "page": f"http://127.0.0.1:{LIVE_PORT}/", "control": f"http://127.0.0.1:{LIVE_PORT}/control",
           "claude": bool(os.environ.get("ANTHROPIC_API_KEY") or _keychain_key()),
           "writers": _writers()}
    if out["running"]:
        try:
            import requests
            st = requests.get(f"http://127.0.0.1:{LIVE_PORT}/api/state", timeout=1.5).json()
            sc = st.get("score") or {}
            out["match"] = {"title": " · ".join(x for x in (st.get("title"), st.get("desc")) if x),
                            "batting": st.get("battingName") or st.get("batting"),
                            "score": f"{sc.get('runs')}/{sc.get('wickets')}" if sc else None,
                            "overs": sc.get("overs"), "status": st.get("status"), "mode": st.get("mode"),
                            "need": st.get("need"), "target": st.get("target")}
            out["commentary"] = st.get("commentary")
            out["control"] = {"mode": st.get("mode"), "message": st.get("message") or "", "muted": bool(st.get("muted")),
                              "layout": st.get("layout") or ""}
        except Exception:  # noqa: BLE001  still starting up
            out["match"] = None
    try:
        lines = _live_log().read_text(encoding="utf-8", errors="replace").splitlines()
        # spoken lines come in pairs (Hinglish caption, then the Devanagari voice text); keep the readable ones
        out["log"] = [l for l in lines if not re.search(r"[\u0900-\u097F]", l)][-14:]
    except OSError:
        out["log"] = []
    return out


@app.get("/api/live")
def api_live():
    return _live_state()


@app.post("/api/live/start")
def api_live_start(url: str = Form(...), key: str = Form("")):
    url = url.strip()
    if not re.search(r"cricbuzz\.com/[\w-]+/\d{4,}", url):
        raise HTTPException(400, "Paste the match's Cricbuzz link (cricbuzz.com/live-cricket-scores/…).")
    if key.strip():
        subprocess.run(["security", "add-generic-password", "-U", "-s", _KEYCHAIN[0], "-a", _KEYCHAIN[1],
                        "-w", key.strip()], capture_output=True)
    api_live_stop()
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    k = env.get("ANTHROPIC_API_KEY") or _keychain_key()
    if k:
        env["ANTHROPIC_API_KEY"] = k
    log = _live_log()
    log.parent.mkdir(parents=True, exist_ok=True)
    fh = open(log, "w", encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    _LIVE["proc"] = subprocess.Popen([sys.executable, "-m", "videolab.cli", "-p", "cricket", "live", url, "--no-browser"],
                                     cwd=root, env=env, stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
    _LIVE.update(url=url, started=time.time())
    threading.Thread(target=_obs_refresh_when_up, daemon=True).start()
    return _live_state()


def _obs_refresh_when_up() -> None:
    """Once the new stream answers, reload its page in OBS so the new code shows without touching OBS."""
    import requests
    from . import obs
    for _ in range(60):
        time.sleep(1)
        try:
            if requests.get(f"http://127.0.0.1:{LIVE_PORT}/api/state", timeout=1).ok:
                time.sleep(2)
                obs.refresh()
                return
        except Exception:  # noqa: BLE001
            pass


@app.get("/api/obs")
def api_obs():
    from . import obs
    return obs.status()


@app.post("/api/obs")
async def api_obs_do(req: "Request"):
    from . import obs
    body = await req.json()
    act = body.get("action")
    try:
        if act == "setup":
            return obs.setup(f"http://127.0.0.1:{LIVE_PORT}/")
        if act == "refresh":
            ok = obs.refresh()
            if not ok:
                raise HTTPException(409, "Set up the VideoLab scene in OBS first.")
            return obs.status()
        if act in ("start", "stop"):
            return obs.stream(act == "start", instagram=bool(body.get("instagram")))
    except HTTPException:
        raise
    except obs.NeedsBroadcast as e:
        raise HTTPException(409, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, obs._why(e)) from e
    raise HTTPException(400, "unknown action")


# ---------- YouTube broadcasts (cricket channel): schedule, go live and end, all from VideoLab
def _yt_call(fn, *a, **k):
    from . import youtube_live as yt
    try:
        return fn(*a, **k)
    except yt.NotReady as e:
        raise HTTPException(409, str(e)) from e
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        from . import obs
        if isinstance(e, obs.NeedsBroadcast):
            raise HTTPException(409, str(e)) from e
        raise HTTPException(503, yt._why(e)) from e


@app.get("/api/yt")
def api_yt(fresh: int = 0):
    from . import youtube_live as yt
    st = yt.status()
    st["obs_linked"] = yt.obs_linked()
    st["broadcasts"] = []
    if st["connected"]:
        try:
            st["broadcasts"] = yt.upcoming(fresh=bool(fresh))
        except Exception as e:  # noqa: BLE001
            st["error"] = yt._why(e)
    st["studio"] = yt.studio_link()
    st["quota"] = yt.quota_blocked()
    return st


def _design(d) -> str:
    return "B" if str(d or "").upper() == "B" else "A"


def _now_thumb(info: dict, design: str) -> Path:
    """The field thumbnail for the match on the scoreboard (Go live now), made once per match and design."""
    from . import cricket_field_thumb, cricket_thumb, youtube_live as yt
    key = re.sub(r"\W+", "-", "-".join((info.get("teams") or {}).keys()) + "-" + str(info.get("desc") or ""))
    out = yt.DIR / "thumbs" / f"now-{key}-{design}.jpg"
    if not out.exists() or time.time() - out.stat().st_mtime > 6 * 3600:
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            cricket_field_thumb.make(info, out, design=design)
        except Exception as e:  # noqa: BLE001 - no browser etc.: the plain team-colour thumbnail
            print(f"field thumbnail failed ({e}); using the plain one")
            cricket_thumb.make(info, out)
    return out


def _board_info() -> dict:
    import requests
    try:
        st = requests.get("http://127.0.0.1:8020/api/state", timeout=5).json()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, "The scoreboard isn't running. Start the match above first.") from e
    return {"teams": st.get("teams") or {}, "series": st.get("series"), "desc": st.get("desc"),
            "format": st.get("format"), "venue": st.get("venue"), "_st": st}


@app.get("/api/yt/nowthumb")
def api_yt_nowthumb(design: str = "A"):
    info = _board_info()
    info.pop("_st")
    if len(info["teams"]) < 2:
        raise HTTPException(409, "The scoreboard doesn't have the teams yet.")
    return FileResponse(_now_thumb(info, _design(design)), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


def _bc_thumb(vid: str, design: str) -> Path:
    """Thumbnail A or B for a broadcast's match: the match saved when it was made, else the scoreboard's match when
    the teams fit the title, else the teams read from the title."""
    from . import youtube_live as yt, cricsheet
    m = yt.match_of(vid)
    if m.get("url"):
        return _yt_thumb(m["url"], design)
    if m.get("info"):
        return _now_thumb(m["info"], design)
    title = next((b.get("title", "") for b in (yt.upcoming() or []) if b.get("id") == vid), "")
    try:
        info = _board_info()
        info.pop("_st")
        names = list((info.get("teams") or {}).values())
        if len(names) == 2 and all(n.lower() in title.lower() for n in names):
            return _now_thumb(info, design)
    except HTTPException:
        pass
    t = re.match(r"\s*(?:live\s*[:|\-–]?\s*)?(.+?)\s+vs\.?\s+(.+?)(?:\s+live\b|\s*[|·:,(]|$)", title, re.I)
    if not t:
        raise HTTPException(404, "VideoLab can't tell this broadcast's teams. Use your own image instead.")
    a, b = t.group(1).strip(), t.group(2).strip()
    return _now_thumb({"teams": {cricsheet._code(a): a, cricsheet._code(b): b}, "series": "", "desc": ""}, design)


@app.get("/api/yt/bthumb")
def api_yt_bthumb(id: str, design: str = "A"):
    return FileResponse(_bc_thumb(id, _design(design)), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


def _yt_thumb(url: str, design: str = "A") -> Path:
    """The auto thumbnail for a Cricbuzz match (made once per match and design, kept in .youtube/thumbs)."""
    from . import cricket_thumb, youtube_live as yt
    from .live import cricbuzz
    m = re.search(r"cricbuzz\.com/[\w-]+/(\d{4,})", url or "")
    if not m:
        raise HTTPException(400, "Pick a match first.")
    design = _design(design)
    out = yt.DIR / "thumbs" / f"{m.group(1)}-field{'' if design == 'A' else '-B'}.jpg"
    info = None
    if not out.exists() or time.time() - out.stat().st_mtime > 6 * 3600:
        try:
            info = cricbuzz.fetch(url).get("info") or {}
            from . import cricket_field_thumb
            cricket_field_thumb.make(info, out, design=design)   # the field-view thumbnail (team names + the stream's field)
        except ValueError as e:
            raise HTTPException(404, "Cricbuzz didn't give the teams for this match yet.") from e
        except Exception as e:  # noqa: BLE001 - no browser etc.: fall back to the plain team-colour thumbnail
            print(f"field thumbnail failed ({e}); using the plain one")
    if not out.exists():
        try:
            cricket_thumb.make(info if info is not None else (cricbuzz.fetch(url).get("info") or {}), out)
        except ValueError as e:
            raise HTTPException(404, "Cricbuzz didn't give the teams for this match yet.") from e
    return out


@app.get("/api/yt/thumb")
def api_yt_thumb(url: str, design: str = "A"):
    return FileResponse(_yt_thumb(url, design), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


SHORTS_NOTES = """WHAT TO MAKE: YouTube Shorts and Instagram Reels only (the long video is not published).
- Write exactly {n} Shorts, each 20-45 seconds of narration, each built around ONE big moment of the covered play:
  the top knock, the key wicket or spell, a big partnership, the finish, or where the match stands.
- Open every Short with a hook in the first line (a number or a shock), and end with a question for the comments.
- Every Short must make sense on its own to someone who saw nothing of the match.
- Keep the main scene list short (6-8 scenes); it is only material for the Shorts.
"""


def _make_match_shorts(job: "Job", cfg: dict) -> None:
    from .cricket_replay import make_replay_shorts
    from .cricket_source import match_text
    o = job.opts
    if (o.get("source") or {}).get("kind") == "history":   # a match from history (Cricsheet): the same four Shorts
        from . import cricket_hlshort, cricket_shorts, cricsheet
        from .story import slug
        mid = str(o["source"]["id"])
        handle = (cfg.get("channel") or {}).get("handle") or "@rzoogaming"
        d = cricsheet.page_data(mid, handle=handle)
        base = Path(cfg["_root"]) / cfg["paths"]["output"] / (slug(f"{' vs '.join(t['name'] for t in d['teams'].values())} {d['desc']}", 60) + "-shorts")
        out, n = base, 2
        while any((out / "shorts").glob("*.mp4")):     # never write over earlier videos
            out, n = base.with_name(f"{base.name}-v{n}"), n + 1
        out.mkdir(parents=True, exist_ok=True)
        formats = o.get("formats") or ["highlights"]
        drawn = [f for f in formats if f in ("knocks", "spells", "moments")]
        if drawn:
            job.add("▶ drawing from the history data (Cricsheet)…")
            cricket_shorts.add_shorts("", out, drawn, o.get("look") or "navy", handle=handle, d=d, log=job.add)
        if "highlights" in formats:
            _, facts = cricsheet.facts(mid)
            cricket_hlshort.add("", out, cfg, facts=facts, voice=o.get("voice") or "neerja", log=job.add)
        if not (out / "match.json").exists():
            (out / "match.json").write_text(json.dumps({"title": " vs ".join(t["name"] for t in d["teams"].values()) + f" {d['desc']}",
                                                        "style": "match shorts (history)", "source": "cricsheet"}), encoding="utf-8")
        o["out"] = out.name
        job.outputs.append(out.name)
        return
    if (cfg.get("cricket") or {}).get("shorts_style", "replay") == "replay":     # drawn from match data (silent, no AI)
        from . import cricket_shorts
        from .live import cricbuzz
        from .story import slug
        snap = cricbuzz.fetch(o["url"])
        info = snap.get("info") or {}
        name = slug(f"{snap.get('match_title') or ''} {info.get('desc') or ''} {'latest day' if o.get('scope') == 'day' else ''}", 60) + "-shorts"
        o["out"] = name
        out = Path(cfg["_root"]) / cfg["paths"]["output"] / name
        handle = (cfg.get("channel") or {}).get("handle") or "@rzoogaming"
        formats = [f for f in (o.get("formats") or ["replays"]) if f in ("replays", "highlights") or f in cricket_shorts.FORMATS]
        others = [f for f in formats if f not in ("replays", "highlights")]
        scope = o.get("scope") or "match"
        if formats == ["highlights"]:                  # just the highlights Short (under 60 s)
            from . import cricket_hlshort
            out = cricket_hlshort.make(o["url"], out, cfg, scope=scope, voice=o.get("voice") or "neerja", log=job.add)
            o["out"] = out.name
            job.outputs.append(out.name)
            return
        if "replays" in formats:                       # moment replays (3 Shorts), then the chosen formats in the same folder
            out = make_replay_shorts(o["url"], out, scope=scope, count=int(o.get("count") or 3), handle=handle, log=job.add)
            if others:
                cricket_shorts.add_shorts(o["url"], out, others, o.get("look") or "navy", scope=scope, handle=handle, log=job.add)
        else:
            out = cricket_shorts.make(o["url"], out, others, o.get("look") or "navy", scope=scope, handle=handle, log=job.add) \
                if others else out
        if "highlights" in formats:                    # the highlights Short goes into the same folder
            from . import cricket_hlshort
            cricket_hlshort.add(o["url"], out, cfg, scope=scope, voice=o.get("voice") or "neerja", log=job.add)
        o["out"] = out.name
        job.outputs.append(out.name)
        return
    from .cricket import make_cricket
    if not os.environ.get("ANTHROPIC_API_KEY"):
        k = _keychain_key()
        if k:
            os.environ["ANTHROPIC_API_KEY"] = k
    job.add("▶ reading the match from Cricbuzz and Cricinfo…")
    name, facts = match_text(o["url"], o.get("scope") or "match", log=job.add)
    n = int(o.get("count") or 3)
    src = projects.PROJECTS / job.project / cfg["paths"]["inbox"] / f"{name}.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(SHORTS_NOTES.format(n=n) + "\n" + facts + "\n", encoding="utf-8")
    o["out"] = name
    cfg.setdefault("cricket", {}).update(shorts=n, minutes="1")
    out = make_cricket(src, cfg, fresh=True, only={"shorts"}, log=job.add)
    # Instagram captions for the same videos (Reels): title, description, hashtags (Instagram allows 30)
    m = json.loads((out / "match.json").read_text(encoding="utf-8"))
    files = sorted((out / "shorts").glob("*.mp4"))
    caps = []
    for f, sh in zip(files, m.get("shorts") or []):
        tags = list(dict.fromkeys([t for t in sh.get("hashtags", []) if t.lower() != "#shorts"] +
                                  ["#reels", "#cricketreels", "#cricket", "#cricketlovers", "#instacricket"]))[:30]
        caps.append(f"{f.name}\n{sh['title']}\n\n{sh.get('description', '')}\n\n{' '.join(tags)}\n")
    (out / "shorts" / "reels.txt").write_text("\n".join(caps), encoding="utf-8")
    job.outputs.append(out.name)


def _make_recap_cc(job: "Job", cfg: dict) -> None:
    """Match link -> facts (Cricbuzz + Cricinfo) -> script by Claude Code (claude.ai plan, no API cost) -> recap video,
    thumbnail and Short in a new output folder (earlier versions are kept)."""
    from .cricket import make_cricket
    from .cricket_cc import make_plan
    from .cricket_source import match_text
    from .story import slug
    o = job.opts
    src = o.get("source") or {}
    if src.get("kind") == "history":                    # a match from history (Cricsheet)
        from . import cricsheet
        job.add("▶ reading the match from the history data (Cricsheet)…")
        name, facts = cricsheet.facts(src["id"])
        suffix = "highlights"
    elif src.get("kind") == "story":                    # a team's whole tournament
        from . import cricsheet
        job.add(f"▶ reading {src['team']}'s {src['event']} {src['season']} from the history data (Cricsheet)…")
        name, facts = cricsheet.story_facts(src["team"], src["event"], src["season"])
        suffix = ""
    else:
        job.add("▶ reading the match from Cricbuzz and Cricinfo…")
        name, facts = match_text(o["url"], o.get("scope") or "match", log=job.add)
        suffix = "highlights"
    base = Path(cfg["_root"]) / cfg["paths"]["output"]
    stem = slug(re.sub(r"[-\s]*shorts$", "", name) + (" " + suffix if suffix else ""), 60)
    n, i = stem, 2
    while (base / slug(n)).exists() or (projects.PROJECTS / job.project / cfg["paths"]["inbox"] / f"{n}.txt").exists():
        n, i = f"{stem}-{i}", i + 1
    src = projects.PROJECTS / job.project / cfg["paths"]["inbox"] / f"{n}.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(facts + "\n", encoding="utf-8")
    o["out"] = slug(src.stem)
    make_plan(src, base / slug(src.stem), cfg, log=job.add)
    out = make_cricket(src, cfg, log=job.add)            # uses the match.json Claude Code just wrote
    job.outputs.append(Path(out).name)


@app.post("/api/yt/makerecap")
async def api_yt_makerecap(req: Request):
    b = await req.json()
    src = b.get("source") or {}
    if src.get("kind") == "history" and str(src.get("id") or "").isdigit():
        job = _submit(Job("cricket", "recap_cc", f"Highlights video: {str(b.get('title') or 'match from history')[:80]}", [],
                          {"source": {"kind": "history", "id": str(src["id"])}, "title": b.get("title") or ""}))
        return {"job": job.id}
    if src.get("kind") == "story" and src.get("team") and src.get("event"):
        s = {"kind": "story", "team": str(src["team"]), "event": str(src["event"]), "season": str(src.get("season") or "")}
        job = _submit(Job("cricket", "recap_cc", f"Story video: {s['team']} at the {s['event']} {s['season']}", [], {"source": s}))
        return {"job": job.id}
    url = str(b.get("url") or "").strip()
    if not re.search(r"cricbuzz\.com/[\w-]+/\d{4,}", url):
        raise HTTPException(400, "Pick a match first.")
    scope = "day" if b.get("scope") == "day" else "match"
    label = str(b.get("title") or "match")
    job = _submit(Job("cricket", "recap_cc", f"Highlights video: {label}{' (latest day)' if scope == 'day' else ''}", [],
                      {"url": url, "scope": scope, "title": label}))
    return {"job": job.id}


@app.get("/api/history")
def api_history():
    from . import cricsheet
    return cricsheet.status()


@app.post("/api/history/sync")
def api_history_sync():
    from . import cricsheet
    cricsheet.sync_async()
    return cricsheet.status()


@app.get("/api/history/search")
def api_history_search(q: str = ""):
    from . import cricsheet
    if not cricsheet.status()["ready"]:
        raise HTTPException(409, "Download the history data first.")
    return {"matches": cricsheet.search(q)}


@app.get("/api/history/stories")
def api_history_stories(team: str = ""):
    from . import cricsheet
    if not cricsheet.status()["ready"]:
        raise HTTPException(409, "Download the history data first.")
    if not team:
        return {"teams": cricsheet.teams()[:60]}
    try:
        return {"stories": cricsheet.stories(team)}
    except SystemExit as e:
        raise HTTPException(404, str(e)) from e


@app.get("/api/cricket/catalog")
def api_cricket_catalog():
    """The ready Short templates."""
    from .catalog_shorts import COLLECTIONS, LOOKS, TEMPLATES, music_for
    return {"templates": [{"id": k, "name": v[0], "what": v[1], "eg": v[2], "music": music_for(k), "looks": LOOKS.get(k, {}), "collections": COLLECTIONS.get(k, [])} for k, v in TEMPLATES.items()]}


@app.get("/api/cricket/catalog/music/{track}")
def api_cricket_catalog_music(track: str):
    """Listen to a template's music before picking it."""
    from .catalog_shorts import HERE, MUSIC
    if track not in [m[0] for m in MUSIC]:
        raise HTTPException(404)
    return FileResponse(HERE / "music" / f"{track}.mp3")


@app.post("/api/cricket/catalog")
async def api_cricket_catalog_make(req: Request):
    """{tpl, topic} -> a job that finds the facts, fills the template and renders the Short."""
    from .catalog_shorts import COLLECTIONS, LOOKS, TEMPLATES, music_for
    b = await req.json()
    tpl, topic = str(b.get("tpl") or ""), " ".join(str(b.get("topic") or "").split())[:200]
    if tpl not in TEMPLATES:
        raise HTTPException(400, "Pick a template first.")
    if len(topic) < 4:
        raise HTTPException(400, "Type a topic first.")
    music = str(b.get("music") or "")
    if music and music not in music_for(tpl):
        raise HTTPException(400, "Pick the music again.")
    look = str(b.get("look") or "")
    if look and look not in ["auto", *LOOKS.get(tpl, {}), *("auto-" + c["id"] for c in COLLECTIONS.get(tpl, []))]:
        raise HTTPException(400, "Pick the look again.")
    return {"job": _submit(Job("cricket", "template_short", f"{TEMPLATES[tpl][0]}: {topic}", [], {"tpl": tpl, "topic": topic, "music": music, "look": look})).id}


@app.post("/api/cricket/builder")
async def api_cricket_builder(req: Request):
    """Build a Short: {act: load, url, length} -> match, suggested parts, template gallery; {act: render, url, parts}."""
    import asyncio
    from . import cricket_builder as cb
    b = await req.json()
    url = str(b.get("url") or "").strip()
    if not re.search(r"cricbuzz\.com/[\w-]+/\d{4,}", url):
        raise HTTPException(400, "Pick a match first.")
    cfg = load_config(projects.resolve("cricket"))
    cache = Path(cfg["_root"]) / cfg["paths"]["output"] / ".builder"
    try:
        d = await asyncio.to_thread(cb.load_cached, url, cache)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, f"Couldn't build from this match: {e}") from e
    if b.get("act") == "render":
        parts = [{"tpl": str(p.get("tpl")), "v": str(p.get("v") or ""), "secs": float(p.get("secs") or 3),
                  "head": str(p.get("head") or "")[:60]} for p in (b.get("parts") or []) if p.get("tpl") in cb.TEMPLATES][:40]
        if not parts:
            raise HTTPException(400, "Add at least one part.")
        look = b.get("look") if b.get("look") in ("navy", "paper", "neon") else "navy"
        T = d["teams"]
        job = _submit(Job("cricket", "built_short", f"Built Short: {T[d['totals']['1']['bat']]['name']} vs {T[d['totals']['2']['bat']]['name']}", [],
                          {"url": url, "parts": parts, "look": look, "music": bool(b.get("music", True))}))
        return {"job": job.id}
    length = int(b.get("length") or 60) if int(b.get("length") or 60) in cb.LENGTHS else 60
    T = d["teams"]
    return {"match": {"title": f"{T[d['totals']['1']['bat']]['name']} vs {T[d['totals']['2']['bat']]['name']}", "desc": d["desc"],
                      "result": (f"{T[d['winner']]['name']} won by {d['margin']}" if d["winner"] else "Tie")},
            "parts": cb.suggest(d, length),
            "templates": [{"id": k, "name": v[0], "secs": v[1], "what": v[2], "choices": cb.choices(d, k)} for k, v in cb.TEMPLATES.items()],
            "title": cb.texts(d)["title"]}


@app.post("/api/yt/makeshorts")
async def api_yt_makeshorts(req: Request):
    b = await req.json()
    from .cricket_shorts import FORMATS, LOOKS
    src = b.get("source") or {}
    if src.get("kind") == "history" and str(src.get("id") or "").isdigit():
        formats = [f for f in (b.get("formats") or []) if f in ("highlights", "knocks", "spells", "moments")]
        if not formats:
            raise HTTPException(400, "Pick at least one: Highlights, Top knocks, Top spells or Top moments.")
        look = b.get("look") if b.get("look") in LOOKS else "navy"
        job = _submit(Job("cricket", "match_shorts", f"Shorts & Reels: {str(b.get('title') or 'match from history')[:80]}", [],
                          {"source": {"kind": "history", "id": str(src["id"])}, "formats": formats, "look": look,
                           "voice": "george" if b.get("voice") == "george" else "neerja"}))
        return {"job": job.id}
    url = str(b.get("url") or "").strip()
    if not re.search(r"cricbuzz\.com/[\w-]+/\d{4,}", url):
        raise HTTPException(400, "Pick a match first.")
    scope = "day" if b.get("scope") == "day" else "match"
    label = str(b.get("title") or "match")
    formats = [f for f in (b.get("formats") or ["replays"]) if f in ("replays", "highlights") or f in FORMATS]
    if not formats:
        raise HTTPException(400, "Pick at least one format.")
    look = b.get("look") if b.get("look") in LOOKS else "navy"
    job = _submit(Job("cricket", "match_shorts", f"Shorts & Reels: {label}{' (latest day)' if scope == 'day' else ''}", [],
                      {"url": url, "scope": scope, "title": label, "count": 3, "formats": formats, "look": look,
                       "voice": "george" if b.get("voice") == "george" else "neerja"}))
    return {"job": job.id}


def _recap_meta(out: Path) -> list[dict]:
    """Videos in a cricket recap folder with the writer's titles / description / tags, ready for review."""
    items = []
    meta = out / "youtube" / "metadata.txt"
    if meta.exists():
        txt = meta.read_text(encoding="utf-8")
        sec = {m.group(1): m.group(2).strip() for m in re.finditer(r"^(TITLE OPTIONS|DESCRIPTION|TAGS)\n(.*?)(?=\n[A-Z ]{4,}\n|\Z)", txt, re.S | re.M)}
        titles = [l[2:].strip() for l in sec.get("TITLE OPTIONS", "").splitlines() if l.startswith("- ")]
        for v in sorted((out / "youtube").glob("*.mp4")):
            items.append({"kind": "recap", "file": f"youtube/{v.name}", "titles": titles or [v.stem],
                          "description": sec.get("DESCRIPTION", ""), "tags": sec.get("TAGS", ""),
                          "thumb": "thumbnail.jpg" if (out / "thumbnail.jpg").exists() else None})
    post = out / "shorts" / "posting.txt"
    reels = {}
    rf = out / "shorts" / "reels.txt"
    if rf.exists():                                     # each block starts with the video's file name
        cur = None
        for line in rf.read_text(encoding="utf-8").splitlines():
            if line.strip().endswith(".mp4"):
                cur = line.strip(); reels[cur] = ""
            elif cur:
                reels[cur] += line + "\n"
        reels = {k: v.strip() for k, v in reels.items()}
    blocks = {}
    if post.exists():
        cur = None
        for line in post.read_text(encoding="utf-8").splitlines():
            if line.strip().endswith(".mp4"):
                cur = line.strip(); blocks[cur] = []
            elif cur is not None:
                blocks[cur].append(line)
    for v in sorted((out / "shorts").glob("*.mp4")) if (out / "shorts").exists() else []:
        lines = blocks.get(v.name, [])
        title = next((l[6:].strip() for l in lines if l.startswith("TITLE:")), v.stem)
        body = "\n".join(l for l in lines if not l.startswith("TITLE:")).strip()
        tags = " ".join(re.findall(r"#\w+", body))
        if "#shorts" not in body.lower():
            body += "\n#shorts"
        items.append({"kind": "short", "file": f"shorts/{v.name}", "titles": [title], "description": body,
                      "tags": tags.replace("#", "").replace(" ", ", "), "thumb": None, "reel": reels.get(v.name)})
    return items


@app.get("/api/yt/recaps")
def api_yt_recaps(folder: str = ""):
    """Ready to publish: every cricket match folder with a finished video (highlights, Shorts, Reels), newest
    first, with titles / description / tags and upload state. Work in progress lives in Jobs, not here."""
    from . import youtube_live as yt
    root, cfg = _project("cricket")
    output = root / cfg["paths"]["output"]
    folders = [d for d in output.iterdir() if d.is_dir() and d.name not in ("experiments", ".work")
               and (any(d.glob("youtube/*.mp4")) or any(d.glob("shorts/*.mp4")))
               and (not folder or d.name == folder)] if output.exists() else []
    out = []
    for o in sorted(folders, key=lambda d: max(f.stat().st_mtime for f in [*d.glob("youtube/*.mp4"), *d.glob("shorts/*.mp4")]),
                    reverse=True)[:8]:
        done = json.loads((o / "uploaded.json").read_text(encoding="utf-8")) if (o / "uploaded.json").exists() else {}
        vids = _recap_meta(o)
        for v in vids:
            v["uploaded"] = done.get(Path(v["file"]).name)
            v["upload"] = yt.upload_state(f"{o.name}/{v['file']}")
        title = o.name
        if (o / "match.json").exists():
            try:
                title = json.loads((o / "match.json").read_text(encoding="utf-8")).get("title") or o.name
            except ValueError:
                pass
        out.append({"folder": o.name, "title": title, "status": "", "at": None, "job": None, "videos": vids})
    return {"recaps": out}


@app.post("/api/yt/upload")
async def api_yt_upload(req: Request):
    from . import youtube_live as yt
    import datetime as _dt
    b = await req.json()
    root, cfg = _project("cricket")
    o = (root / cfg["paths"]["output"] / str(b.get("folder") or "")).resolve()
    f = (o / str(b.get("file") or "")).resolve()
    if not str(f).startswith(str((root / cfg["paths"]["output"]).resolve())) or not f.exists() or f.suffix != ".mp4":
        raise HTTPException(404, "That video isn't there any more.")
    when = None
    if b.get("publish_at"):
        try:
            when = _dt.datetime.fromisoformat(str(b["publish_at"]).replace("Z", "+00:00"))
        except ValueError as e:
            raise HTTPException(400, "Pick a valid time.") from e
    if not yt.status().get("connected"):
        raise HTTPException(409, "YouTube isn't connected. Click Connect YouTube first.")
    thumb = o / "thumbnail.jpg" if b.get("kind") == "recap" and (o / "thumbnail.jpg").exists() else None
    tags = [t for t in re.split(r"\s*,\s*", str(b.get("tags") or "")) if t]
    yt.upload_async(f"{o.name}/{b['file']}", f, str(b.get("title") or f.stem), str(b.get("description") or ""), tags,
                    str(b.get("privacy") or "public"), when, thumb, o / "uploaded.json")
    return {"started": True}


@app.post("/api/yt/client")
async def api_yt_client(file: UploadFile = File(...)):
    from . import youtube_live as yt
    try:
        data = json.loads((await file.read()).decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "That isn't the JSON file Google gave you.") from e
    if not isinstance(data, dict) or not ({"installed", "web"} & set(data)):
        raise HTTPException(400, "Wrong file: download the OAuth client of type 'Desktop app' (client_secret_….json).")
    yt.DIR.mkdir(exist_ok=True)
    os.chmod(yt.DIR, 0o700)
    yt.CLIENT.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(yt.CLIENT, 0o600)
    return api_yt()


@app.post("/api/yt/{act}")
async def api_yt_do(act: str, req: Request):
    from . import youtube_live as yt
    import datetime as _dt
    ctype = req.headers.get("content-type", "")
    if act == "schedule":
        form = await req.form()
        thumb = None
        up = form.get("thumbnail")
        if up is not None and getattr(up, "filename", ""):
            thumb = yt.DIR / ("thumb" + (Path(up.filename).suffix.lower() or ".jpg"))
            yt.DIR.mkdir(exist_ok=True)
            thumb.write_bytes(await up.read())
        auto = None
        if thumb is None and str(form.get("auto_thumb") or "").strip():
            auto = _yt_thumb(str(form.get("auto_thumb")), str(form.get("thumb_design") or "A"))
        try:
            start = _dt.datetime.fromisoformat(str(form.get("start") or ""))
        except ValueError as e:
            raise HTTPException(400, "Pick a start date and time.") from e
        if start.tzinfo is None:
            start = start.astimezone()               # the Mac's own time zone
        tags = [t for t in re.split(r"\s*,\s*", str(form.get("tags") or "")) if t]
        out = _yt_call(yt.schedule, str(form.get("title") or ""), str(form.get("description") or ""), tags, start,
                       str(form.get("privacy") or "public"), thumb or auto)
        if str(form.get("auto_thumb") or form.get("match_url") or "").strip():
            yt.remember_match(out["id"], url=str(form.get("auto_thumb") or form.get("match_url")).strip())
        if thumb:
            thumb.unlink(missing_ok=True)
        return out
    if act == "setthumb":
        form = await req.form()
        vid = str(form.get("id") or "")
        if not vid:
            raise HTTPException(400, "Pick a broadcast.")
        up = form.get("thumbnail")
        if up is not None and getattr(up, "filename", ""):
            f = yt.DIR / ("thumb-set" + (Path(up.filename).suffix.lower() or ".jpg"))
            yt.DIR.mkdir(exist_ok=True)
            f.write_bytes(await up.read())
            try:
                return _yt_call(yt.set_thumb, vid, f)
            finally:
                f.unlink(missing_ok=True)
        return _yt_call(yt.set_thumb, vid, _bc_thumb(vid, _design(form.get("design"))))
    body = (await req.json()) if "json" in ctype else {}
    if act == "connect":
        _yt_call(yt.connect_async)
        return api_yt()
    if act == "disconnect":
        yt.disconnect()
        return api_yt()
    if act == "link":
        return _yt_call(yt.link_obs)
    if act == "matches":
        from .live import cricbuzz
        try:
            ms = cricbuzz.matches(recent=bool(body.get("recent")))
            if body.get("recent"):
                # only the last day: live matches, and finished ones that ended (or, without an end date, started)
                # in the last 24 hours. A Test's end date is its last day, so a Test finished today stays in.
                import time as _t
                cut = _t.time() - 24 * 3600
                ms = [m for m in ms if not re.search(r"complete|abandon", m["state"], re.I)
                      or min(m.get("end") or m.get("start") or 0, _t.time()) >= cut]
            return {"matches": ms[:40]}
        except Exception as e:  # noqa: BLE001
            raise HTTPException(503, f"Couldn't read Cricbuzz's match list: {e}") from e
    if act == "suggest":
        from .live import cricbuzz
        url = str(body.get("url") or "").strip()
        if not re.search(r"cricbuzz\.com/[\w-]+/\d{4,}", url):
            raise HTTPException(400, "Paste the match's Cricbuzz link first.")
        try:
            out = yt.text_for(cricbuzz.fetch(url))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(503, f"Couldn't read the match from Cricbuzz: {e}") from e
        if not out:
            raise HTTPException(404, "Cricbuzz didn't give the teams for this match yet.")
        return out
    if act in ("nowtext", "golive") and not body.get("id"):
        # nothing scheduled: make the broadcast for the match on the stream right now (after the user confirmed)
        info = _board_info()
        st = info.pop("_st")
        text = yt.text_for({"info": info, "match_title": st.get("title"), "status": st.get("status")})
        if not text:
            raise HTTPException(409, "The scoreboard doesn't have the teams yet. Wait a few seconds and try again.")
        if act == "nowtext":
            return {"title": text["titles"][0]}
        thumb = None                                   # "none": YouTube picks a frame from the stream
        if str(body.get("thumb") or "none").lower() != "none":
            try:
                thumb = _now_thumb(info, _design(body.get("thumb")))
            except Exception:  # noqa: BLE001
                thumb = None
        made = _yt_call(yt.schedule, text["titles"][0], text["description"], text["tags"], _dt.datetime.now(_dt.timezone.utc),
                        str(body.get("privacy") or "public"), thumb)
        yt.remember_match(made["id"], info=info)
        return _yt_call(yt.go_live, made["id"], bool(body.get("instagram")))
    if act == "golive":
        return _yt_call(yt.go_live, body.get("id"), bool(body.get("instagram")))
    if act == "end":
        return _yt_call(yt.end, body.get("id"))
    if act == "delete":
        _yt_call(yt.delete, str(body.get("id") or ""))
        return api_yt()
    raise HTTPException(400, "unknown action")


@app.post("/api/live/control")
async def api_live_control(req: "Request"):
    import requests
    body = {k: v for k, v in (await req.json()).items() if k in ("mode", "message", "muted", "layout")}
    try:
        r = requests.post(f"http://127.0.0.1:{LIVE_PORT}/api/control", json=body, timeout=3)
        r.raise_for_status()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, f"The stream isn't answering: {e}") from e
    st = r.json()
    return {"mode": st.get("mode"), "message": st.get("message") or "", "muted": bool(st.get("muted")),
            "layout": st.get("layout") or ""}


@app.post("/api/live/stop")
def api_live_stop():
    old = _LIVE.pop("proc", None)
    if old and old.poll() is None:
        old.terminate()
        try:
            old.wait(timeout=10)
        except subprocess.TimeoutExpired:
            old.kill()
    # also stop a stream started from the terminal, so the port is free
    subprocess.run(["pkill", "-f", "videolab(\\.cli)? -p cricket live"], capture_output=True)
    for _ in range(20):
        if subprocess.run(["pgrep", "-f", "videolab(\\.cli)? -p cricket live"], capture_output=True).returncode != 0:
            break
        time.sleep(.25)
    else:
        # a stuck one ignores the polite stop (seen 2026-12-01: three old ones kept running for a day, using the
        # Gemini allowance and the upload): force it closed
        subprocess.run(["pkill", "-9", "-f", "videolab(\\.cli)? -p cricket live"], capture_output=True)
        time.sleep(.5)
    return {"running": False}


@app.get("/studio", response_class=HTMLResponse)
def studio_page():
    return HTMLResponse((STATIC / "studio.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-store, max-age=0"})


@app.get("/ui/{path:path}")
def ui_static(path: str):
    f = (STATIC / path).resolve()
    if not str(f).startswith(str(STATIC.resolve())) or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-cache"})


@app.get("/api/tech/videos")
def api_tech_videos():
    out = []
    for name in projects.list_projects():
        try:
            root, cfg = _project(name)
        except Exception:
            continue
        if _kind(cfg) != "tech":
            continue
        inbox = root / cfg["paths"]["inbox"]
        for d in sorted(inbox.iterdir() if inbox.is_dir() else [], key=lambda p: -p.stat().st_mtime):
            if not d.is_dir() or d.name.startswith((".", "_")) or d.name == "uploads":
                continue
            title = d.name
            try:
                title = json.loads((d / "plan.json").read_text()).get("title") or d.name
            except Exception:
                pass
            out.append({"project": name, "video": d.name, "title": title,
                        "voice": any(f.suffix.lower() in AUDIO_EXT for f in d.iterdir())})
    return out


@app.get("/api/tech/video")
def api_tech_video(project: str, video: str):
    try:
        return _tech_props(project, video)
    except SystemExit as e:
        raise HTTPException(400, str(e))


@app.post("/api/tech/video")
def api_tech_save(body: dict):
    from . import tech

    project, video = body.get("project", ""), body.get("video", "")
    _, cfg, folder = _tech_folder(project, video)
    try:
        plan = tech.TechPlan.model_validate(body.get("plan") or {})
    except Exception as e:
        raise HTTPException(400, f"Can't save: {e}")
    (folder / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    (folder / "script.md").write_text(tech.script_markdown(plan), encoding="utf-8")
    try:
        return _tech_props(project, video)
    except SystemExit as e:
        raise HTTPException(400, str(e))


@app.post("/api/tech/new")
def api_tech_new(body: dict):
    from . import tech
    from .story import slug

    project, title = body.get("project", ""), (body.get("title") or "").strip()
    root, cfg = _project(project)
    if not title:
        raise HTTPException(400, "Give the video a title.")
    folder = root / cfg["paths"]["inbox"] / slug(title, 50)
    if folder.exists() and (folder / "plan.json").exists():
        raise HTTPException(400, f"A video called {folder.name} already exists.")
    folder.mkdir(parents=True, exist_ok=True)
    plan = tech.blank_plan(title)
    plan.language = body.get("language") if body.get("language") in ("english", "hinglish") else None
    (folder / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    return {"project": project, "video": folder.name}


# ---- files inside a tech video folder (screen videos the user uploads) for the Studio preview
@app.post("/api/tech/screen")
async def api_tech_screen(project: str = Form(...), video: str = Form(...), file: UploadFile = File(...)):
    """a screen video (Filmora export) for a "screen" part: saved as <video folder>/screen/<name>-<time>.<ext>"""
    _, _, folder = _tech_folder(project, video)
    stem = re.sub(r"[^a-z0-9]+", "-", Path(file.filename or "screen").stem.lower()).strip("-")[:40] or "screen"
    ext = (Path(file.filename or "").suffix.lower() or ".mp4")[:6]
    dst = folder / "screen" / f"{stem}-{time.strftime('%H%M%S')}{ext}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("wb") as out:
        while chunk := await file.read(1 << 20):
            out.write(chunk)
    return {"file": f"screen/{dst.name}"}


@app.get("/api/tech/file/{project}/{video}/{path:path}")
def api_tech_file(project: str, video: str, path: str):
    """files inside a tech video's inbox folder (screen recordings) for the Studio"""
    _, _, folder = _tech_folder(project, video)
    f = (folder / path).resolve()
    if not str(f).startswith(str(folder.resolve())) or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f)


@app.post("/api/tech/voice")
def api_tech_voice(project: str = Form(...), video: str = Form(...), file: UploadFile = File(...)):
    _, cfg, folder = _tech_folder(project, video)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in AUDIO_EXT:
        raise HTTPException(400, "Upload an audio file (.m4a / .mp3 / .wav).")
    for f in folder.iterdir():  # one recording per video
        if f.suffix.lower() in AUDIO_EXT:
            f.unlink()
    file.filename = f"voice{ext}"
    _save(file, folder)
    return _tech_props(project, video)


@app.get("/api/tech/pub/{project}/{video}/{path:path}")
def api_tech_pub(project: str, video: str, path: str):
    root, cfg = _project(project)
    base = (root / cfg["paths"]["output"] / Path(video).name / ".work" / "public").resolve()
    f = (base / path).resolve()
    if not str(f).startswith(str(base)) or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f)


def _highlights_watcher() -> None:
    """When a streamed match ends, or a Test day closes (the live engine writes inbox/<match>/match_over.json or
    day_over-<date>.json), queue a highlights job once: clips of the big moments cut from OBS's recording of the
    stream. The videos then wait on the Go live page for review; nothing is uploaded automatically."""
    while True:
        time.sleep(30)
        try:
            if "cricket" not in projects.list_projects():
                continue
            root, cfg = _project("cricket")
            inbox = root / cfg["paths"]["inbox"]
            for mk in sorted(list(inbox.glob("*/match_over.json")) + list(inbox.glob("*/day_over-*.json"))):
                flag = mk.with_suffix(".queued")
                if flag.exists() or time.time() - mk.stat().st_mtime < 90:   # let the last moment finish recording
                    continue
                flag.write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
                # off unless config.yaml says cricket.auto_highlights: true (user, 2026-12-03: videos from the stream are
                # not a priority). The flag is still written, so turning it on later doesn't queue every old match.
                if not (cfg.get("cricket") or {}).get("auto_highlights", False):
                    continue
                meta = json.loads(mk.read_text(encoding="utf-8"))
                label = meta.get("label") or ("" if mk.name == "match_over.json" else mk.stem.replace("day_over-", ""))
                _submit(Job("cricket", "highlights", f"Highlights: {meta.get('title') or mk.parent.name} {label}".strip(),
                            [mk], {}))
                print(f"highlights queued for {mk.parent.name}/{mk.name}")
        except Exception as e:  # noqa: BLE001
            print(f"highlights watcher: {e}")


def serve(port: int = 8000, open_browser: bool = True) -> None:
    import uvicorn

    global _worker
    sys.stdout = _Tee(sys.stdout)
    _worker = threading.Thread(target=_loop, daemon=True, name="videolab-worker")
    _worker.start()
    _restore_waiting()
    threading.Thread(target=_waiter, daemon=True, name="videolab-waiter").start()
    threading.Thread(target=_highlights_watcher, daemon=True, name="videolab-highlights").start()
    url = f"http://127.0.0.1:{port}"
    print(f"VideoLab UI → {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1.0, lambda: subprocess.run(["open", url], check=False)).start()
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")  # gate: _only_mac_and_tailscale
