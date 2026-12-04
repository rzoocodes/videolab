"""YouTube live broadcasts for the cricket channel, run from VideoLab.

One-time setup: a Google Cloud OAuth client ("Desktop app") saved as .youtube/client_secret.json, then
"Connect YouTube" signs in once; the token is kept in .youtube/token.json (owner-only). After that VideoLab:

  * schedules broadcasts (title, description, tags, Sports category, thumbnail, start time, ultra-low latency),
  * keeps ONE permanent stream ("VideoLab cricket") whose key is handed straight to OBS once and never shown,
    printed or saved by VideoLab,
  * at go-live binds the chosen broadcast to that stream and starts OBS; YouTube goes live on its own when
    video arrives (auto-start), and ends when OBS stops (auto-stop).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / ".youtube"
CLIENT = DIR / "client_secret.json"
TOKEN = DIR / "token.json"
SCOPES = ["https://www.googleapis.com/auth/youtube"]
STREAM_TITLE = "VideoLab cricket"
SPORTS = "17"

_connecting = {"busy": False, "error": None}

# YouTube gives 10,000 API units a day. The Go live page refreshes often, so answers are kept for a while
# and nothing is asked once the allowance is used up (it resets at midnight Pacific).
_cache = {"status": None, "status_at": 0.0, "list": None, "list_at": 0.0, "channel_id": None}
_quota = {"until": 0.0}
STATUS_TTL = 30 * 60
LIST_TTL = 10 * 60
SAVED = DIR / "last_seen.json"      # last broadcast list, channel and quota state (titles and ids only, no keys)


def _load_saved() -> None:
    try:
        d = json.loads(SAVED.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return
    _cache["list"] = d.get("list")
    _cache["channel_id"] = d.get("channel_id")
    if d.get("channel"):
        _cache["status"] = {"connected": True, "channel": d["channel"]}
    _quota["until"] = float(d.get("quota_until") or 0)


def _store() -> None:
    try:
        DIR.mkdir(exist_ok=True)
        SAVED.write_text(json.dumps({"list": _cache["list"], "channel_id": _cache["channel_id"],
                                     "channel": (_cache["status"] or {}).get("channel"),
                                     "quota_until": _quota["until"]}), encoding="utf-8")
        os.chmod(SAVED, 0o600)
    except Exception:  # noqa: BLE001
        pass


def _quota_reset() -> float:
    """Next midnight Pacific, as a timestamp."""
    from zoneinfo import ZoneInfo
    now = dt.datetime.now(ZoneInfo("America/Los_Angeles"))
    return (now + dt.timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0).timestamp()


def quota_blocked() -> str | None:
    """A message if today's allowance is used up, else None."""
    import time
    if time.time() < _quota["until"]:
        at = dt.datetime.fromtimestamp(_quota["until"]).strftime("%-I:%M %p")
        return f"YouTube's daily API allowance is used up; it resets at {at}."
    return None


def _note(e: Exception) -> None:
    if "quotaExceeded" in str(e):
        _quota["until"] = _quota_reset()
        _store()


def studio_link(vid: str | None = None) -> str:
    """YouTube Studio's Live list, where a broadcast can be deleted by hand (no API allowance needed)."""
    cid = _cache.get("channel_id")
    return f"https://studio.youtube.com/channel/{cid}/videos/live" if cid else "https://studio.youtube.com/"


class NotReady(Exception):
    """Shown to the user as is: what to do next."""


# ---------------------------------------------------------------- sign-in
def _creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    if not TOKEN.exists():
        return None
    c = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not c.valid and c.refresh_token:
        try:
            c.refresh(Request())
        except Exception:  # noqa: BLE001 - revoked or expired: sign in again
            return None
        _save(c)
    return c if c.valid else None


def _save(c) -> None:
    DIR.mkdir(exist_ok=True)
    TOKEN.write_text(c.to_json(), encoding="utf-8")
    os.chmod(TOKEN, 0o600)


def _yt():
    from googleapiclient.discovery import build
    if quota_blocked():
        raise NotReady(quota_blocked())
    c = _creds()
    if not c:
        raise NotReady("YouTube isn't connected. Click Connect YouTube.")
    return build("youtube", "v3", credentials=c, cache_discovery=False)


