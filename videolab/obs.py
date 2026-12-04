"""Control OBS Studio from VideoLab through OBS's built-in WebSocket server (OBS 28+).

Turn it on once in OBS: Tools > WebSocket Server Settings > Enable WebSocket server.
The password is read from OBS's own settings file each time (or VIDEOLAB_OBS_PASSWORD); it is never stored or
logged by VideoLab. The stream key stays inside OBS: VideoLab only says "start" or "stop".

    from videolab import obs
    obs.status()           # {"connected": True, "streaming": False, ...}
    obs.setup(url)         # a "VideoLab Cricket" scene with the stream page as a 1920x1080 browser source
    obs.refresh()          # reload the stream page in OBS (after page changes)
    obs.stream(True)       # start streaming with the settings already in OBS
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

logging.getLogger("obsws_python").setLevel(logging.CRITICAL)   # failures come back as plain messages instead

SCENE = "VideoLab Cricket"
SOURCE = "VideoLab Cricket page"
CONFIG = Path.home() / "Library" / "Application Support" / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"


def _settings() -> dict:
    try:
        return json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return {}


def _client(timeout: float = 3):
    import obsws_python as obsws

    c = _settings()
    password = os.environ.get("VIDEOLAB_OBS_PASSWORD") or (c.get("server_password") if c.get("auth_required") else "")
    return obsws.ReqClient(host="localhost", port=int(c.get("server_port") or 4455), password=password or "",
                           timeout=timeout)


def _why(e: Exception) -> str:
    c = _settings()
    if c and not c.get("server_enabled"):
        return "OBS's WebSocket server is off: in OBS open Tools > WebSocket Server Settings and tick Enable."
    s = str(e)
    if "refused" in s.lower() or "timed out" in s.lower() or "errno" in s.lower():
        return "OBS isn't running, or its WebSocket server is off (Tools > WebSocket Server Settings > Enable)."
    if "auth" in s.lower():
        return "OBS refused the password. Set it again in OBS (Tools > WebSocket Server Settings)."
    return f"OBS: {s[:160]}"


def status() -> dict:
    try:
        cl = _client(timeout=2)
    except Exception as e:  # noqa: BLE001
        return {"connected": False, "error": _why(e)}
    try:
        st = cl.get_stream_status()
        scenes = [s["sceneName"] for s in cl.get_scene_list().scenes]
        cur = cl.get_current_program_scene().current_program_scene_name
        out = {"connected": True, "streaming": bool(st.output_active), "reconnecting": bool(st.output_reconnecting),
               "time": st.output_timecode, "dropped": st.output_skipped_frames, "frames": st.output_total_frames,
               "scene": cur, "ready": SCENE in scenes, "on_scene": cur == SCENE}
        try:
            out["recording"] = bool(cl.get_record_status().output_active)
        except Exception:  # noqa: BLE001
            out["recording"] = None
        return out
    except Exception as e:  # noqa: BLE001
        return {"connected": False, "error": _why(e)}
    finally:
        try:
            cl.disconnect()
        except Exception:  # noqa: BLE001
            pass


def setup(url: str = "http://127.0.0.1:8020/", switch: bool = True) -> dict:
    """Create (or update) the VideoLab scene: the stream page full screen, its sound controlled by OBS."""
    cl = _client()
    try:
        scenes = [s["sceneName"] for s in cl.get_scene_list().scenes]
        if SCENE not in scenes:
            cl.create_scene(SCENE)
        settings = {"url": url, "width": 1920, "height": 1080, "fps": 30, "reroute_audio": True,
                    "restart_when_active": False, "shutdown": False}
        names = [i["inputName"] for i in cl.get_input_list().inputs]
        if SOURCE in names:
            cl.set_input_settings(SOURCE, settings, True)
            items = [i["sourceName"] for i in cl.get_scene_item_list(SCENE).scene_items]
            if SOURCE not in items:
                cl.create_scene_item(SCENE, SOURCE, True)
        else:
            cl.create_input(SCENE, SOURCE, "browser_source", settings, True)
        # fill the canvas
        iid = cl.get_scene_item_id(SCENE, SOURCE).scene_item_id
        cl.set_scene_item_transform(SCENE, iid, {"positionX": 0, "positionY": 0, "scaleX": 1.0, "scaleY": 1.0,
                                                 "rotation": 0, "boundsType": "OBS_BOUNDS_NONE"})
        cl.set_input_mute(SOURCE, False)
        if switch:
            cl.set_current_program_scene(SCENE)
        return status()
    finally:
        cl.disconnect()


def refresh() -> bool:
    """Reload the stream page inside OBS (like ticking 'Refresh cache of current page'). False if not set up."""
    try:
        cl = _client(timeout=2)
    except Exception:  # noqa: BLE001
        return False
    try:
        names = [i["inputName"] for i in cl.get_input_list().inputs]
        if SOURCE not in names:
            return False
        cl.press_input_properties_button(SOURCE, "refreshnocache")
        return True
    except Exception:  # noqa: BLE001
        return False
    finally:
        cl.disconnect()


class NeedsBroadcast(Exception):
    pass


def set_key(server: str, key: str) -> None:
    """Point OBS at VideoLab's own YouTube stream (custom server + key). The key goes straight to OBS, which
    keeps it in its own settings; nothing here logs or stores it."""
    cl = _client()
    try:
        if cl.get_stream_status().output_active:
            raise NeedsBroadcast("OBS is streaming right now; end the stream before linking VideoLab's YouTube stream.")
        cl.set_stream_service_settings("rtmp_custom", {"server": server, "key": key, "use_auth": False,
                                                       "bwtest": False})
    finally:
        cl.disconnect()


def uses_custom_server() -> bool:
    """True once OBS streams to a custom YouTube server with a key (VideoLab's stream), not OBS's own sign-in."""
    cl = _client()
    try:
        r = cl.get_stream_service_settings()
        st = r.stream_service_settings or {}
        return r.stream_service_type == "rtmp_custom" and "youtube.com" in str(st.get("server", "")) and bool(st.get("key"))
    finally:
        cl.disconnect()


def record_dir() -> str:
    cl = _client()
    try:
        return cl.get_record_directory().record_directory
    finally:
        cl.disconnect()


def recording() -> bool:
    cl = _client()
    try:
        return bool(cl.get_record_status().output_active)
    finally:
        cl.disconnect()


def has_broadcast() -> bool:
    """With a YouTube account connected, OBS only has a stream key once a broadcast is created (Manage Broadcast)."""
    cl = _client()
    try:
        return bool(cl.get_stream_service_settings().stream_service_settings.get("key"))
    finally:
        cl.disconnect()


def stream(on: bool, record: bool = True, instagram: bool = False) -> dict:
    """Start/stop streaming. With record=True OBS also records the program (for highlights) while it streams.
    instagram=True also starts the Instagram output (optional, user 2026-12-03); stopping always stops it."""
    import time
    cl = _client()
    try:
        active = bool(cl.get_stream_status().output_active)
        if on and not active:
            if not cl.get_stream_service_settings().stream_service_settings.get("key"):
                raise NeedsBroadcast("OBS has no stream key yet. In VideoLab: Go live → Link OBS to VideoLab's stream.")
            cl.start_stream()
            for _ in range(30):                      # OBS answers at once; the output takes a moment to come up
                time.sleep(0.5)
                if cl.get_stream_status().output_active:
                    break
            else:
                raise NeedsBroadcast("OBS didn't start streaming. Check that OBS is open and not showing a message, then try again.")
        if on and record:
            try:
                if not cl.get_record_status().output_active:
                    cl.start_record()
            except Exception:  # noqa: BLE001 - streaming matters more than the recording
                pass
        elif not on and active:
            cl.stop_stream()
        if instagram or not on:
            globals()["instagram"](on, cl)
        if not on and record:
            try:
                if cl.get_record_status().output_active:
                    cl.stop_record()
            except Exception:  # noqa: BLE001
                pass
    finally:
        cl.disconnect()
    return status()


IG_START, IG_STOP = "AitumStreamSuiteStartOutputVertical Stream", "AitumStreamSuiteStopOutputVertical Stream"


def instagram(on: bool, cl=None) -> bool:
    """Instagram, optional ("Also go live on Instagram" next to Go live now; user 2026-12-03). It's the
    Aitum Stream Suite output 'Vertical Stream' on the 1080x1920 'Vertical' canvas (experiments/instagram/), started
    and stopped by its OBS hotkey. The user still presses Go live on Instagram's Live page (no API for that).
    False if Aitum or that output isn't there; never stops YouTube."""
    own = cl is None
    try:
        cl = cl or _client()
        if IG_START not in cl.send("GetHotkeyList", raw=True)["hotkeys"]:
            return False
        cl.send("TriggerHotkeyByName", {"hotkeyName": IG_START if on else IG_STOP}, raw=True)
        return True
    except Exception:  # noqa: BLE001 - YouTube matters more than Instagram
        return False
    finally:
        if own and cl is not None:
            try:
                cl.disconnect()
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------- VideoLab runs OBS: open it, keep it on VideoLab's key
OBS_DIR = Path.home() / "Library" / "Application Support" / "obs-studio"


def running() -> bool:
    import subprocess
    return subprocess.run(["pgrep", "-x", "OBS"], capture_output=True).returncode == 0


def ensure_open(wait: float = 60) -> None:
    """Open OBS if it's closed and wait until VideoLab can talk to it."""
    import subprocess
    import time
    if not running():
        subprocess.run(["open", "-a", "OBS"], check=False)
    t0 = time.time()
    while time.time() - t0 < wait:
        try:
            _client(timeout=2).disconnect()
            return
        except Exception:  # noqa: BLE001
            time.sleep(1)
    raise NeedsBroadcast("OBS didn't open. Open OBS on this Mac, then press Go live again.")


def _profile_ini() -> Path | None:
    prof = OBS_DIR / "basic" / "profiles"
    try:
        name = _client().get_profile_list().current_profile_name
    except Exception:  # noqa: BLE001
        name = None
    p = prof / (name or "Untitled") / "basic.ini"
    return p if p.exists() else None


def has_signin(ini: Path | None = None) -> bool:
    """OBS's own YouTube sign-in (Settings > Stream > Connect Account). While it's there OBS pops up its own
    broadcast window (title, description…) on every start and fights VideoLab's broadcast."""
    ini = ini or _profile_ini()
    if not ini:
        return False
    sec = ""
    for line in ini.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("["):
            sec = line.strip()
        elif sec == "[Auth]" and line.startswith("Type=") and line[5:].strip():
            return True
    return False


def remove_signin() -> bool:
    """Quit OBS, remove its YouTube sign-in from the profile (a backup is kept beside it), open OBS again.
    Only when OBS isn't streaming. VideoLab's own YouTube connection does that job instead."""
    import shutil
    import subprocess
    import time
    ini = _profile_ini()
    if not ini or not has_signin(ini):
        return False
    try:
        if _client().get_stream_status().output_active:
            raise NeedsBroadcast("OBS is streaming right now; end the stream first.")
    except NeedsBroadcast:
        raise
    except Exception:  # noqa: BLE001
        pass
    subprocess.run(["osascript", "-e", 'quit app "OBS"'], check=False)
    for _ in range(40):
        if not running():
            break
        time.sleep(0.5)
    if running():
        raise NeedsBroadcast("OBS didn't close (it may be showing a message). Close OBS, then press Go live again.")
    shutil.copy(ini, ini.with_name(f"basic.ini.before-videolab-{time.strftime('%Y%m%d-%H%M%S')}"))
    out, sec = [], ""
    drop = {"[Auth]": ("Type=",), "[YouTube]": ("Token=", "RefreshToken=", "ExpireTime=", "ScopeVer=", "ChannelName=")}
    for line in ini.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("["):
            sec = line.strip()
        if sec in drop and line.startswith(drop[sec]):
            continue
        out.append(line)
    ini.write_text("\n".join(out) + "\n", encoding="utf-8")
    ensure_open()
    return True


def key_matches(key: str) -> bool:
    """Does OBS stream with this key? (Compared here; the key is never returned or logged.)"""
    cl = _client()
    try:
        r = cl.get_stream_service_settings()
        st = r.stream_service_settings or {}
        return r.stream_service_type == "rtmp_custom" and st.get("key") == key
    finally:
        cl.disconnect()
