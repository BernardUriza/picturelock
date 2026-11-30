# picturelock

Picture-locked video pipeline: lock the visuals first, add the voice second, let a
CLI mix, master and caption the result. Everything talks through files on disk, so
an agent can drive the whole line end to end.

Agents start at [the section for coding agents](#if-you-are-a-coding-agent-on-a-fresh-clone) below,
then read [`AGENTS.md`](AGENTS.md) (the layer spec) and, for Claude, [`CLAUDE.md`](CLAUDE.md) (the
working agreement). Humans who just want a video
follow [`GUIDE.md`](GUIDE.md).

This is the tooling behind two YouTube channels: **PlusvalíaLeaks** (sourced satire
about real estate, water and housing in Mexico) and **Programación Aumentada**
(Claude Code tutorials). Their content (research files, scripts, shot lists,
descriptions) is not part of this repository; only the tools that render it are.

## If you are a coding agent on a fresh clone

Read this before anything else; it saves you from the three wrong turns a new session takes.

**What is and is not in this repository.** The tools are here. The content of the author's
channels is not: there are no `shots/<id>.json`, no scripts, no research files, no voice
bundles, no image gallery. `CLAUDE.md`, the hooks and the `satirical-tiktok` skill mention
`corpus/`, `editorial/`, `picturelock/VIDEOS.md` and `.claude/rules/private/`: those are the
author's private layer, absent on your machine, and you do not need them. When a hook or a
skill step asks for one of them, the person you work for either has their own equivalent or
that step does not apply to them: say which, do not invent the file.

**First five minutes.** Check, in this order, and report what is missing instead of working around it:

```bash
ffmpeg -version | head -1          # 7+; captions and cards need a build with libass + drawtext
uv --version && node --version     # uv, Node 18+
cd picturelock && uv sync && uv run picturelock --help
uv run pytest -q                   # some tests skip without the private brand assets: expected
```

**What needs a key, and what does not.** Only `transcribe` and `split-take` leave the machine:
they call Whisper through a Susurro gateway and need `SUSURRO_KEY` (ask the repository's author;
there is no public key). `concat`, `keyframes`, `script`, `mix-audio`, `loudnorm`,
`burn-subtitles`, `cover`, `thumbnail`, `diagram` and the whole `recorder/` run offline. The
author's narrator voice is not shipped; the documented fallback is any TTS behind
`gen-voiceover-tts.mjs`, or a human in `recorder/`.

**Three things a person will ask you for, and the shortest path to each.**

1. **"Listen to my call."** Load the `llamada` skill and follow it. It needs a Chrome started
   with `--remote-debugging-port` on its own profile and a clone of
   [susurro](https://github.com/BernardUriza/susurro) beside this repo. Nothing is recorded:
   it reads the captions the call already shows.
2. **"Watch how I work."** There is no single command; it is two steps, both offline. Record
   the screen, then turn the recording into frames you can read as images:
   ```bash
   # macOS; list devices with: ffmpeg -f avfoundation -list_devices true -i ""
   ffmpeg -f avfoundation -framerate 15 -i "<screen index>:none" -t 600 session/01-work.mp4
   cd picturelock
   uv run picturelock keyframes --input ../session --output ../session-out --detector fixed_interval
   ```
   `fixed_interval` gives one frame every few seconds (8 frames for a 40 s clip);
   `scene_change` (the default) gives one per visual change, which on a mostly static screen
   can be a single frame. Read `session-out/keyframes/*.png` in order, then tell the person
   what they did, where they repeated themselves, and what could be scripted.
   `uv run picturelock run` does the same and also writes `voiceover_script.md`, a
   timestamped outline with the frames listed per segment. Screen recordings hold whatever
   was on screen (mail, chats, passwords): keep them out of git and delete them when done.
3. **"Make me a video."** Screencast of a product: `GUIDE.md`, top to bottom. Narrated
   piece from stills and clips: the `satirical-tiktok` skill, which is written for one channel's
   editorial rules (politician inserts, a recurring meme, a mascot); keep its pipeline
   (shot list → clips → one voice take → `split-take` → `mix-audio` → `loudnorm` →
   `verify_render.py`) and ask the person which of the editorial rules they want.

**Rules that hold for everyone.** Stages are idempotent: re-run instead of deleting outputs.
Captions come from the script text, never from Whisper. Run `verify_render.py` after a render
and look at the frame sheets it writes before saying a video is done. Measure free disk before
a render (`df -h /`); a hook blocks heavy work under 20 GiB. Music is not generated here.
Never commit a key, a recording, or a person's private data: this repository is public.

## Two things it makes

| Use | Visuals come from | Voice | Driven by |
|---|---|---|---|
| **Screencast demos** | `autorecorder/` drives a live web app while ffmpeg records the screen | a human in `recorder/`, one phrase at a time, or TTS | `GUIDE.md` |
| **Sourced satire** | Wikimedia stills → Ken Burns clips on a beat grid, politician clips, animated diagrams, a talking cat | ONE TTS take, cut into phrases | the skill `.claude/skills/satirical-tiktok/SKILL.md` |

Both uses share the same contracts: a shot list → silent clips → a phrase script → a
per-phrase voice bundle → `mix-audio` → `loudnorm` → captions.

## The three tools

- **`picturelock/`** — Python CLI (uv + ffmpeg + Whisper via the Susurro gateway). Owns
  everything that produces video, audio, captions or images: concat, keyframes, smart
  zoom, `split-take`, `mix-audio`, `loudnorm`, `burn-subtitles`, covers, diagrams, the
  mascot renderer, the image gallery.
- **`recorder/`** — React + Vite web app. Per-phrase human voice recorder with IndexedDB
  autosave and a zip bundle download.
- **`autorecorder/`** — Python CLI (uv + Playwright + ffmpeg). Drives a live product
  through scripted demo clips while ffmpeg records the screen. `--keep-alive` keeps a
  long agentic turn alive past the capture window.

Music, beats and sound effects are **not** made here: they come from the
[unborn.app](https://github.com/BernardUriza/unborn-songmaker) pipeline as rendered mp3 +
spec JSON. Images come from Wikimedia Commons into a local gallery with the licence
captured per image. A PreToolUse hook enforces both rules.

## Why this exists

Recording video and narrating at the same time is hard. You fumble lines,
can't pause to think, and post-editing kills the day. The pipeline splits it:

1. Lock the picture first: silent clips, one per beat, cheap to redo.
2. Run `picturelock` to assemble, extract keyframes and draft a timestamped script.
3. Record the voice against the locked picture, one phrase at a time (or one TTS
   take that `split-take` cuts into phrases).
4. `picturelock mix-audio` glues it: auto-speedup (atempo, capped at 1.5×) and
   freeze-frame extension when a phrase runs long. `loudnorm` masters it.
5. Captions are built from the **script text**, timed with Whisper's word stamps.
   Whisper never supplies the words (it mishears proper nouns).

## Workflow at a glance (screencast path)

```
autorecorder run --all          (drives the product, ffmpeg records the screen)
       │
       ▼
silent clips                    (into picturelock/recordings/, sortable NN-name)
       │
       ▼
picturelock run --input ./recordings --output ./build
       │
       ├─ build/trimmed.mp4          (concatenated master — never mutated)
       ├─ build/trimmed_zoomed.mp4   (optional, when zoom_beats.yaml present)
       ├─ build/keyframes/*.png
       └─ build/voiceover_script.md  (timestamped + zoom cues)
       │
       ▼
[author drafts phrase texts into recorder/src/voiceover/script-<clip>.js]
       │
       ▼
recorder dev server  →  http://localhost:3670/voiceover/record/<clip-id>
       │
       ├─ record each phrase (autosaved to IndexedDB)
       └─ Download bundle → voiceover-<clip-id>.zip
       │
       ▼
unzip into picturelock/voiceover/<clip-id>/
       │
       ▼
picturelock mix-audio --video ./build/trimmed.mp4 --voiceover ./voiceover/<clip-id> --output ./build/final.mp4
picturelock loudnorm  --video ./build/final.mp4 --output ./build/final-mastered.mp4
       │
       ├─ picturelock transcribe   (Whisper QA + similarity report)
       └─ node gen-srt.mjs <manifest.json> <out.srt>   (clean subtitles)
```

The satire path replaces the first two boxes with `shots/<id>.json` →
`stills_to_clips.py` → `recordings_<id>/`, and the recorder with one TTS take →
`picturelock split-take`. The skill walks it step by step.

## Quick start

### picturelock (CLI)

Requires Python 3.14+, [uv](https://github.com/astral-sh/uv), and ffmpeg 7+ on PATH
(a build with libass and drawtext for captions and cards).

```bash
cd picturelock
uv sync
uv run picturelock --help
uv run picturelock run --input ./recordings --output ./build
uv run pytest
```

Subcommands: `run · concat · keyframes · script · zoom · split-take · mix-audio ·
transcribe · loudnorm · emit-srt · combine-srts · burn-subtitles · assemble · cover ·
thumbnail · diagram · mascot · gallery {search,fetch-commons,add-commons,use,credits,stats}`.
Every stage is idempotent: it skips when its output exists and its inputs are unchanged.

`transcribe` and `split-take` call Whisper through a Susurro gateway; they read the key
from the environment (see `.claude/rules/security.md`). Everything else runs offline.

### Calls and video calls (`/llamada`)

The same checkout listens to a live call. The `llamada` skill (`.claude/skills/llamada/SKILL.md`)
reads Google Meet or Teams live captions from a debug Chrome, shows each sentence as it closes,
and when someone asks you a question it hands you one short line to say. The caption readers
live in [susurro](https://github.com/BernardUriza/susurro) (`escucha/meet_captions.mjs`, plain
Node, no install); clone it next to this repo. For a call app without captions, `audiotee/`
records the Mac's system audio to transcribe afterwards: ask the other side first.

### recorder (web app)

Requires Node 18+.

```bash
cd recorder
npm install
npm run dev
# open http://localhost:3670
```

### autorecorder (CLI)

```bash
cd autorecorder
uv sync
uv run autorecorder list-clips
uv run autorecorder run --all --keep-alive
```

## Hard-learned rules baked in

- **Cap atempo at 1.5×.** Beyond that, voice sounds urgent. Freeze-frames buy time
  instead (`mix-audio` does this automatically).
- **Captions from the SCRIPT text, not the Whisper transcript.** Whisper supplies word
  timing only.
- **Pacing target: ~2.5 words/sec.** The recorder flags over-budget phrases.
- **IndexedDB autosave survives refresh.** No save button by design.
- **Multi-file recorder build only.** Inline `<script>` breaks strict-CSP hosting.
- **Stopping the recording must never kill the live process** (autorecorder). ffmpeg
  capture and browser teardown are separate operations; use `--keep-alive`.
- **Diagnose the technical blocker before iterating on content.** A tooling bug that
  looks like a content problem loops forever.

## Layout

```
picturelock/                  (this repository)
├── README.md · AGENTS.md · CLAUDE.md · GUIDE.md
├── .claude/
│   ├── skills/satirical-tiktok/   SKILL.md + scripts/ (stills_to_clips, regrid, retempo,
│   │                               render_target, verify_render, receipt cards, ...)
│   ├── hooks/                guardrails the agent runs under (asset boundary, disk space,
│   │                         inserts before the voice take, memes, scheduled publishing)
│   ├── rules/security.md     where secrets come from (never the repo)
│   └── backlog/              build-later items
├── picturelock/
│   ├── src/picturelock/      the CLI (see picturelock/README.md for the module map)
│   ├── tests/
│   ├── gen-srt.mjs · gen-script-draft.mjs · gen-voiceover-tts.mjs · auto-video.mjs
│   ├── fonts/                OFL fonts used by cards and captions
│   └── tapes/pa-01/          a tutorial episode rendered with VHS tapes
├── recorder/                 React + Vite per-phrase voice recorder
├── autorecorder/             Playwright + ffmpeg screen recorder
├── audiotee/                 vendored Swift tool: capture the Mac's system audio
└── assets/music/CREDITS.md
```

Per-video content files (`script-<id>.js`, `shots/<id>.json`, `cards/<id>.json`,
`music/<id>.json`, `diagrams/<id>-*.json`, descriptions, credits), renders, recordings,
voice bundles and the image gallery are git-ignored here: they belong to each channel,
not to the tool.

## License

MIT — see [`LICENSE`](LICENSE). Bundled fonts are under the SIL Open Font License
(`picturelock/fonts/OFL-*.txt`); vendored three.js is MIT.