def connect_async() -> None:
    """Opens Google's sign-in in the browser; the page polls status() until it's done."""
    if not CLIENT.exists():
        raise NotReady("First save the Google OAuth client file as .youtube/client_secret.json (see the setup steps).")
    if _connecting["busy"]:
        return

    def run():
        from google_auth_oauthlib.flow import InstalledAppFlow
        _connecting.update(busy=True, error=None)
        try:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
            c = flow.run_local_server(port=0, open_browser=True, prompt="consent", access_type="offline",
                                      success_message="YouTube is connected to VideoLab. You can close this tab.",
                                      timeout_seconds=300)
            _save(c)
        except Exception as e:  # noqa: BLE001
            _connecting["error"] = f"Sign-in didn't finish: {e}"
        finally:
            _connecting["busy"] = False
    threading.Thread(target=run, daemon=True).start()


def disconnect() -> None:
    TOKEN.unlink(missing_ok=True)
    _cache.update(status=None, list=None, channel_id=None)
    SAVED.unlink(missing_ok=True)


def status() -> dict:
    out = {"client": CLIENT.exists(), "connected": False, "connecting": _connecting["busy"],
           "error": _connecting["error"], "channel": None}
    if not out["client"] or _connecting["busy"]:
        return out
    import time
    if not TOKEN.exists():
        _cache["status"] = None
        return out
    c = _cache["status"]
    if c and (time.time() - _cache["status_at"] < STATUS_TTL or quota_blocked()):
        out.update(c)                       # recent answer, or the allowance is used up: keep showing the channel
        out["error"] = quota_blocked()
        return out
    try:
        r = _yt().channels().list(part="snippet", mine=True).execute()
        items = r.get("items") or []
        out.update(connected=True, channel=items[0]["snippet"]["title"] if items else None)
        if items:
            _cache["channel_id"] = items[0]["id"]
        _cache.update(status={"connected": True, "channel": out["channel"]}, status_at=time.time())
        _store()
    except NotReady as e:
        if quota_blocked() and TOKEN.exists():
            out.update(connected=True, error=str(e))
    except Exception as e:  # noqa: BLE001
        out["error"] = _why(e)
        if quota_blocked() and TOKEN.exists():
            out["connected"] = True         # signed in; only the allowance is gone
    return out


def _why(e: Exception) -> str:
    s = str(e)
    if "liveStreamingNotEnabled" in s:
        return "Live streaming isn't enabled on this channel yet (YouTube Studio → Go live, then wait up to 24 hours)."
    if "quotaExceeded" in s:
        _note(e)
        return quota_blocked() or "YouTube's daily API allowance is used up; it resets at midnight Pacific time."
    m = re.search(r'"message"\s*:\s*"([^"]+)"', s) or re.search(r"returned \"([^\"]+)\"", s)
    return m.group(1) if m else s[:200]


# ---------------------------------------------------------------- the one permanent stream
def _stream(yt) -> dict:
    """VideoLab's reusable stream (made once). Holds the key; callers never see it except obs.set_key."""
    r = yt.liveStreams().list(part="id,snippet,cdn,status", mine=True, maxResults=50).execute()
    for s in r.get("items") or []:
        if s["snippet"]["title"] == STREAM_TITLE:
            return s
    return yt.liveStreams().insert(part="snippet,cdn,contentDetails", body={
        "snippet": {"title": STREAM_TITLE, "description": "Made by VideoLab for the cricket channel."},
        "cdn": {"ingestionType": "rtmp", "resolution": "variable", "frameRate": "variable"},
        "contentDetails": {"isReusable": True}}).execute()


def link_obs() -> dict:
    """Puts VideoLab's permanent stream key into OBS (once; it never changes). Returns OBS's status."""
    from . import obs
    yt = _yt()
    s = _stream(yt)
    ing = s["cdn"]["ingestionInfo"]
    server = ing.get("rtmpsIngestionAddress") or ing["ingestionAddress"]
    obs.set_key(server, ing["streamName"])      # straight into OBS; not logged or stored here
    return {"linked": True}


def ensure_obs(yt=None, s: dict | None = None, log=lambda m: None) -> None:
    """Get OBS ready for VideoLab's broadcast: open it, remove OBS's own YouTube sign-in (it pops up its own
    broadcast window), and make sure it streams with VideoLab's current key."""
    from . import obs
    obs.ensure_open()
    if obs.has_signin():
        log("removing OBS's own YouTube sign-in…")
        obs.remove_signin()
    yt = yt or _yt()
    s = s or _stream(yt)
    ing = s["cdn"]["ingestionInfo"]
    if not obs.key_matches(ing["streamName"]):
        obs.set_key(ing.get("rtmpsIngestionAddress") or ing["ingestionAddress"], ing["streamName"])


