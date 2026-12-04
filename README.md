# VideoLab

Turns a raw GTA 6 recording into:

- **A YouTube upload**: dead air, frozen screens (pause menus, loading) and boring stretches are cut, and loudness is normalised to −14 LUFS.
- **Title options, a description with chapters, tags and an `.srt` caption file.**
- **3 thumbnails** (1280×720): it picks the sharpest, most colourful frames, colour-grades them and adds big outlined text.
- **Shorts / Reels / TikToks** (1080×1920): the best moments with a hook title, word-by-word captions and a cover image.

It handles videos with your commentary (it transcribes your voice and adds captions) and gameplay-only videos (it picks highlights from explosions, gunfire, motion and scene changes) and detects which kind each video is.

## Setup (once)

```bash
cd videolab
python3 -m venv .venv && .venv/bin/pip install -e .
export ANTHROPIC_API_KEY=sk-ant-...      # optional, but it gives much better clips, titles and hooks
```

Without an API key everything still works, but clip choice and titles come from local heuristics.
With a key, Claude reads the transcript and highlight data, picks the clips and writes the titles. That costs a few cents per video.

The first run downloads the Whisper speech model (~460 MB for `small`).

## Projects

Each channel is a project in `projects/<name>/` with its own `config.yaml`, `assets/` (logos), `inbox/`, `output/` and, for 360 projects, `music/`.

```bash
.venv/bin/videolab projects                      # list them
.venv/bin/videolab new travel --type 360         # new project from a template (game | 360 | story)
```

| Project | Footage | What it does |
|---|---|---|
| `gta6` | Normal gameplay recordings | Edit, thumbnails (PS5 / GTA VI branding), Shorts with captions |
| `moto` | Insta360 `.insv` / `.lrv` (360, no audio) | Reframes 360 with orbits, rider and side pans, adds music cut on the beat |
| `stories` | A story as a `.txt` / `.md` file | Writes a documentary script, narrates it, adds stock footage, animated maps, timelines, titles, quotes and stats, then renders the video, Shorts and thumbnail |

## Use

### Mac app (menu bar)

`/Applications/VideoLab.app` (also in Spotlight) keeps the upload page running in the background (it starts at login) and puts a 🎬 icon in the menu bar:
- **Open VideoLab** (the upload page) and **New video…** (pick files, choose the channel, it starts)
- While a video renders, the icon says *Rendering* and the menu shows the current step
- **Recent videos** and **Open folder** (GTA6, Moto, Stories, Tech)
- **Manage files…** opens the Files tab
- A notification when a video is done (click it to open the output folder)
- Start/Stop VideoLab, and Start at login

You can also drop videos on the app icon in Finder, or right-click a video → *Open With → VideoLab*. Opening the app again opens the upload page.
Rebuild after changes with `.venv/bin/videolab app` (source in `macapp/`). The server log is `~/Library/Logs/videolab-ui.log`.

### Upload page (easiest)

```bash
.venv/bin/videolab ui          # opens http://127.0.0.1:8000 in your browser
```

Pick a project, then drop your files: gameplay/360 videos, a story's text, or a tech
video's voice recording + script (+ optional `partN.mp4` screen clips). Press **Make video**.

- **Jobs:** live progress. Jobs run one at a time, and you can close the tab.
- **Library:** play the video, Shorts and thumbnails, copy titles/descriptions, download.
- **Feedback:** every video, Short, thumbnail and Short cover has a *Feedback* button (and the page has
  *Feedback on this video*). Notes (with the time in the video, if you tick it) go to
  `output/<video>/feedback.json` — tell Claude "check feedback" to apply them. Title thumbnails and
  covers also have one-click fixes the app runs itself: use as main, text bigger/smaller/up/down,
  earlier/later frame, zoom in/out, circle + arrow on/off, reset. Fixes are kept in `design.json`,
  so re-renders keep them. Each Short has 3 cover options (`_cover.jpg` = main, `_cover_2`, `_cover_3`).
  Each file and video also has **Rename**, **🗑 Delete** (goes to the Mac Trash) and **📲 To FileHub**, which copies the file into `~/FileHub` so you can pick it up on your phone.
- **Files:** storage per project, original recordings (✓ processed or not) with a one-click "delete processed originals", and **🧹 Free up** for `.work` scratch files. Your scripts, plans and transcripts are kept. Videos that are still rendering are locked.
- For multi-GB 360 files, paste the file path instead of uploading. It's read straight from disk.
- It only listens on this Mac (127.0.0.1). Uploads are saved in `projects/<name>/inbox/`.

### Command line

```bash
# one video (pick the project with -p)
.venv/bin/videolab -p gta6 process ~/Videos/gta6_heist.mp4

# Insta360: point at the .lrv or the .insv; it pairs them automatically,
# analyses the fast .lrv and renders from the full-resolution .insv
.venv/bin/videolab -p moto process /Volumes/Untitled/DCIM/Camera01/VID_20250928_131548_00_107.insv

# drop-folder mode: copy files into projects/<name>/inbox/
.venv/bin/videolab -p moto watch
```

