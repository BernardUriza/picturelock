# autorecorder

The third sibling of `videopipe/` — sits before `picturelock/` in the
two-pass workflow. Produces the silent `.mov` clips that picturelock then
trims, keyframes, and scripts.

```
autorecorder (THIS)      picturelock                  recorder
  .mov files           →  trimmed + script        →  voiceover.zip
                          (file-based handoff)        (Bernard's voice + face)
                                ↓
                          picturelock mix-audio  →  final.mp4
```

## Why this exists

Recording a tutorial-style demo by hand is unforgiving — you fight typos,
mouse twitch, browser autocomplete, accidental scroll, notifications,
and backend latency simultaneously. After three or four retakes the
fatigue starts to show in the .mov.

autorecorder takes the choreography off the table: Playwright drives the
browser (deterministic clicks + human-paced typing via `slow_mo`),
ffmpeg captures the screen via AVFoundation (full-screen, not just the
viewport — so the macOS chrome and cursor land in the recording the same
way a screencast would).

You start the command, walk away, come back to a finished `.mov`.

## Install

```bash
cd videopipe/autorecorder
uv sync                              # installs playwright + typer + rich
uv run playwright install chromium   # downloads Chromium browser binary (~150 MB)

# ffmpeg, per OS (if you don't already have it):
brew install ffmpeg                  # macOS
winget install Gyan.FFmpeg           # Windows  (or: choco install ffmpeg)
sudo apt install ffmpeg              # Linux
```

The screen-capture backend is chosen automatically per platform: **macOS**
`avfoundation`, **Windows** `gdigrab` (full desktop), **Linux** `x11grab`
(`$DISPLAY`). `--display-index` only applies on macOS; Windows/Linux capture
the whole desktop.

First time you record on **macOS**, it will prompt for **Screen Recording**
permission (System Settings → Privacy & Security → Screen Recording → enable
for Terminal / iTerm / wherever you're running `uv` from). One-time prompt.
Windows and Linux need no such grant.

## Quick start

```bash
# Show capture devices for this OS. On macOS, find your screen's AVFoundation
# index (usually 1) for --display-index; on Windows/Linux the full desktop is
# captured, so the index is ignored.
uv run autorecorder list-devices

# See which clips are available and which already have a recorded .mov.
uv run autorecorder list-clips

# Record one specific clip (idempotent — re-run is safe, exists = skip).
uv run autorecorder run --clip example_clip

# Record everything in shoot order.
uv run autorecorder run --all
```

Output lands in `output/*.mov`. Once a clip looks right, copy it into
`../picturelock/recordings/` with a sortable prefix (`02-feature.mov`) and
run picturelock as usual.

## Clips — discovered, not registered

A clip is any module in `src/autorecorder/clips/` that exposes two names:

| Name | What it is |
|---|---|
| `INITIAL_URL: str` | The page the browser opens with — pre-navigated before recording starts, so the first frame is the landed page, not a blank tab. |
| `run(page) -> None` | The demo choreography. Whatever this does on the `page`, the screen recording captures. |

`list-clips` discovers every such module automatically — no registration
anywhere. Modules whose name starts with `_` are helpers, not clips (see
`clips/_base.py` for shared moves like `settle` / `slow_scroll_to`). Copy
`clips/example_clip.py` to start your own, point it at your product, and it
shows up. The tool knows nothing about any specific app.

Each clip is **independently reshootable**. A flaky backend call only
invalidates one `.mov`, not the whole video.

## Flags

| Flag | Default | Notes |
|---|---|---|
| `--display-index` | `1` | AVFoundation video index. `list-devices` shows the dump. |
| `--slow-mo` | `400` | ms between Playwright actions. 200=bot, 400=confident, 600=hesitant. |
| `--force` | off | Overwrite existing `.mov` instead of skipping. |
| `--capture` | `screen` | `screen`: headed browser, ffmpeg records the display (step away from the Mac — anything on screen lands in the clip). `page`: headless Chromium on the GPU (`--use-angle=metal`), Playwright records only the tab at 1920x1080, ffmpeg trims the load and writes the same `.mov`. Keep working; nothing on the desktop can leak in. |

A clip recorded with `--capture page` may declare `SCALE = 1.5`: the page is laid out and recorded at
1280x720 and enlarged to 1920x1080, so the small text of an admin screen is readable in a tutorial. A page
capture has no system cursor; `show_cursor(page)` from `clips/_base.py` draws one, and `glide_click` /
`glide_to` move it to each element before the click, with `type_human` for typing at a human pace.
A page capture also writes `output/<clip>.events.json`: when each click and typing run happened, in seconds
from the first frame (`mark("success")` adds the clip's own moments). `picturelock/tutorial_music.py` turns it
into a music bed and a sound-effects stem on one grid, so the clicks are heard where they are seen.

A clip may also declare `WAIT_UNTIL = "load"` (default `"networkidle"`) when its page never goes
quiet — a game streaming audio, a dev server's HMR socket — and settle itself inside `run(page)`.

## Gotchas

- **Full-desktop capture takes the whole screen** (Windows `gdigrab` / Linux
  `x11grab` grab the entire desktop; macOS captures the selected display).
  Anything on screen — notifications, other windows, a second monitor — lands
  in the `.mov`. Minimize everything else and step away for the few seconds a
  clip records; the browser the runner launches is already maximized.
- **Backend quota / cost.** If a clip drives a product that fires real
  paid calls (API requests, scrapes, model completions) per run, don't loop
  `run --all` in a tight cycle — each take spends real quota.
- **First-run UI.** A fresh context (no cookies/localStorage) means
  onboarding modals or cookie banners can trigger. Have your `run(page)`
  dismiss them before the meaningful frames, or let picturelock trim the
  head if one flashes on screen.
- **Automation banner.** Recent Chromium versions show a small "Chrome is
  being controlled by automated test software" infobar at the top.
  `--disable-blink-features=AutomationControlled` hides it in most
  cases; if it peeks through on your Chromium build, crop the top
  ~30px in post.
- **Cursor.** ffmpeg captures the *system* cursor, which is where the
  Playwright-driven clicks happen (the browser receives synthetic DOM
  events but the OS cursor still moves). If the cursor drifts off-target
  during a slow clip, that's because Playwright completed the click and
  moved on; the recording shows the cursor's last resting position.
- **Pyright "Import not resolved".** Expected before `uv sync` —
  Playwright isn't installed in the IDE's resolver yet. Vanishes after
  install.

## When to NOT use autorecorder

- You want a take that has organic mouse motion or "thinking pauses" —
  Playwright's clicks are instant, the demo reads as too clean.
- You need to capture a flow autorecorder can't drive (system-level
  Settings panes, native dialogs, screen sharing UI).

For those, QuickTime + manual is still the right tool. autorecorder is
specifically for deterministic, reshootable, browser-driven demo flows.

## Conventions (mirrors picturelock)

- `uv`, not pip/poetry.
- Python 3.14+.
- Idempotent: existing `.mov` files are skipped unless `--force`.
- File-based handoff to picturelock — no shared APIs, no shared state.
- `output/` is gitignored. Move polished `.mov` into
  `picturelock/recordings/` to promote it.