def obs_linked() -> bool:
    from . import obs
    try:
        return obs.uses_custom_server()
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- broadcasts
def _iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def schedule(title: str, description: str, tags: list[str], start: dt.datetime, privacy: str = "public",
             thumbnail: Path | None = None) -> dict:
    yt = _yt()
    title = title.strip()[:100]
    if not title:
        raise NotReady("Give the broadcast a title.")
    if start < dt.datetime.now(dt.timezone.utc):
        start = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=1)
    b = yt.liveBroadcasts().insert(part="snippet,status,contentDetails", body={
        "snippet": {"title": title, "description": description[:5000], "scheduledStartTime": _iso(start)},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
        "contentDetails": {"enableAutoStart": True, "enableAutoStop": True, "latencyPreference": "ultraLow",
                           "enableDvr": True, "recordFromStart": True,
                           "monitorStream": {"enableMonitorStream": False}}}).execute()
    vid = b["id"]
    # tags and the Sports category live on the video, not the broadcast
    tag_list, n = [], 0
    for t in tags:
        t = t.strip()
        if t and n + len(t) + 2 <= 480:
            tag_list.append(t); n += len(t) + 2
    yt.videos().update(part="snippet", body={"id": vid, "snippet": {
        "title": title, "description": description[:5000], "categoryId": SPORTS, "tags": tag_list,
        "defaultAudioLanguage": "hi"}}).execute()
    warn = None
    if thumbnail and Path(thumbnail).exists():
        from googleapiclient.http import MediaFileUpload
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail))).execute()
        except Exception as e:  # noqa: BLE001 - custom thumbnails need a verified channel
            warn = "Thumbnail not set: " + _why(e)
    _forget_list()
    return {"id": vid, "url": f"https://youtu.be/{vid}", "warning": warn}


def upcoming(fresh: bool = False) -> list[dict]:
    """Scheduled and live broadcasts. Kept for LIST_TTL (2 units per ask) unless fresh, and shown from the
    last answer while the allowance is used up."""
    import time
    if _cache["list"] is not None and (quota_blocked() or (not fresh and time.time() - _cache["list_at"] < LIST_TTL)):
        return list(_cache["list"])
    try:
        out = _upcoming()
    except Exception as e:  # noqa: BLE001
        _note(e)
        if _cache["list"] is not None:
            return list(_cache["list"])
        raise
    _cache.update(list=out, list_at=time.time())
    _store()
    return list(out)


def _forget_list() -> None:
    _cache["list_at"] = 0.0


def _upcoming() -> list[dict]:
    yt = _yt()
    out = []
    for st in ("active", "upcoming"):
        r = yt.liveBroadcasts().list(part="id,snippet,status,contentDetails", broadcastStatus=st,
                                     broadcastType="all", maxResults=25).execute()
        for b in r.get("items") or []:
            sn, s = b["snippet"], b["status"]
            _cache["channel_id"] = _cache["channel_id"] or sn.get("channelId")
            out.append({"id": b["id"], "title": sn["title"], "start": sn.get("scheduledStartTime"),
                        "status": s.get("lifeCycleStatus"), "privacy": s.get("privacyStatus"),
                        "url": f"https://youtu.be/{b['id']}",
                        "thumb": ((sn.get("thumbnails") or {}).get("medium") or {}).get("url")})
    return sorted(out, key=lambda b: (b["status"] not in ("live", "testing", "liveStarting"), b["start"] or ""))


def delete(vid: str) -> None:
    try:
        _yt().liveBroadcasts().delete(id=vid).execute()
    except Exception as e:  # noqa: BLE001
        if "notFound" in str(e) or "liveBroadcastNotFound" in str(e):
            pass                                # already gone (e.g. deleted in Studio)
        else:
            _note(e)
            raise NotReady((quota_blocked() or _why(e))
                           + " You can delete it by hand in YouTube Studio → Content → Live.") from e
    if _cache["list"] is not None:
        _cache["list"] = [b for b in _cache["list"] if b["id"] != vid]
        _store()


