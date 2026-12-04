"""Media browser for the VideoLab page (Library → Media): Project media, Global media, Photos Library.

- Project media: what a project already has (inbox recordings, assets, music, finished pictures/clips).
- Global media: videolab/media/, shared by every channel (intros, sound effects, logos, stock clips, music).
- Photos Library: the Mac's Photos, served by VideoLab.app (PhotoKit) on 127.0.0.1:8101 with a token;
  this module proxies it so the page only talks to its own server.
Importing copies files into a project (inbox/uploads = Recording, assets/ = Asset, music/ = Music).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from . import projects
from .config import load_config

ROOT = projects.ROOT
GLOBAL = ROOT / "media"
CACHE = ROOT / ".cache" / "posters"
PHOTOS = "http://127.0.0.1:8101"
TOKEN = Path.home() / "Library" / "Application Support" / "VideoLab" / "photos.token"

VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".insv", ".lrv"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif"}
AUDIO = {".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".aiff", ".aif", ".caf"}
DEST = {"recording": "inbox/uploads", "asset": "assets", "music": "music"}

router = APIRouter()


def kind_of(p: Path) -> str | None:
    e = p.suffix.lower()
    return "video" if e in VIDEO else "image" if e in IMAGE else "audio" if e in AUDIO else None


def _project_root(name: str) -> tuple[Path, dict]:
    if name not in projects.list_projects():
        raise HTTPException(404, f"no project {name}")
    return projects.PROJECTS / name, load_config(projects.PROJECTS / name / "config.yaml")


def _inside(base: Path, p: Path) -> bool:
    try:
        p.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


_DUR: dict = {}


def _duration(p: Path, st) -> float | None:
    key = (str(p), st.st_size, st.st_mtime)
    if key not in _DUR:
        try:
            from .ff import probe
            _DUR[key] = round(probe(p).duration, 1) or None
        except Exception:
            _DUR[key] = None
    return _DUR[key]


def _item(p: Path, base: Path, group: str, url: str) -> dict:
    st = p.stat()
    k = kind_of(p)
    return {"id": str(p.relative_to(base)), "name": p.name, "kind": k, "size": st.st_size,
            "mtime": int(st.st_mtime), "group": group, "url": url, "abs": str(p),
            "duration": _duration(p, st) if k in ("video", "audio") and p.suffix.lower() not in (".insv", ".lrv") else None}


def _skip(p: Path, base: Path) -> bool:
    parts = p.relative_to(base).parts
    return any(x.startswith(".") for x in parts) or p.name.endswith(".part") or ".rendering." in p.name


@router.get("/api/media/project/{project}")
def project_media(project: str):
    root, cfg = _project_root(project)
    q = urllib.parse.quote
    groups = [("Recordings", root / cfg["paths"]["inbox"]), ("Assets", root / "assets"), ("Music", root / "music"),
              ("Finished", root / cfg["paths"]["output"])]
    items = []
    for group, d in groups:
        if not d.exists():
            continue
        for p in d.rglob("*"):
            if p.is_file() and kind_of(p) and not _skip(p, d):
                if group == "Finished" and p.suffix.lower() == ".png":
                    continue  # internal renders; finished pictures are .jpg
                it = _item(p, root, group, f"/files/{q(project)}/{q(str(p.relative_to(root)))}")
                sub = p.relative_to(d).parts
                if group == "Finished":
                    it["group"] = f"Finished · {sub[0]}"
                elif len(sub) > 1:
                    it["group"] = f"{group} · {sub[0]}"
                items.append(it)
    items.sort(key=lambda i: -i["mtime"])
    return items


@router.get("/api/media/global")
def global_media():
    GLOBAL.mkdir(exist_ok=True)
    q = urllib.parse.quote
    items = [_item(p, GLOBAL, str(p.parent.relative_to(GLOBAL)) if p.parent != GLOBAL else "Global",
                   f"/media-file/{q(str(p.relative_to(GLOBAL)))}")
             for p in GLOBAL.rglob("*") if p.is_file() and kind_of(p) and not _skip(p, GLOBAL)]
    items.sort(key=lambda i: -i["mtime"])
    return items


@router.get("/media-file/{path:path}")
def global_file(path: str):
    p = GLOBAL / path
    if not p.is_file() or not _inside(GLOBAL, p):
        raise HTTPException(404)
    return FileResponse(p)


def _free_name(dest: Path, name: str) -> Path:
    t = dest / name
    k = 2
    while t.exists():
        t = dest / f"{Path(name).stem} {k}{Path(name).suffix}"
        k += 1
    return t


@router.post("/api/media/global/upload")
def global_upload(files: list[UploadFile] = File(...), folder: str = Form("")):
    dest = GLOBAL / Path(folder.strip("/")) if folder.strip() else GLOBAL
    if not _inside(GLOBAL, dest):
        raise HTTPException(400, "bad folder")
    dest.mkdir(parents=True, exist_ok=True)
    saved = []
    for up in files:
        if not up.filename or not kind_of(Path(up.filename)):
            raise HTTPException(400, f"{up.filename}: not a video, picture or audio file")
        t = _free_name(dest, Path(up.filename).name)
        tmp = t.with_name(t.name + ".part")
        with open(tmp, "wb") as f:
            shutil.copyfileobj(up.file, f, 8 * 1024 * 1024)
        tmp.replace(t)
        saved.append(t.name)
    return {"saved": saved}


def _src_path(source: str, project: str, ident: str) -> Path:
    if source == "global":
        p = GLOBAL / ident
        ok = _inside(GLOBAL, p)
    elif source == "project":
        root, _ = _project_root(project)
        p = root / ident
        ok = _inside(root, p)
    else:
        raise HTTPException(400, f"unknown source {source}")
    if not ok or not p.is_file():
        raise HTTPException(404, f"Not found: {ident}")
    return p


@router.get("/api/media/poster")
def poster(source: str, id: str, project: str = ""):
    """Small JPEG preview for the grid (cached in .cache/posters)."""
    p = _src_path(source, project, id)
    st = p.stat()
    CACHE.mkdir(parents=True, exist_ok=True)
    png = p.suffix.lower() == ".png"  # logos keep their transparency
    out = CACHE / (hashlib.sha1(f"{p}:{st.st_size}:{st.st_mtime}".encode()).hexdigest()[:16] + (".png" if png else ".jpg"))
    if not out.exists():
        k = kind_of(p)
        if k == "video":
            from . import ff
            try:
                dur = ff.probe(p).duration
            except Exception:
                dur = 0
            # ~10% in (recordings start on black/loading screens); "thumbnail" picks a typical frame
            for t in (f"{min(dur * 0.1, 60):.2f}", "0"):
                try:
                    ff.run(["-ss", t, "-i", p, "-map", "0:v:0", "-vf", "thumbnail=40,scale=480:-2", "-frames:v", "1",
                            "-q:v", "4", "-y", out])
                except ff.FFmpegError:
                    continue
                if out.exists():
                    break
        elif k == "image":
            subprocess.run(["/usr/bin/sips", "-s", "format", "png" if png else "jpeg", "-Z", "480", str(p), "--out", str(out)],
                           capture_output=True, timeout=60)
        if not out.exists():
            raise HTTPException(404, "no preview")
    return FileResponse(out, headers={"Cache-Control": "max-age=86400"})


# ------------------------------------------------------------------ Photos Library (via VideoLab.app)

def _photos(path: str, method: str = "GET", timeout: float = 15) -> bytes:
    try:
        token = TOKEN.read_text().strip()
    except OSError:
        raise HTTPException(503, "Photos needs VideoLab.app running (open it from Applications).")
    req = urllib.request.Request(PHOTOS + path, method=method, headers={"X-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:300]
        raise HTTPException(e.code, msg or "Photos error")
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        raise HTTPException(503, "Photos needs VideoLab.app running (open it from Applications).")


@router.get("/api/photos/status")
def photos_status():
    try:
        return json.loads(_photos("/status", timeout=3))
    except HTTPException as e:
        return {"auth": "unavailable", "detail": e.detail}


@router.post("/api/photos/authorize")
def photos_authorize():
    return json.loads(_photos("/authorize", "POST", timeout=120))


@router.get("/api/photos/albums")
def photos_albums():
    return json.loads(_photos("/albums", timeout=30))


@router.get("/api/photos/assets")
def photos_assets(album: str = "", kind: str = "all", offset: int = 0, limit: int = 120):
    qs = urllib.parse.urlencode({"album": album, "kind": kind, "offset": offset, "limit": min(limit, 300)})
    return json.loads(_photos(f"/assets?{qs}", timeout=30))


@router.get("/api/photos/thumb")
def photos_thumb(id: str, size: int = 360):
    data = _photos("/thumb?" + urllib.parse.urlencode({"id": id, "size": size}), timeout=60)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


def _photos_export(ident: str, dest: Path) -> Path:
    """Original file from Photos (downloaded from iCloud if needed) into dest/."""
    dest.mkdir(parents=True, exist_ok=True)
    r = json.loads(_photos("/export?" + urllib.parse.urlencode({"id": ident, "dir": str(dest)}), "POST", timeout=900))
    p = Path(r["path"])
    if not p.is_file() or not _inside(dest, p):
        raise HTTPException(500, "Photos export failed")
    return p


# ------------------------------------------------------------------ import into a project

def _jpeg_if_heic(p: Path) -> Path:
    """HEIC pictures (iPhone) → JPEG so thumbnails/ffmpeg can read them."""
    if p.suffix.lower() != ".heic":
        return p
    out = _free_name(p.parent, p.stem + ".jpg")
    r = subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions", "95", str(p), "--out", str(out)],
                       capture_output=True, timeout=120)
    if r.returncode == 0 and out.exists():
        p.unlink(missing_ok=True)
        return out
    return p


@router.post("/api/media/import")
def import_media(project: str = Form(...), source: str = Form(...), ids: str = Form(...), dest: str = Form("recording")):
    root, cfg = _project_root(project)
    if dest not in DEST:
        raise HTTPException(400, f"unknown destination {dest}")
    target = root / (cfg["paths"]["inbox"] + "/uploads" if dest == "recording" else DEST[dest])
    try:
        idents = [str(x) for x in json.loads(ids)]
    except ValueError:
        raise HTTPException(400, "bad ids")
    if not idents:
        raise HTTPException(400, "Pick something first.")
    done = []
    for ident in idents:
        if source == "photos":
            p = _photos_export(ident, target)
        else:
            src = _src_path(source, project, ident)
            p = _free_name(target, src.name)
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, p)
        p = _jpeg_if_heic(p)
        done.append({"name": p.name, "path": str(p.relative_to(root)), "abs": str(p), "kind": kind_of(p)})
    return {"imported": done, "dest": str(target.relative_to(root))}
