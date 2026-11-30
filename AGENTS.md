# AGENTS.md — videopipe

Universal agent brief. Read by Claude Code, Codex CLI, Cursor, Aider, Gemini
CLI, Copilot, Windsurf, Amazon Q, and any agent that honors the `AGENTS.md`
convention. Claude-specific working notes live in `CLAUDE.md`; product docs
live in `README.md`. This file is the **spec of the layer**.

## What videopipe is (to an agent)

videopipe is not an app you launch — it's an **agent-operable layer for making
narrated screencast videos**. Three CLI/web tools communicate **through files,
not APIs**. An agent drives the layer end-to-end and generates whatever
ephemeral interface a step needs (the voice recorder was the first such
generated UI — co-created on demand, not a fixed product).

The toolchain is meant to be **extended in-flight**: features like the smart
zoom and the `--keep-alive` autorecorder were added while a real demo was being
recorded. Preserve that property — keep the file contracts clean so the layer
can grow without breaking running workflows.

## The three tools (project graph)

| Dir | Stack | Role |
|---|---|---|
| `autorecorder/` | Python 3.14 + uv + Playwright + ffmpeg | Drives the live product through demo clips while ffmpeg records the screen → silent MP4s |
| `picturelock/` | Python 3.14 + uv + ffmpeg + Whisper via Susurro Gateway (escucha) | Anything producing video, keyframes, SRT, zoom, or Whisper |
| `recorder/` | React 19 + Vite + Tailwind v4 | In-browser per-phrase voiceover recording UX |

## The file contracts (the "API" between tools)

This is how the tools talk — keep these machine-readable and stable:

```
autorecorder → silent .mp4 clips        (into picturelock/recordings/, sortable prefix NN-name.mp4)
picturelock  → build/trimmed.mp4        (concatenated master — NEVER mutated in place)
             → build/trimmed_zoomed.mp4 (optional, when zoom_beats.yaml present)
             → build/keyframes/*.png
             → build/voiceover_script.md (timestamped draft + zoom cues)
picturelock  → build/voiceover_script.md  (segments + keyframes + zoom cues)
gen-script-draft.mjs → recorder/src/voiceover/script-<clip-id>.js  (phrase data,
             drafted by Claude w/ vision on the keyframes — replaces the human
             who used to write narration)
INTERCHANGEABLE PRODUCERS of the voiceover bundle (manifest.json + phrase-NN.*):
  recorder (web UI)        → voiceover-<clip-id>.zip   (real human voice)
  gen-voiceover-tts.mjs    → voiceover/<clip-id>/      (synthetic, OpenAI onyx)
picturelock  → build/final.mp4           (mix-audio: atempo ≤1.5x + freeze-frame + amix)
gen-srt.mjs  → clean .srt  (built from SCRIPT text, NOT Whisper)
```

## The second producer line: PlusvalíaLeaks (the main use since 2026-10)

Same contracts, different inputs. One video = one `<id>`; its whole file set lives in
`picturelock/` keyed by that id (the index and the meaning of each file:
`picturelock/VIDEOS.md`). The line, step by step with its scripts, is the skill
`.claude/skills/satirical-tiktok/SKILL.md`; do not rebuild its steps inline.

```
corpus/casos/<tema>/sources-<id>.md   fact base (Verified / Fragile / Never + Inserts table) ← Claude, receipts (corpus/README.md)
script-<id>.js         phrases on the 72 BPM grid (start/end multiples of 0.8333) ← ChatGPT coagent drafts (GPT-6 Astra Medium), Claude audits
shots/<id>.json        shot list (gallery stills, politician clips, diagrams, receipt cards), beats per shot
  → stills_to_clips.py → recordings_<id>/ (silent clips + inserts.json)           [ignored]
music/<id>.json        unborn sculpture spec on the same grid → unborn renders music/<id>.mp3 [ignored]
arbor_take.sh          ONE Arbor take of the whole script
  → picturelock split-take → voiceover/<id>-demo/ (manifest.json + phrase-NN.*)   [ignored]
picturelock mix-audio → loudnorm → mascot → render_target.py (cards/<id>.json)
  → build_<id>/<id>-youtube.mp4 | <id>-tiktok.mp4 + cover                        [ignored]
description-<id>-youtube.md · credits-<id>.md                                     ← upload text
```

Two PreToolUse hooks guard this line: `assets-boundary.py` (no music/SFX/stock made or
fetched here; images only into `gallery/`) and `insertos-antes-de-la-toma.py` (no voice
take until `sources-<id>.md` has verified politician inserts).

## Canonical commands

