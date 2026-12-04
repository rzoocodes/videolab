"""Live cricket stream server: the 1920x1080 stream page (for OBS), a server-sent event feed, voice clips and a
small control page. Run with `videolab -p cricket live <cricbuzz url>` (or --demo)."""
from __future__ import annotations

import asyncio
import json
import threading
import webbrowser
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse

STATIC = Path(__file__).resolve().parent / "static"
SFX = Path(__file__).resolve().parent.parent / "remotion" / "assets" / "sfx"


def serve(cfg: dict, url: str | None, *, demo: bool = False, port: int = 8020, interval: float | None = None,
          voice: bool = True, open_browser: bool = True) -> None:
    import functools
    import uvicorn

    from . import hindi
    from .engine import Engine, edge_voice, kokoro_voice

    root = Path(cfg["_root"])
    audio = root / "live" / "audio"
    _start_cleanup(audio, minutes=float(cfg.get("cricket", {}).get("live_audio_keep_minutes", 30)))
    names = hindi.Names(root / "names_hi.json")
    if demo:
        from .demo import Demo
        source, interval = Demo(), interval or 15  # about a ball every 15 s; real matches are slower
    else:
        if not url:
            raise SystemExit("Give a Cricbuzz live score URL, or --demo")
        import re as _re
        m = _re.search(r"cricbuzz\.com/[\w-]+/(\d{4,})", url)   # scorecard, commentary, match page...: same match id
        if not m:
            raise SystemExit("That doesn't look like a Cricbuzz match link (cricbuzz.com/live-cricket-scores/<id>/...)")
        if "/live-cricket-scores/" not in url:
            url = f"https://www.cricbuzz.com/live-cricket-scores/{m.group(1)}"
        from .sources import Combined
        source = Combined(url, log=functools.partial(print, flush=True))
        interval = interval or 2  # both sources polled together; the newer ball wins (each fetch takes ~0.2 s)
    log = functools.partial(print, flush=True)
    import faulthandler, signal, sys
    faulthandler.register(signal.SIGUSR1, file=sys.stderr, all_threads=True)  # `kill -USR1 <pid>` prints every thread's stack
    c = cfg.get("cricket", {})
    speaker = None
    if voice:
        cast = [str(n).lower() for n in (c.get("live_commentators") or [])]
        if c.get("live_voice") == "kokoro":
            speaker = kokoro_voice(cfg, audio)
        elif len(cast) > 1:  # two-person commentary box: first = lead, last = expert
            speaker = {n: edge_voice(cfg, audio, n) for n in cast}
        else:
            speaker = edge_voice(cfg, audio, cast[0] if cast else None)
    from . import writer as w
    # commentary writers, best first: Claude (if the key has credits), Gemini free tier, the local model
    from videolab import llm
    writers = []
    if c.get("live_writer", "auto") in ("auto", "claude") and w.available():
        writers.append(w.Writer(cfg, log=log))
    free = llm.available()
    if free:
        writers.append(w.FreeWriter(free, log=log))
    if not writers:
        log("  No AI writer available (no Claude credits, Gemini key or local model): using the built-in lines")
    writer = writers[0] if len(writers) == 1 else w.ChainWriter(writers) if writers else None
    engine = Engine(source, names, voice=speaker, interval=interval, chatter=c.get("live_chatter", 3),
                    writer=writer, log=log)
    engine.langs = {str(k).lower(): str(v).lower() for k, v in (c.get("live_languages") or {}).items()}
    if not demo:
        engine.record_root = root / cfg["paths"]["inbox"]   # match record for the after-match recap
    handle = cfg["channel"].get("handle") or ""

    app = FastAPI()
    loop: asyncio.AbstractEventLoop | None = None

    @app.on_event("startup")
    async def _start() -> None:
        nonlocal loop
        loop = asyncio.get_running_loop()
        threading.Thread(target=engine.run, daemon=True).start()
        if url and not demo:                             # switched match while live: the YouTube title follows
            def retitle() -> None:
                import time
                time.sleep(15)
                try:
                    from .. import youtube_live
                    t = youtube_live.follow_match(url)
                    if t:
                        print("YouTube title changed to:", t, flush=True)
                except Exception as e:  # noqa: BLE001 - the stream matters more than its title
                    print("YouTube title not changed:", type(e).__name__, flush=True)
            threading.Thread(target=retitle, daemon=True, name="yt-title").start()

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return (STATIC / "live.html").read_text(encoding="utf-8").replace("__HANDLE__", handle)

    @app.get("/field", response_class=HTMLResponse)
    def field():  # the 3D ground on its own, embedded in the stream page
        return (STATIC / "field.html").read_text(encoding="utf-8").replace("__HANDLE__", handle)

    @app.get("/control", response_class=HTMLResponse)
    def control_page() -> str:
        return (STATIC / "control.html").read_text(encoding="utf-8")

    @app.get("/static/{name}")
    def static(name: str):
        f = (STATIC / name).resolve()
        if f.parent != STATIC or not f.exists():
            raise HTTPException(404)
        return FileResponse(f)

    @app.get("/crowd")
    def crowd():
        # your own stadium ambience: put crowd.mp3 (or .wav) in the project folder; otherwise a built-in murmur
        for f in (root / "crowd.mp3", root / "crowd.wav", STATIC / "crowd.mp3"):
            if f.exists():
                return FileResponse(f)
        raise HTTPException(404)

    @app.get("/audio/{name}")
    def clip(name: str):
        f = (audio / name).resolve()
        if f.parent != audio.resolve() or not f.exists():
            raise HTTPException(404)
        return FileResponse(f, media_type="audio/wav")

    @app.get("/sfx/{name}")
    def sfx(name: str):
        f = (SFX / name).resolve()
        if f.parent != SFX or not f.exists():
            raise HTTPException(404)
        return FileResponse(f, media_type="audio/wav")

    @app.get("/api/state")
    def state() -> dict:
        return engine.state

    @app.post("/api/control")
    async def control(req: Request) -> dict:
        body = await req.json()
        return engine.control(mode=body.get("mode"), message=body.get("message"), muted=body.get("muted"),
                              layout=body.get("layout"))

    @app.get("/api/events")
    async def events(req: Request):
        q: asyncio.Queue = asyncio.Queue(maxsize=200)

        def push(msg: dict) -> None:
            if loop:
                loop.call_soon_threadsafe(lambda: q.full() or q.put_nowait(msg))

        unsubscribe = engine.subscribe(push)

        async def gen():
            try:
                yield f"data: {json.dumps({'type': 'state', 'state': engine.state}, ensure_ascii=False)}\n\n"
                while not await req.is_disconnected():
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=15)
                        yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                unsubscribe()

        return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    base = f"http://127.0.0.1:{port}"
    print(f"stream page  {base}/        (OBS: Browser source, 1920x1080, tick 'Control audio via OBS')")
    print(f"control      {base}/control (break screen, message, mute)")
    print(f"source       {'demo match' if demo else url}, every {interval:.0f}s · voice {'off' if not voice else ' + '.join(speaker) if isinstance(speaker, dict) else c.get('live_voice') or 'edge'} · lines by {(writer.model if not isinstance(writer, w.Writer) else 'Claude ' + writer.model) if writer else 'built-in templates'}")
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(f"{base}/control")).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def _start_cleanup(folder, minutes: float = 30, every: float = 300) -> None:
    """Delete voice clips not used for `minutes` (checked every 5 minutes), so live/audio doesn't grow all match."""
    import threading
    import time

    def sweep() -> None:
        while True:
            cutoff = time.time() - minutes * 60
            gone = 0
            for f in list(folder.glob("*.wav")) + list(folder.glob("*.mp3")):
                try:
                    if f.stat().st_mtime < cutoff:
                        f.unlink()
                        gone += 1
                except OSError:
                    pass
            if gone:
                print(f"  cleaned up {gone} old voice clips")
            time.sleep(every)

    threading.Thread(target=sweep, daemon=True, name="audio-cleanup").start()
