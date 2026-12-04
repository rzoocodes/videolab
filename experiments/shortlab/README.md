# Short formats lab (cricket), 2026-12-01

These are four vertical Short formats drawn from ball-by-ball data. No footage is used and the videos are silent. The user saw the test videos in Library → Experiments ("short format 1–4 … (ADKR vs MIE).mp4") and said: "looks good. keep it".

The four formats, all set up with `setMode(...)` in `shortlab.html`:

1. `wagon`: every run of the top knock, drawn on the field view. Ends on a summary card.
2. `quiz`: out, four or six? Three real balls, each with a 3-2-1 freeze, then the reveal.
3. `worm`: the chase in 20 seconds, with both innings' run lines, wickets and the target.
4. `over`: the over that won it. Runs per over, the biggest over highlighted, then its balls.

To render:

```
.venv/bin/python experiments/shortlab/render_lab.py adkr_mie.json wagon,quiz,worm,over --stills
.venv/bin/python experiments/shortlab/render_lab.py adkr_mie.json wagon <out_dir> '{"wagon":"name.mp4"}'
```

- The data file comes from `cricket_replay.match_balls(url)`, trimmed. `adkr_mie.json` shows the shape.
- The formats are not yet wired into "Make from a match". Building them in is the next step, once the user asks.

## Colour looks (2026-12-01, second round)

The user asked for colour looks other than navy and yellow, with the type kept bold. The looks are set with `setTheme(...)`, and the renderer takes `mode@theme`, for example `wagon@neon`.

| Theme | Look |
|---|---|
| `navy` | The original |
| `neon` | Black with lime green and a glow |
| `paper` | Cream newspaper with black ink and red |
| `team` | The batting team's colours |
| `electric` | Deep purple with cyan and pink |

- Test videos: Experiments → "short look A–D … (ADKR vs MIE).mp4".
- `shortlab_navy_v1.html` is the page before themes were added.
- `adkr_mie.json` now carries the real MIE colours (blue #004c93 and gold) and ADKR colours (purple #3a225d and gold) for the team look.