def go_live(vid: str | None = None, instagram: bool = False) -> dict:
    """Bind the broadcast (or a new one made now) to VideoLab's stream, make sure OBS has the key, start OBS.
    YouTube's auto-start puts it live as soon as video arrives."""
    from . import obs
    import time
    yt = _yt()
    s = _stream(yt)
    if not vid:
        raise NotReady("Pick a scheduled broadcast first (or press Go live now).")
    ensure_obs(yt, s)
    # one broadcast on the stream at a time, so auto-start can't pick the wrong one
    for b in upcoming(fresh=True):
        if b["id"] != vid and b["status"] in ("ready", "created"):
            try:
                yt.liveBroadcasts().bind(id=b["id"], part="id").execute()   # no streamId = unbind
            except Exception:  # noqa: BLE001
                pass
    yt.liveBroadcasts().bind(id=vid, part="id,contentDetails", streamId=s["id"]).execute()
    _forget_list()
    st = obs.stream(True, instagram=instagram)
    # only say "live" once YouTube really receives the video (up to a minute)
    for _ in range(12):
        time.sleep(5)
        if (_stream(yt).get("status") or {}).get("streamStatus") == "active":
            return {"obs": st, "id": vid, "url": f"https://youtu.be/{vid}", "live": True}
    raise NotReady("OBS is sending, but YouTube hasn't received the video yet. Wait a minute and press Refresh; "
                   f"the broadcast is https://youtu.be/{vid}")


def end(vid: str | None = None) -> dict:
    """Stop OBS; auto-stop ends the broadcast, and we also close it explicitly when we know which."""
    from . import obs
    st = obs.stream(False)
    if vid:
        try:
            _yt().liveBroadcasts().transition(broadcastStatus="complete", id=vid, part="status").execute()
        except Exception:  # noqa: BLE001 - auto-stop may have closed it already
            pass
    _forget_list()
    return {"obs": st}


# ---------------------------------------------------------------- search-friendly text from the match
# the names fans search for, matched against Cricbuzz's series name
LEAGUES = [(r"international league t20|ilt20", "ILT20"), (r"indian premier league|\bipl\b", "IPL"),
           (r"syed mushtaq ali", "SMAT"), (r"women'?s big bash", "WBBL"), (r"big bash", "BBL"),
           (r"pakistan super league|\bpsl\b", "PSL"), (r"caribbean premier", "CPL"), (r"\bsa20\b", "SA20"),
           (r"women'?s premier league|\bwpl\b", "WPL"), (r"the hundred", "The Hundred"),
           (r"bangladesh premier", "BPL"), (r"lanka premier", "LPL"), (r"major league cricket", "MLC"),
           (r"ranji", "Ranji Trophy"), (r"vijay hazare", "Vijay Hazare Trophy"), (r"duleep", "Duleep Trophy"),
           (r"sheffield shield", "Sheffield Shield"), (r"super smash", "Super Smash"),
           (r"t20 world cup", "T20 World Cup"), (r"champions trophy", "Champions Trophy"), (r"world cup", "World Cup"),
           (r"asia cup", "Asia Cup")]

