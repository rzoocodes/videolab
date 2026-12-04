"""Voice lines -> hero/shots.json: when each line starts and how many frames (24 fps) each shot lasts."""
import json, sys; from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H.parent))
from sound import SR, voice
import soundfile as sf
L = [("hook", "Which I P L team has the most money?", .25), ("GT", "Gujarat? Under nine crore.", .2), ("MI", "Mumbai have just over thirty.", .25), ("KKR", "Kolkata, forty one and a half.", .2), ("LSG", "But Lucknow lead, with more than forty seven!", .25), ("end", "Who should they buy?", .9)]
out, f = [], 0
for i, (k, say, pad) in enumerate(L):
    w = voice("film", i, say); sf.write(str(H / f"v{i}.wav"), w, SR); n = round((len(w) / SR + pad) * 24); out.append({"k": k, "f0": f, "n": n}); f += n
(H / "shots.json").write_text(json.dumps(out)); print(out, f"{f / 24:.1f}s {f} frames")
