"""Put the Instagram stream server + key (from .env lines 16 and 17) into Aitum Stream Suite's 'Vertical Stream' output,
restarting OBS without ending the YouTube broadcast, then start the Instagram output. Nothing secret is printed.
Aitum's own output form didn't save them (2026-12-03), and Aitum reads its settings only when OBS starts.
usage: python experiments/instagram/ig_key_restart.py"""
import json
import subprocess
import sys
import time
from pathlib import Path

from videolab import obs
from videolab import youtube_live as y

ENV = Path("/Users/veerravi/Workspace/FromZero/.env")
AITUM = Path.home() / "Library/Application Support/obs-studio/basic/profiles/Untitled/aitum.json"
HOTKEY = "AitumStreamSuiteStartOutputVertical Stream"


def val(line: str) -> str:
    line = line.strip()
    if "=" in line and not line.lower().startswith("rtmp"):
        line = line.split("=", 1)[1]
    return line.strip().strip('"').strip("'")


lines = ENV.read_text().splitlines()
server, key = val(lines[15]), val(lines[16])
if not server.startswith("rtmp") or len(key) < 20 or key.startswith("rtmp"):
    sys.exit(".env lines 16/17 don't look like the Instagram server and key — nothing changed")
print(f"Instagram server: {server.split('/')[2]} · key: {len(key)} characters (hidden)")

vid = next((b["id"] for b in y.upcoming(fresh=True) if b.get("status") == "live"), None)
yt = y._yt()


def auto_stop(on: bool) -> bool:
    if not vid:
        return True
    cd = yt.liveBroadcasts().list(part="contentDetails", id=vid).execute()["items"][0]["contentDetails"]
    cd["enableAutoStop"] = on
    keep = ("enableAutoStart", "enableAutoStop", "monitorStream", "enableDvr", "enableEmbed", "recordFromStart",
            "latencyPreference", "enableClosedCaptions")
    yt.liveBroadcasts().update(part="contentDetails", body={"id": vid, "contentDetails": {k: cd[k] for k in keep if k in cd}}).execute()
    return yt.liveBroadcasts().list(part="contentDetails", id=vid).execute()["items"][0]["contentDetails"]["enableAutoStop"] == on


live = obs.status().get("streaming")
print("1. YouTube auto-end off:", auto_stop(False) if live else "not live, skipped")
t0 = time.time()
print("2. OBS: stop, quit", flush=True)
if live:
    obs.stream(False, record=True)
subprocess.run(["osascript", "-e", 'tell application "OBS" to quit'], check=False, capture_output=True)
for _ in range(60):
    if not obs.running():
        break
    time.sleep(0.5)
else:
    sys.exit("OBS didn't quit — close it by hand and run this again")
print("3. Aitum: Vertical Stream gets the Instagram server + key")
cfg = json.loads(AITUM.read_text())
AITUM.with_suffix(".json.before-ig").write_text(json.dumps(cfg))
for o in cfg.get("outputs", []):
    if o.get("type") == "stream" and o.get("name") == "Vertical Stream":
        o.update({"stream_server": server, "stream_key": key, "video_bitrate": 3500})
AITUM.write_text(json.dumps(cfg, indent=4))
print("4. OBS: open, stream + record again", flush=True)
obs.ensure_open(60)
time.sleep(3)
if live:
    print("   YouTube streaming:", obs.stream(True, record=True).get("streaming"), f"after {time.time() - t0:.0f}s")
    time.sleep(6)
    print("5. YouTube auto-end back on:", auto_stop(True))
print("6. Instagram: start the Vertical Stream output")
time.sleep(3)
obs._client().send("TriggerHotkeyByName", {"hotkeyName": HOTKEY}, raw=True)
time.sleep(10)
log = sorted((Path.home() / "Library/Application Support/obs-studio/logs").glob("*.txt"))[-1].read_text(errors="ignore")
hits = [l for l in log.splitlines() if "fbcdn" in l or "Vertical Stream" in l][-4:]
for l in hits:
    print("  ", l.replace(key, "<key>")[:160])
print("Done. Open Instagram's Live page: when the preview shows, press Go live.")