def text_for(snap: dict) -> dict:
    """Title options, description and tags for a match (from cricbuzz.fetch)."""
    info = snap.get("info") or {}
    teams = info.get("teams") or {}
    sh, full = list(teams.keys()), list(teams.values())
    if len(sh) >= 2:
        a, b, A, B = sh[0], sh[1], full[0], full[1]
    else:
        m = re.split(r"\s+vs\.?\s+", str(snap.get("match_title") or ""), flags=re.I)
        if len(m) < 2:
            return {}
        A, B = m[0], m[1]; a, b = A, B
    nice = lambda c, f: c[:-1] + " A" if f.endswith(" A") and c.endswith("A") else c   # "PAKA" -> "PAK A"
    a, b = nice(a, A), nice(b, B)
    if len(f"{A} vs {B}") <= 28:
        a, b = A, B
    series_raw = str(info.get("series") or "")
    year = (re.search(r"20\d\d(-\d\d)?", series_raw) or [str(dt.date.today().year)])[0]
    series = re.sub(r",?\s*20\d\d(-\d\d)?", "", series_raw).strip()
    desc = str(info.get("desc") or "").strip()
    fmt = str(info.get("format") or "").upper()
    fmtw = "T20" if "T20" in fmt else "ODI" if "ODI" in fmt else "Test" if "TEST" in fmt else ""
    big = bool(re.search(r"final|semi|qualifier|eliminator", desc, re.I))
    vs, vss = f"{A} vs {B}", f"{a} vs {b}"
    ev = " ".join(x for x in (series, desc if big else "") if x)
    # what people actually type: full team names, then the league's short name + year ("ILT20 2026"), then Hindi
    tour = bool(re.search(r"\btour of\b", series_raw, re.I))
    league = "" if tour else next((n for pat, n in LEAGUES if re.search(pat, series_raw, re.I)), series if len(series) <= 28 else "")
    lg = f"{league} {year}" if league else f"{desc or fmtw} {year}".strip()
    d2 = "" if desc and desc in lg else desc                              # don't say "1st Test" twice
    num = d2 if (big or tour or not league) else ""                     # "1st Test" matters for tours; "17th Match" doesn't
    raw = [f"{vs} Live | {lg}{' ' + num if num and num not in lg else ''} | Hindi Commentary",
           f"{lg} Live: {vs} | {d2 or fmtw} Hindi Commentary",
           f"{vs} Live Score & Hindi Commentary | {lg} {d2}",
           f"{vss} Live | {lg} | {d2} | Hindi Commentary | Live Field View"]
    opts = []
    for x in raw:
        x = re.sub(r"\s{2,}", " ", re.sub(r"\|\s*$", "", re.sub(r"\s+\|\s+\|", " |", x))).strip()
        if x not in opts:
            opts.append(x)
    ok = [x for x in opts if len(x) <= 100]
    opts = ok or [min(opts, key=len)[:100]]
    tag = lambda x: "#" + re.sub(r"[^A-Za-z0-9]", "", x)
    hashes = [tag(f"{sh[0] if sh else a}v{sh[1] if len(sh) > 1 else b}"),
              tag(league) if league else tag("".join(series.split()[:4])) if series else "", "#LiveCricket", "#HindiCommentary",
              tag(fmtw + "Cricket") if fmtw else "#Cricket"]
    lines = [f"{vs} LIVE{' – ' + desc if desc else ''}{', ' + series + ' ' + year if series else ''}.",
             f"Venue: {info['venue']}{', ' + info['city'] if info.get('city') else ''}." if info.get("venue") else "",
             "", "Watch ball-by-ball with:", "• Live score, batters, bowlers and run rate",
             "• Hinglish commentary from our AI commentators, Prabhat and Swara",
             "• Field view of every shot, wickets, fours and sixes", "",
             "This stream shows live scores and commentary only, not match video.",
             "Like 👍, subscribe 🔔 and tell us in the chat who will win!", "", " ".join(h for h in hashes if h)]
    description = "\n".join(l for i, l in enumerate(lines) if l or (i and lines[i - 1]))
    tags = [f"{vs} live", vs, f"{league} {year} live" if league else "", f"{league} live" if league else "",
            f"{league} {year}" if league else "", vss, f"{vss} live", series, f"{series} {year}", f"{series} {desc}" if big else "",
            f"{vs} live score", f"{vs} hindi commentary", "live cricket", "live cricket score", "cricket live today",
            "hindi commentary", "live field view", "cricket field view", f"{fmtw} live" if fmtw else "", A, B]
    seen, tags_out = set(), []
    for t in tags:
        t = t.strip()
        if t and t.lower() not in seen:
            seen.add(t.lower()); tags_out.append(t)
    start = info.get("start")
    return {"titles": opts, "description": description, "tags": tags_out,
            "start": dt.datetime.fromtimestamp(start, dt.timezone.utc).isoformat() if start else None,
            "match": vs}


def follow_match(url: str) -> str | None:
    """The match was switched during a live stream: give the live broadcast the new match's title, description and tags.
    Titles that already name both teams, or that the user wrote without "vs", are left alone. Returns the new title."""
    from . import obs
    from .live import cricbuzz
    if not obs.status().get("streaming"):
        return None
    b = next((x for x in upcoming(fresh=True) if x.get("status") == "live"), None)
    if not b or " vs " not in b["title"]:
        return None
    snap = cricbuzz.fetch(url)
    new = text_for(snap)
    teams = ((snap.get("info") or {}).get("teams") or {}).items()
    named = lambda c, f: f.lower() in b["title"].lower() or re.search(rf"\b{re.escape(c)}\b", b["title"])
    if not new or (teams and all(named(c, f) for c, f in teams)):
        return None
    tags, n = [], 0
    for t in new["tags"]:
        if n + len(t) + 2 <= 480:
            tags.append(t); n += len(t) + 2
    title = new["titles"][0]
    _yt().videos().update(part="snippet", body={"id": b["id"], "snippet": {
        "title": title, "description": new["description"][:5000], "categoryId": SPORTS, "tags": tags,
        "defaultAudioLanguage": "hi"}}).execute()
    remember_match(b["id"], url=url)
    _forget_list()
    return title