Output lands in `projects/<name>/output/<video-name>/`:

```
plan.json                 ← the edit decisions (editable, see below)
summary.json
youtube/
  <name>_edited.mp4       ← upload this
  titles.txt  description.txt  tags.txt  captions.srt
thumbnails/
  thumbnail_1.jpg  thumbnail_2.jpg  thumbnail_3.jpg
shorts/
  01_<hook>.mp4  01_<hook>_cover.jpg  …
  posting.txt             ← title, description and hashtags for each short
```

### Story documentaries (stories)

```bash
.venv/bin/videolab -p stories process my-story.txt     # or drop .txt files in projects/stories/inbox/ and run watch
```

- **Script**: Claude (`claude-opus-5-5`) rewrites the story for narration and plans every scene (footage, photo, map, timeline, title, date, quote, stat). Without an API key, the story is narrated as written with simpler scenes. Edit `output/<story>/plan.json` (text, scene types, search words) and re-run to change anything; `--fresh` rewrites it.
- **Voice**: Kokoro neural voice, offline and free. Supports English, Hindi, Spanish, French, Italian and Portuguese; the language is detected from the story. Telugu has no offline voice yet. Change voices with `story.voices`.
- **Visuals**: stock videos and photos from Pexels. Get a free key at pexels.com/api and save it in `~/.config/videolab/pexels_key`. Without a key, scenes use animated backdrops. Downloads are cached in `assets/stock/`.
- **Music**: tracks in `projects/stories/music/` play under the narration and duck automatically while the narrator speaks.
- **Look**: `story.grade` (warm / cool / sepia / bw), `story.accent` colour, film grain, `story.resolution: 4k`.
- Renderer: Remotion (React) in `videolab/remotion/`, run with Node 22 from Homebrew. To preview and tweak the templates live: `cd videolab/remotion && PATH=/opt/homebrew/opt/node@22/bin:$PATH npm run studio`.

### Cricket recaps (cricket)

Animated Hindi recaps drawn from match facts: scorecard, wicket replays on a top-down field (ball path, CAUGHT!/BOWLED!/LBW!),
innings progression with every wicket and milestone, player spotlight, bowling card, match situation. No match footage, no logos.

```bash
# 1. during the match: record the Stream Desk score feed (stops at stumps / result)
.venv/bin/videolab -p cricket record nz-vs-ind-day4 --then-process
# 2. or paste a scorecard / notes into projects/cricket/inbox/<match>.txt (or a .txt next to the recorded feed) and run
.venv/bin/videolab -p cricket process projects/cricket/inbox/nz-vs-ind-day4
```

Claude writes `output/<match>/match.json` (scenes, Hindi narration, Shorts, thumbnail, titles) using only facts in the input,
and lists anything unclear it left out. Edit match.json and re-run to change anything (`--fresh` rewrites it). A hand-written
match `.json` in the inbox renders directly. The feed URL is `cricket.feed_url` (the Stream Desk Python API).

### Live cricket stream (cricket)

A 1920x1080 live score page with Hindi voice commentary, for OBS → YouTube Live. No match footage.

```bash
.venv/bin/videolab -p cricket live https://www.cricbuzz.com/live-cricket-scores/<id>/<slug>   # real match
.venv/bin/videolab -p cricket live --demo                                                    # simulated T20 chase
```

- Stream page `http://127.0.0.1:8020/`: an animated ground seen from behind the bowler, with a TV score strip (score,
  batters, bowler, this over, "Need X off Y"). Every ball is acted out: run-up, delivery, and the ball sent where the
  Cricbuzz commentary says it went (e.g. "pulled to deep midwicket"), then FOUR!/SIX!/BOWLED!/CAUGHT! with a crowd roar.
  Preview with `/?test=six` (four, bowled, wicket, runs, dot).
- Commentary (Hindi, Kokoro voice, offline), in the style of Hindi live-score channels: every ball is described (bowler,
  line/length, shot, field position, runs, score), and quiet moments are filled with the score, batters, target or
  lead, bowler's figures, partnership and run rate. Settings: `cricket.live_speed`, `live_chatter`, `live_voice_db`.
- A quiet crowd murmur plays underneath. Put your own `crowd.mp3` in `projects/cricket/` to use a real stadium recording.
- Control page `http://127.0.0.1:8020/control`: Auto / Scoreboard / Starting soon / Break / Result screens, a ticker
  message, mute.
- OBS: Browser source → `http://127.0.0.1:8020/`, 1920x1080, tick **Control audio via OBS**, stream to YouTube from OBS.
- Player names are spoken in Devanagari: built-in list, then a rough transliteration that is saved to
  `projects/cricket/names_hi.json`; fix any name there once and it's used from then on.

### 360 footage (moto)

- **Music**: put royalty-free tracks (e.g. from the YouTube Audio Library) in `projects/moto/music/`. Each video gets its own track. Shorts start at the energetic part of the song, and camera moves start on the beat.
- **Views** (`source.views` in config): `road` faces forward (yaw 0) and `rider` faces you (yaw 180). If your mount points a bit off-centre, adjust the yaw or pitch.
- **Stitching** is done with ffmpeg and calibrated for your camera (`source.lens_fov: 193`). It has no gyro stabilisation: Insta360's FlowState only works inside Insta360 Studio. For the smoothest result, export a 360 MP4 from Insta360 Studio with FlowState on and process that instead.
- **Stops** at lights and while parked are cut from the long-form video.

