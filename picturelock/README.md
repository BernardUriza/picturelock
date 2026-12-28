# picturelock

Picture-locked voiceover pipeline: silent clips in, narrated, mastered, captioned video out.

Concatenate silent clips, extract keyframes, draft a timestamped script, cut one voice
take into phrases, mix the voice onto the locked picture (atempo ≤ 1.5×, freeze-frames),
master the loudness, burn captions, render covers, diagrams and the talking mascot.

## What lives in this directory

This directory is **one tool plus the content of every video it made**. Read it as two layers:

| Layer | Paths |
|---|---|
| **The tool** | `src/picturelock/` (the CLI), `tests/`, `pyproject.toml`, `uv.lock`, the helper scripts `gen-srt.mjs`, `gen-script-draft.mjs`, `gen-voiceover-tts.mjs`, `auto-video.mjs`, brand assets in `fonts/` and `mascot/` |
| **Per-video content**, keyed by `<id>` | `script-<id>.js`, `shots/<id>.json`, `cards/<id>.json`, `music/<id>.json`, `diagrams/<id>-*.json`, `credits-<id>.md`, `description-<id>[-youtube].md`; and the ignored working dirs `recordings_<id>/`, `voiceover/<id>-demo/`, `build_<id>/`. The research behind it (`sources-<id>.md`) lives in `../corpus/casos/<tema>/` since 2026-10-28 |
| **Private library** | `gallery/` (ignored): every image ever fetched, with author and licence, indexed by `picturelock gallery` |

**[`VIDEOS.md`](VIDEOS.md) is the index**: every `<id>`, what each file in its set is for, and
where each video stands. The unsuffixed `recordings/` + `build/` belong to the original
screencast demo (`activist`).

### Module map (`src/picturelock/`)

| Module | Role |
|---|---|
| `cli.py` | typer entry; every subcommand is wired here (`picturelock --help`) |
| `pipeline.py`, `context.py`, `stages/` | the idempotent `run` chain: discover → concat → zoom → keyframes → script |
| `detectors/` | keyframe strategies: `scene_change` (with `--scene-threshold`), `fixed_interval` |
| `ffmpeg_runner.py` | ffmpeg invocation + the skip-when-unchanged idempotency rule |
| `zoom_config.py`, `zoom_filter.py` | smart punch-in zooms from `zoom_beats.yaml` |
| `split_take.py` | cut ONE continuous voice take into the per-phrase bundle by Whisper word timing |
| `transcribe.py` | Whisper via the Susurro gateway: word timing + QA similarity. Never a caption source |
| `mix_audio.py` | voice onto picture: atempo, freeze-frames, inserts, music bed ducking, SFX bus, script-text SRT |
| `loudnorm.py` | two-pass EBU R128 mastering (-14 LUFS / -1.5 dBTP, peak verified after AAC) |
| `srt_tools.py`, `burn_subtitles.py`, `assemble.py` | captions, the vertical/16:9 renders with cards and hook, demo assembly |
| `cover.py`, `thumbnail.py` | Shorts cover frame; series thumbnail in the 3:4 grid band |
| `diagram.py` | animated explainer diagrams, a whole number of beats |
| `mascot.py`, `mascot_motion.py` | the PlusvalíaLeaks cat: sprite swap lip-sync, idle motion, reacts to receipts. `--character parraleak` stages the budgie instead |
| `parrot.py` | the budgie: cutout rig, beak on the heard words; `picturelock parrot` renders it alone |
| `gallery.py` | the private image library: search, fetch from Commons, record use, credits |

## Requirements