# ---------------------------------------------------------------- uploading recaps and Shorts (after review)
_uploads: dict[str, dict] = {}       # "folder/file" -> {"progress": 0-100, "url", "error", "busy"}


def upload_async(key: str, path: Path, title: str, description: str, tags: list[str], privacy: str = "public",
                 publish_at: dt.datetime | None = None, thumbnail: Path | None = None, record: Path | None = None) -> None:
    """Upload a video in the background (resumable, 8 MB chunks). publish_at: upload private now, YouTube makes it
    public at that time. The result is also written to `record` (uploaded.json in the output folder)."""
    if _uploads.get(key, {}).get("busy"):
        return
    _uploads[key] = {"busy": True, "progress": 0, "url": None, "error": None}

    def run():
        from googleapiclient.http import MediaFileUpload
        st = _uploads[key]
        try:
            yt = _yt()
            tag_list, n = [], 0
            for t in tags:
                t = t.strip()
                if t and n + len(t) + 2 <= 480:
                    tag_list.append(t); n += len(t) + 2
            status = {"privacyStatus": "private" if publish_at else privacy, "selfDeclaredMadeForKids": False}
            if publish_at:
                status["publishAt"] = _iso(publish_at)
            req = yt.videos().insert(part="snippet,status", body={
                "snippet": {"title": title.strip()[:100], "description": description[:5000], "tags": tag_list,
                            "categoryId": SPORTS, "defaultAudioLanguage": "hi"}, "status": status},
                media_body=MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4"))
            resp = None
            while resp is None:
                prog, resp = req.next_chunk()
                if prog:
                    st["progress"] = int(prog.progress() * 100)
            vid = resp["id"]
            st.update(progress=100, url=f"https://youtu.be/{vid}")
            if thumbnail and Path(thumbnail).exists():
                from googleapiclient.http import MediaFileUpload as MFU
                try:
                    yt.thumbnails().set(videoId=vid, media_body=MFU(str(thumbnail))).execute()
                except Exception as e:  # noqa: BLE001
                    st["error"] = "Uploaded, but the thumbnail wasn't set: " + _why(e)
            if record:
                done = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
                done[path.name] = {"id": vid, "url": st["url"], "privacy": status["privacyStatus"],
                                   "publish_at": status.get("publishAt"), "title": title,
                                   "at": dt.datetime.now().isoformat(timespec="seconds")}
                record.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            st["error"] = _why(e)
        finally:
            st["busy"] = False
    threading.Thread(target=run, daemon=True).start()


def upload_state(key: str) -> dict | None:
    return _uploads.get(key)


_load_saved()


# ---------------------------------------------------------------- change a broadcast's thumbnail later
MATCHES = DIR / "broadcast_matches.json"        # broadcast id -> {"url": Cricbuzz link} or {"info": match info}


def remember_match(vid: str, **m) -> None:
    try:
        d = json.loads(MATCHES.read_text(encoding="utf-8")) if MATCHES.exists() else {}
    except Exception:  # noqa: BLE001
        d = {}
    d[vid] = m
    DIR.mkdir(exist_ok=True)
    MATCHES.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def match_of(vid: str) -> dict:
    try:
        return (json.loads(MATCHES.read_text(encoding="utf-8")) if MATCHES.exists() else {}).get(vid) or {}
    except Exception:  # noqa: BLE001
        return {}


def set_thumb(vid: str, thumbnail: Path) -> dict:
    """Replace a broadcast's thumbnail (scheduled or live; the stream isn't touched)."""
    from googleapiclient.http import MediaFileUpload
    yt = _yt()
    try:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail))).execute()
    except Exception as e:  # noqa: BLE001
        raise NotReady("YouTube didn't take the thumbnail: " + _why(e)) from e
    _forget_list()
    return {"id": vid, "ok": True}
