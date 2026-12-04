LOCKED 2026-12-03 (user: "lock both live. i want to stream these two whenever i do")

YouTube live view: live.html as streamed on 2026-12-03 (innings break word mid-field, scorecards loop, target fix).
Instagram live: OBS Aitum Stream Suite (plugin enabled), canvas "Vertical" 1080x1920, scene built by ig_canvas.py
  (crops of the one live page: score, chase, field view, batters/bowler/this over; 100px side margins for phone crop),
  output "Vertical Stream" (server + key from .env lines 16-17, written by ig_key_restart.py; key never printed).
obs.py: obs.stream(on, instagram=False). Instagram is OPTIONAL (user: "instagram is optional"): it starts only when
  "Also go live on Instagram" is ticked next to Go live now; Stop always stops it. The user still presses Go live on instagram.com.

Don't change any of this unless the user asks. Aitum's settings (with the key) live in OBS's profile, not here.