## Tweaking the result

Open `projects/<project>/output/<name>/plan.json`. You can change any short's `start`/`end`/`hook`, the thumbnail text, the titles, or delete an AI cut you disagree with. Then re-run:

```bash
.venv/bin/videolab -p gta6 process ~/Videos/gta6_heist.mp4 --only shorts        # re-render just the shorts
.venv/bin/videolab -p gta6 process ~/Videos/gta6_heist.mp4 --only thumbnails
.venv/bin/videolab -p gta6 process ~/Videos/gta6_heist.mp4 --fresh              # throw away the plan and start over
```

## Settings: `projects/<name>/config.yaml`

| Setting | What it does |
|---|---|
| `channel.*` | Channel name, style, hashtags and tags. Claude uses these when writing. |
| `transcribe.commentary` | `auto` (detect), `yes` or `no`. |
| `transcribe.model` | `small` is a good balance. Use `medium` for better accuracy on noisy game audio. |
| `edit.max_pause` | How much silence to keep before cutting. Smaller means snappier jump cuts. |
| `edit.upscale` | `4k`, `1440p` or `null`. Upscales the long-form video, with light denoise and sharpening. This adds no real detail, but YouTube streams 4K uploads with a better codec and bitrate, so they look sharper even on 1080p screens. Shorts stay 1080×1920. |
| `edit.intro` / `edit.outro` | Clips added to the start or end of the long-form edit. |
| `shorts.layout` | `blur` (gameplay over a blurred copy), `crop` (full-screen centre crop) or `facecam` (cam on top, gameplay below; set `shorts.facecam` to your cam's position in pixels). |
| `shorts.watermark` | e.g. `"@yourchannel"`. |
| `thumbnail.style` | `brand`: a clean frame with corner logos (PS5 banner top-left, GTA VI logo top-right, red edge glow); hook text goes only on Shorts covers. `text`: big outlined text. Swap the logos via `corner_left` / `corner_right` (transparent PNGs in `assets/`). |
| `thumbnail.overlay_image` | A transparent PNG of your face or reaction, pasted bottom-right on every thumbnail. |
| `thumbnail.logo` | A channel logo, top-left. |
| `render.encoder` | `videotoolbox` (fast, Apple hardware) or `x264`. |

## How it decides what's good

1. **Analysis** (`videolab/analyze.py`): it scores every second on loudness, sudden loud bursts, on-screen motion, scene cuts and how fast you're talking. It finds silent and frozen stretches, and Whisper transcribes the speech with word timings.
2. **Plan** (`videolab/planner.py`): Claude, or the local fallback, picks the clips, cuts, chapters, titles and thumbnail moments. Clip edges are nudged so they don't start or end mid-sentence.
3. **Render**: ffmpeg does the cutting and encoding. Pillow draws all text, because this ffmpeg build has no text filters.

### 360 rendering (moto)
360 footage is reframed on the GPU by `videolab/native/vl360.swift` (Metal), the way Insta360 Studio
does it: hardware decode → every output pixel computes its view ray for that frame's camera → hardware
encode. The camera can move on every frame, so spins and turns are smooth, and it's ~5–10× faster than
ffmpeg's `v360` (still used as the fallback). It's compiled with `swiftc` automatically on first use.
Tune the moves in `projects/moto/config.yaml` (`turn_seconds`, `orbit_seconds`, `seam_blend`).

### Your input + Claude plans the video
For gameplay videos the *New video* form has a **Your input** step: what happens / title, thumbnail text
(`LINE 1 | LINE 2`), the best moment (mm:ss), Shorts (`0:22-0:50 WAIT FOR IT…` per line) and notes.
It's saved as `output/<video>/brief.json` and the job **waits for Claude**: tell Claude "plan my new video",
it writes `plan.json` from your input + the footage, and VideoLab starts rendering by itself. *Plan it now
without Claude* (Jobs tab) renders with your input + the local planner instead.

### Sharp 4K thumbnails
Title thumbnails are 3840x2160 and Short covers 2160x3840 (`thumbnail.output_scale: 2`). Every frame within
±1 s of the title moment is scored and the sharpest is grabbed losslessly, then upscaled 4x with Apple's
built-in AI super-resolution (`videolab/native/vlsr.swift`, macOS 26, `thumbnail.ai_upscale`), so zoomed
close-ups get real detail instead of stretched pixels. JPEGs stay under YouTube's 2 MB limit.

### Subtitle timing
Whisper decides what was said; `videolab/align.py` then pins every word to the audio with forced alignment
(wav2vec2-base-960h, the WhisperX method), so subtitles appear exactly when each word is spoken (~0.05 s).
Each subtitle is ≤ 3.5 s / ~70 characters and a pause or a new speaker always starts a new one.