```bash
# picturelock (CLI) — idempotent per stage, safe to re-run
cd picturelock && uv sync
uv run picturelock run --input ./recordings --output ./build   # full pipeline
uv run picturelock run --from keyframes                         # resume from a stage
uv run picturelock zoom --input build/trimmed.mp4 --beats zoom_beats.yaml --output build/zoomed.mp4
uv run pytest                                                   # tests

# recorder (web app) — human-voice producer of the voiceover bundle
cd recorder && npm install && npm run dev                       # http://localhost:3670/

# synthetic-voice producer (agent path) — emits the SAME bundle as the recorder
OPENAI_API_KEY=sk-... node picturelock/gen-voiceover-tts.mjs \
  recorder/src/voiceover/script-<clip-id>.js voiceover/<clip-id>/
node picturelock/gen-voiceover-tts.mjs <script.js> <out-dir> --dry-run  # offline silence, validates the pipeline

# ONE COMMAND — recordings/ to narrated final.mp4 (the single agent entry point):
node picturelock/auto-video.mjs recordings/ build/ --clip-id <id>        # real (needs both keys)
node picturelock/auto-video.mjs recordings/ build/ --dry-run             # whole chain offline, no keys

# ...which is shorthand for the FULL chain below (each step is its own tool):
autorecorder run --all                                                  # → silent clips
picturelock run --input recordings --output build                       # → voiceover_script.md
ANTHROPIC_API_KEY=... node picturelock/gen-script-draft.mjs \
  build/voiceover_script.md recorder/src/voiceover/script-<id>.js       # → drafted phrases (vision)
OPENAI_API_KEY=... node picturelock/gen-voiceover-tts.mjs \
  recorder/src/voiceover/script-<id>.js voiceover/<id>/                  # → synthetic voiceover
picturelock mix-audio --video build/trimmed.mp4 \
  --voiceover voiceover/<id> --output build/final.mp4                    # → final.mp4 + srt
# append --dry-run to both gen-*.mjs to dry-run the whole chain offline.

# autorecorder
cd autorecorder && uv sync
uv run autorecorder run --keep-alive                            # capture stays alive past the clip
```

Subcommands: `run · concat · keyframes · script · zoom · split-take · mix-audio · transcribe ·
loudnorm · emit-srt · combine-srts · burn-subtitles · assemble · cover · thumbnail · diagram ·
mascot · gallery {search,fetch-commons,add-commons,use,credits,stats}` (`picturelock --help`).

## Boundaries — do NOT

- **Don't merge picturelock and recorder.** The CLI-first / file-contract split
  IS the architecture that makes the agent-layer possible. Independent
  runnability is a feature.
- **Don't add server endpoints between picturelock and recorder.** They
  communicate by files on purpose.
- **Don't break per-stage idempotency.** Every stage skips when its output
  exists and inputs are unchanged. Re-running is a load-bearing promise — no
  "regenerate everything" button.
- **Don't mutate `trimmed.mp4` in place.** It's the picture-locked master.
  Derived cuts (zoom, final) are new files.
- **Don't pipe Whisper output into the SRT builder.** Script text is canonical;
  the transcript is QA only.
- **Don't replace `uv` with pip/poetry.** `uv.lock` is committed and canonical.
- **Don't inline `<script>` in the recorder build.** Strict-CSP hosting breaks;
  `vite build` emits external `./assets/*.js`.
- **Don't commit heavy media** (`build*/`, `staging/`, `*.mp4`, music) — see
  `.gitignore`. Idempotency is the regenerate strategy.

## Hard-learned rules (from real demo sessions)

1. `atempo` capped at 1.5× — beyond that reads as panic; use freeze-frames.
2. Build SRT from the SCRIPT, not Whisper (Whisper mishears proper nouns).
3. ~2.5 words/sec pacing; the recorder flags over-budget phrases — surface it.
4. IndexedDB autosave is the safety net — no "save" button; refresh restores.
5. **Stopping the RECORDING must never kill the PROCESS** (autorecorder). ffmpeg
   capture and browser teardown are separate ops; use `--keep-alive`.
6. Diagnose the technical blocker BEFORE iterating on content — a tooling bug
   masquerading as a content problem loops forever.

## Where to look first

- `picturelock/VIDEOS.md` — every video id, its file set, its status
- `picturelock/README.md` — module map of the CLI
- `picturelock/src/picturelock/cli.py` — every subcommand wired here
- `picturelock/src/picturelock/pipeline.py` + `stages/` + `detectors/` — the `run` chain
- `picturelock/src/picturelock/mix_audio.py` / `split_take.py` / `mascot.py` / `gallery.py` — the satire line's core
- `.claude/skills/satirical-tiktok/SKILL.md` + `scripts/` — the satire line, step by step
- `recorder/src/voiceover/` — recorder UI, scripts-registry, storage
- `docs/decisions/` — dated decisions (platform, format)
- `CLAUDE.md` — Claude-specific working agreement + rules learned from real sessions
