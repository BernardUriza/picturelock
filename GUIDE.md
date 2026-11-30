# GUIDE — Create a video from scratch

Task-oriented, copy-paste walkthrough: from "I want to make a screencast" to a
finished `final.mp4` with voiceover and subtitles. The [`README.md`](README.md)
explains *why* the pipeline is shaped this way; this file is the *how*, in order.

The whole idea is **two passes**: nail the visuals first (silent), then the
voice second (one phrase at a time). You never record both in one take.

---

## Prerequisites (once)

- **Python 3.14+** and [uv](https://github.com/astral-sh/uv)
- **ffmpeg** on PATH (`ffmpeg -version` should print)
- **Node 18+** (for the recorder web app)
- **Playwright** browsers — only if you use `autorecorder` to drive a live app:
  `cd autorecorder && uv sync && uv run playwright install chromium`

---

## Step 1 — Get silent clips into `picturelock/recordings/`

You have two ways to produce the silent footage. Either works; pick one.

### Option A — record manually (any screen recorder)

Export silent `.mp4`/`.mov` clips, one short clip per "beat" of the demo, and
drop them in `picturelock/recordings/` named so they **sort in playback order**:

```
picturelock/recordings/
├── 01-landing.mp4
├── 02-feature.mp4
└── 03-result.mp4
```

The numeric prefix is load-bearing — `concat` orders clips lexically.

### Option B — let `autorecorder` drive a live app and capture the screen

```bash
cd autorecorder
uv sync
uv run autorecorder list-clips                  # see the scripted demo clips
uv run autorecorder run --all --keep-alive      # ffmpeg records while Playwright drives
```

`--keep-alive` keeps a long agentic turn (180–400s) alive past the capture
window so its rendered payoff can still be watched/captured. **Stopping the
recording must never kill the live process** — that coupling is the #1 trap
(see CLAUDE.md rule #5). Outputs land as silent clips; move/point them at
`picturelock/recordings/`.

---

## Step 2 — Assemble + extract keyframes + draft the script

```bash
cd picturelock
uv sync
uv run picturelock run --input ./recordings --output ./build
```

This is **idempotent** — re-running skips unchanged stages, so re-shoot one clip
and re-run freely. It produces:

| Output | What it is |
|---|---|
| `build/trimmed.mp4` | concatenated silent master — **never mutated** downstream |
| `build/trimmed_zoomed.mp4` | optional smart-zoom master (only if `zoom_beats.yaml` exists) |
| `build/keyframes/*.png` | one frame per detected beat |
| `build/voiceover_script.md` | timestamped draft script + zoom cues |

Resume from a stage instead of redoing everything: `uv run picturelock run --from keyframes`.

**Transitions (optional):** `--transition fade --transition-seconds 0.25` joins
the clips with an xfade instead of hard cuts (any `ffmpeg -h filter=xfade`
name: `fade`, `smoothleft`, `slideup`, ...). The timeline does **not** shrink —
each clip still starts at its original offset, so script timestamps hold.
For short-form rhythm, vary clip lengths around ~3 s (e.g. 3.6 / 2.8 / 3.8)
rather than cutting faster: the one rigorous study we found (Dost & Huang 2026)
puts high-performing TikToks at a median of one cut per ~3 s, and faster pacing
*lowered* completion.

---

## Step 3 — Author the phrase script

The drafted `voiceover_script.md` is a starting point for a human. Turn it into
a recorder-readable script module:

1. Copy `recorder/src/voiceover/script-chromedebug.js` as a template to
   `recorder/src/voiceover/script-<clip-id>.js`.
2. Fill in the phrases. Each phrase is `{ id, start, end, text, cue? }` where
   `start`/`end` are seconds into the video.
3. Register the clip in `recorder/src/voiceover/scripts-registry.js` (map
   `<clip-id>` → the script module).

**Pacing target: ~2.5 words/sec.** Newscaster pace (4+ wps) sounds rushed. The
recorder UI flags phrases that are over-budget for their `end - start` window —
trust that signal and split or trim the phrase rather than reading faster.

---

## Step 4 — Record the voiceover, one phrase at a time

```bash
cd recorder
npm install
npm run dev
# open http://localhost:3670/voiceover/record/<clip-id>
```

For each phrase: record → stop → replay → if it sounds bad, re-record **just
that phrase**. Every take autosaves to IndexedDB the moment recording stops —
no save button, and a refresh restores your state by design. When all phrases
sound good, hit **Download bundle** → `voiceover-<clip-id>.zip`.

---

## Step 5 — Mix the voice onto the silent video

Unzip the bundle into `picturelock/voiceover/<clip-id>/`, then:

```bash
cd picturelock
# Optional but recommended first: word-level TIMING for the captions
uv run picturelock transcribe --voiceover ./voiceover/<clip-id>

uv run picturelock mix-audio \
  --video ./build/trimmed.mp4 \
  --voiceover ./voiceover/<clip-id> \
  --output ./build/narrated.mp4 [--words-per-chunk 3] \
  [--music ./music/<id>.mp3 [--music-below-voice 20]]

# Master loudness: two-pass EBU R128 to -14 LUFS / -1.5 dBTP
uv run picturelock loudnorm --video ./build/narrated.mp4 --output ./build/final.mp4
```

`mix-audio` also writes `narrated.srt`: the **script** text cut into chunks of
`--words-per-chunk` words (default 6; 3 for TikTok-style captions), timed with
the Whisper word timestamps `transcribe` left in the bundle (evenly spread when
they are missing). `transcribe` detects the language once for the whole bundle
(`--language es` to pin it).

`--music` takes a bed rendered by the **unborn.app** pipeline (see CLAUDE.md —
music, beats and SFX are never generated here): write a sculpture spec whose
tempo, bars and cut-beat hits match your clip lengths, render it with
`python cli.py sculpture <spec>` in `unborn-songmaker`, and pass the mp3. It is
sat 20 LU under the voice by default (measured against the narration, so any
bed lands at the same place), ducked further while the voice speaks, and
trimmed to the timeline.

**Better intonation: one take, then split.** A TTS voice reads with far better
prosody when it gets the whole script at once. Record ONE take (e.g. with the
ChatGPT "Arbor" voice via `server-bot/arbor-tts`, or any TTS), then cut it into
the bundle:

```bash
node -e 'import(require("path").resolve(process.argv[1])).then(m => console.log(JSON.stringify(Object.values(m)[0])))' \
  script-<id>.js > phrases.json
uv run picturelock split-take --take take.mp3 --phrases phrases.json -o voiceover/<id>
```

Boundaries are found by word count (Whisper timing, never Whisper text) and
cut in the middle of the boundary silence, so no word is split; the bundle
already carries word timing and a QA report, so no `transcribe` pass is needed.

**TTS takes can come back garbled** (the model is not deterministic). Read
`qa-report.md` after `transcribe`; re-synthesize only the bad lines with
`gen-voiceover-tts.mjs ... --only 5,6`, then `transcribe` again. `auto-video.mjs`
does this loop automatically (similarity < 0.5, up to 2 re-takes).

**Always run `loudnorm`.** A TTS mix lands around -26 LUFS, and no platform
turns quiet uploads up, so an unmastered short plays far quieter than the feed.
The true peak is verified on the *encoded* file — AAC can push it back over
the ceiling, and the stage corrects for that.

When a phrase's audio runs longer than its video segment, `mix-audio`
auto-speeds the audio (**atempo, capped at 1.5×** — faster reads as panic) and,
if still short, **extends the video with a freeze-frame** to buy time. You get
`build/final.mp4` with the voiceover laid in.

---

## Step 6 (optional) — QA and subtitles

```bash
# Whisper-based QA: does the recorded voice match the script? (similarity report)
uv run picturelock transcribe --voiceover ./voiceover/<clip-id>

# Clean subtitles — built from the SCRIPT text, NOT the Whisper transcript
node gen-srt.mjs <manifest.json> <out.srt>

# Burn the SRT into the video if you want hardcoded captions
uv run picturelock burn-subtitles --video build/final.mp4 -s final.srt -o build/final-subbed.mp4

# Phone / TikTok version: vertical canvas (default iPhone 16).
#   --layout fill (default): the picture covers the WHOLE screen, captions on it
#     just above TikTok's bottom UI. Render clips natively vertical (1178x2556)
#     from high-res sources so nothing is upscaled.
#   --layout fit: the whole source, never cropped, over a blurred copy of
#     itself, captions in the band below — for screen captures.
uv run picturelock burn-subtitles --video build/final.mp4 -s build/narrated.srt \
  -o build/final-tiktok.mp4 --tiktok-mode [--layout fill|fit] [--size iphone-16|1080x1920] \
  [--hook "..."] [--card "TEXT@START[+SECONDS]" ...]
```

**Breathe at both ends.** Start the first phrase a couple of beats in (picture +
music, no text) and leave the music a phrase after the last word, then fade out
— an ending on the last syllable feels cut. `mix-audio` keeps the lead-in
before the first phrase and the tail after the last one (it used to drop them).
For an intro that must stay under TikTok's 2 s hook window, put the hook on a
`--card` at the first phrase instead of `--hook` at 0 s.

`--card "TEXT@START[+SECONDS]"` (repeatable) adds the same boxed line mid-video,
e.g. `--card "¿Y qué más?@9.167+1.4"` to open a second act on a cut.
`--hook` shows a big boxed line centered on the content for the first 2 s
(`--hook-seconds`): TikTok's creative guidance puts the core message in the
first 3 s. It is the one deliberate overlay on the content.

**Caption TEXT comes from the script, never from Whisper.** Whisper mishears
proper nouns ("nginx" → "engine X", "Grafana" → "graph on a"). Whisper supplies
word *timing* only; `transcribe` is otherwise QA and similarity scoring.

**One command:** `node picturelock/auto-video.mjs <recordings> <build> --tiktok
--hook "..."` runs the whole chain (assemble → draft → TTS → transcribe → mix →
loudnorm → tiktok render).

---

## Re-shooting one clip later

Because every `picturelock` stage is idempotent, fixing one beat is cheap:

1. Replace just that clip in `picturelock/recordings/` (keep the same prefix).
2. `uv run picturelock run` — only the changed stages re-run.
3. Re-record only the affected phrases in the recorder (other takes persist in
   IndexedDB).
4. `uv run picturelock mix-audio …` again.

Do **not** reach for a "regenerate everything" flag — idempotency-per-stage *is*
the regenerate strategy.

---

## One-screen cheat sheet

```bash
# 1. silent clips → picturelock/recordings/   (manual export, or autorecorder run --all --keep-alive)
# 2. assemble
cd picturelock && uv sync && uv run picturelock run --input ./recordings --output ./build
# 3. author recorder/src/voiceover/script-<id>.js + register in scripts-registry.js
# 4. record
cd ../recorder && npm install && npm run dev      # http://localhost:3670/voiceover/record/<id>
# 5. unzip bundle → picturelock/voiceover/<id>/ , then mix
cd ../picturelock && uv run picturelock mix-audio --video ./build/trimmed.mp4 --voiceover ./voiceover/<id> --output ./build/final.mp4
# 6. (optional) QA + subtitles
uv run picturelock transcribe && node gen-srt.mjs <manifest.json> <out.srt>
```
