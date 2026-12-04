"""Move the Instagram output (Aitum 'Vertical Stream') from x264 (CPU) to Apple's hardware H.264 encoder, the one the
YouTube stream already uses. Aitum reads its settings only at OBS start, so OBS is restarted; if it was live, the
YouTube broadcast is kept (auto-end off during the restart) and both streams start again.
usage: python experiments/instagram/ig_hw_encoder.py"""
import json
import subprocess
import sys
import time
from pathlib import Path

from videolab import obs
from videolab import youtube_live as y

AITUM = Path.home() / "Library/Application Support/obs-studio/basic/profiles/Untitled/aitum.json"
HW = "com.apple.videotoolbox.videoencoder.ave.avc"

live = obs.status().get("streaming")
vid = next((b["id"] for b in y.upcoming(fresh=True) if b.get("status") == "live"), None) if live else None
yt = y._yt()


def auto_stop(on: bool) -> bool:
    if not vid:
        return True
    cd = yt.liveBroadcasts().list(part="contentDetails", id=vid).execute()["items"][0]["contentDetails"]
    cd["enableAutoStop"] = on
    keep = ("enableAutoStart", "enableAutoStop", "monitorStream", "enableDvr", "enableEmbed", "recordFromStart",
            "latencyPreference", "enableClosedCaptions")
    yt.liveBroadcasts().update(part="contentDetails", body={"id": vid, "contentDetails": {k: cd[k] for k in keep if k in cd}}).execute()
    return True


print("live:", bool(live))
if live and not auto_stop(False):
    sys.exit("couldn't turn YouTube auto-end off: nothing changed")
t0 = time.time()
if live:
    obs.stream(False, record=True)            # also stops the Instagram output
subprocess.run(["osascript", "-e", 'tell application "OBS" to quit'], check=False, capture_output=True)
for _ in range(60):
    if not obs.running():
        break
    time.sleep(0.5)
else:
    sys.exit("OBS didn't quit: close it by hand and run this again")
cfg = json.loads(AITUM.read_text())
AITUM.with_suffix(".json.before-hw").write_text(json.dumps(cfg))
for o in cfg.get("outputs", []):
    if o.get("type") == "stream" and o.get("name") == "Vertical Stream":
        o["advanced"] = True                    # Aitum only uses its own encoder choice in advanced mode
        o["video_encoder"] = o["video_encoder_id"] = HW
        o["video_encoder_settings"] = {**(o.get("video_encoder_settings") or {}), "bitrate": 3500, "keyint_sec": 2, "bframes": False}
AITUM.write_text(json.dumps(cfg, indent=4))
print("Vertical Stream encoder ->", HW)
obs.ensure_open(60)
time.sleep(3)
if live:
    print("streaming again:", obs.stream(True, record=True).get("streaming"), f"after {time.time() - t0:.0f}s")   # starts Instagram too
    time.sleep(6)
    auto_stop(True)
    print("YouTube auto-end back on")
time.sleep(10)
log = sorted((Path.home() / "Library/Application Support/obs-studio/logs").glob("*.txt"))[-1].read_text(errors="ignore")
for l in [l for l in log.splitlines() if "Vertical Stream" in l and ("encoder" in l or "Connect" in l)][-4:]:
    print("  ", l[:150].split("/rtmp/")[0])