- Python 3.14+
- ffmpeg on PATH
- [uv](https://github.com/astral-sh/uv) for dependency management

## Install

```bash
cd picturelock
uv sync
```

## Usage (the `run` pipeline for silent screencast clips)

The satire path (stills → clips → one Arbor take → mix → cat → captions) is documented
step by step in `.claude/skills/satirical-tiktok/SKILL.md`; the subcommands it uses are
listed in the root `README.md`.

### One-shot pipeline

```bash
# Drop your silent MP4s in ./recordings/ with sortable prefixes:
#   01-intro.mp4
#   02-feature.mp4
#   03-wrap.mp4
#   ...

uv run picturelock run --input ./recordings/ --output ./build/
```

Outputs:

```
build/
├── trimmed.mp4              # concatenated final video
├── keyframes/
│   ├── 0001_01-intro_00-00.png
│   ├── 0002_01-intro_00-04.png
│   ├── 0003_02-feature_00-18.png
│   └── ...
├── cut_log.txt              # segment table with timestamps
└── voiceover_script.md      # markdown VO script with [TIME] markers
```

### Per-stage subcommands

```bash
uv run picturelock concat   --input ./recordings/ --output ./build/
uv run picturelock keyframes --output ./build/ --detector scene_change
uv run picturelock script   --output ./build/
```

### Resume from a stage

```bash
uv run picturelock run --input ./recordings/ --output ./build/ --from keyframes
```

### Smooth punch-in zooms (optional)

Drop a `zoom_beats.yaml` in `./build/` (or in the input recordings folder)
and the pipeline produces `trimmed_zoomed.mp4` with smooth ease-in / ease-out
punch-ins per beat. The original `trimmed.mp4` is never modified — it stays
the picture-locked master you record voiceover against.

```yaml
# zoom_beats.yaml — coordinate space is the final trimmed.mp4
version: 1
input_width: 1920
input_height: 1080
beats:
  - t0: 0          # beat start, seconds (global timeline)
    t1: 10
    zoom: 1.20     # peak zoom factor (1.0 = no zoom, max 3.0)
    cx: 1100       # target center X in input pixels
    cy: 350
    fade_in: 2.0   # smoothstep ease-in seconds (default 1.5)
    fade_out: 2.0
    label: "Drop a claim or source"   # appears as a cue in voiceover_script.md
  - t0: 10
    t1: 45
    zoom: 1.25
    cx: 570
    cy: 600
    label: "Live web research"
```

Run as part of the default pipeline (silent skip when no YAML is found):

```bash
uv run picturelock run --input ./recordings/ --output ./build/
```

Or standalone, on any video, no pipeline state required:

```bash
uv run picturelock zoom \
  --input ./build/trimmed.mp4 \
  --beats ./build/zoom_beats.yaml \
  --output ./build/trimmed_zoomed.mp4
```

Hard limits (validated up front, with actionable error messages):

- `zoom` ∈ [1.0, 3.0] — heavier zooms pixelate; re-record a tighter source instead.
- `fade_in + fade_out ≤ t1 - t0` — otherwise the ease curves would overlap.
- `0 ≤ cx ≤ input_width` and `0 ≤ cy ≤ input_height`.
- Beats must be in time order with no overlap.

When `zoom_beats.yaml` is present, `voiceover_script.md` also lists every
overlapping zoom beat per segment, so the narrator knows when the camera is
punching in and what's in focus. No text is ever burned onto the video — the
zooms are image-only, leaving the voiceover full freedom over the audio.

## Architecture

| Pattern | Where |
|---|---|
| Pipeline / Chain of Responsibility | `pipeline.py` runs `Stage.run(ctx)` in order |
| Strategy | `detectors/` — pluggable keyframe algorithms |
| Builder/Fluent | inside `ffmpeg_runner.py` for filter graphs |
| Context object | `PipelineContext` carries `clips`, `keyframes`, paths |
| Idempotency | `ffmpeg_runner` skips when output exists and inputs unchanged |

### Stages

1. **Discover** — list MP4s in input_dir, sorted alphabetically. Probe each via `ffprobe` for duration.
2. **Concat** — `ffmpeg -f concat` demuxer with stream copy (no re-encoding).
3. **Zoom** *(optional)* — applies smooth punch-in zooms per `zoom_beats.yaml`, producing `trimmed_zoomed.mp4`. Skips silently when no YAML is found.
4. **Keyframes** — pluggable detector. Default `scene_change` uses ffmpeg's `select='gt(scene,0.4)'`. Alternative `fixed_interval` samples every N seconds.
5. **Script** — generates `cut_log.txt` (segment table) and `voiceover_script.md` (markdown with `[TIME 00:00 - 00:18]` markers above each section, with placeholders for narration). When `zoom_beats.yaml` is present, also lists zoom cues per segment so the narrator knows the on-screen focus.

## Why this exists

Recording video and narrating at the same time is hard for non-pros — you fumble lines, can't pause to think, and post-editing kills the day. Picture-locked VO splits the work:

1. Record visuals only (silent), one short clip per demo beat. Re-record any clip cheaply.
2. Run picturelock to assemble the video and get exact timings.
3. Read a script (written against real timings) into a mic. One take, full focus on voice.

This trades "record once, done" for "two passes that each take 20% of the effort and 100% of the quality."
