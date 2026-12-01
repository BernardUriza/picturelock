# CLAUDE.md — videopipe

Project context for Claude Code. Read `README.md` first — this file covers
the **working agreement** (how to operate inside the repo), not the product.
For a linear "create a video from scratch" walkthrough, see `GUIDE.md`.

## What this is, in one line

A two-pass workflow that lets you **record visuals first and voice second**,
so you never have to nail both in a single take. README has the long
version, the workflow diagram, and the rationale.

## Three sub-projects, one shared workflow

| Dir | Stack | When to touch |
|---|---|---|
| `autorecorder/` | Python 3.14 + `uv` + Playwright + ffmpeg | Driving the live product through demo clips while ffmpeg records the screen (produces the silent MP4s picturelock then processes) |
| `picturelock/` | Python 3.14 + `uv` + ffmpeg + Whisper via Susurro Gateway (`escucha`) | Anything that produces video, keyframes, SRT, or runs Whisper |
| `recorder/`    | React 19 + Vite + Tailwind v4 | Anything about the in-browser recording UX |

They communicate via files, not APIs: picturelock writes `voiceover_script.md`
+ `trimmed.mp4` → a human drafts `recorder/src/voiceover/script-<clip-id>.js`
→ recorder produces `voiceover-<clip-id>.zip` → `picturelock mix-audio` glues
it all together. **Keep the boundary clean:** picturelock stays a pure CLI,
recorder stays a pure browser app. Don't add server endpoints between them.

### Music, beats and sound effects come from unborn.app — never built here

Anything musical — background music, beat grids, SFX (whooshes, hits, risers,
UI cues) — is produced by the **unborn.app pipeline**
(`~/Documents/unborn-songmaker`, `github.com/BernardUriza/unborn-songmaker`), and
videopipe consumes its output. Bernard's explicit decision, 2026-10-06.

- **Music bed** = an unborn *sculpture*: `python cli.py sculpture specs/<x>.json`
  → `out/<x>.mp3`. **SFX** = an unborn *cue*: `python cli.py cue <name>` →
  `out/<name>.mp3`. New sounds get authored there (spec / soundbank), not here.
- **Beats are KNOWN, not detected.** The grid comes from the sculpture spec
  (`tempo`, `ticks_per_beat`, `beats_per_bar`), so cut points snap to that grid.
  No beat-tracking library (librosa, madmom, aubio, essentia, beat-this) and no
  downloaded "royalty-free" tracks or SFX packs in videopipe.
- **Same file boundary as the rest:** unborn hands over `.mp3` + its spec JSON;
  picturelock only places and mixes them (ducks the bed under the voice, then
  `loudnorm` the final mix). No server, no import of unborn's Python package.
- **Wired:** `picturelock mix-audio --music <bed.mp3> [--music-below-voice 20]` lays
  the bed under the voice (sidechain-ducked, trimmed + faded to the timeline).
  SFX on cuts are a SECOND sculpture on the same grid (`music_from_shots.py
  --sfx-out`), so they stay on the beats by construction, mixed with `mix-audio
  --sfx` on their own un-ducked bus (inside the bed they were ducked to
  inaudible). A per-video sculpture spec may live
  with the video (`picturelock/music/<id>.json`) and is rendered by unborn's
  CLI; new voices/instruments are authored in unborn itself. The rendered mp3
  is derived — never committed.
- **Pick a tempo whose beat is a whole number of video frames** (30 fps:
  72 BPM = 25 frames, 100 BPM = 18 frames). 96 BPM = 18.75 frames, so every cut
  rounds and the drift accumulates.

Enforced by `.claude/hooks/assets-boundary.py` (PreToolUse), which blocks
adding a beat-tracking library or fetching stock music/SFX.

### Images: research wide, keep everything in the gallery

Bernard's decision, 2026-10-06: image research goes through **`/histerical-search`**
— fan out across themes and sources and bring back MANY candidates, not the one
per shot a video needs. Everything fetched lands in the **private local gallery**
(`picturelock/gallery/`, gitignored; Bernard's creator library on this Mac). A
video may use ~30% of a batch; the rest is the point — each video makes the next
one faster.

- **Search the gallery FIRST:** `uv run picturelock gallery search "<terms>" --min-height 1800`.
  Only go to the web for what it lacks.
- **Fetch into it, never to a scratch dir:** `gallery fetch-commons "<query>" --limit 20`
  keeps every usable hit (height >= 1800 by default, enough to crop a full-screen
  vertical frame) with author + licence captured; `gallery add-commons "<File title>"`
  for a specific pick. Tag with the topic (`--tags`).
- **Close the loop:** `gallery use <ids> --video <clip-id>` after rendering, and
  `gallery credits <ids>` for the video's credits file.
- Two sources, two regimes (Bernard, 2026-10-29). **Gallery stills** come only from sources
  whose licence is captured per image (Wikimedia Commons today). **B-roll** is anything
  public on the web — a YouTube video, a Facebook reel, a Google Maps photo — used like a
  politician's clip: downloaded to the video's private folder, cut, and run with the credit
  burned on screen (channel/author · platform · date). No capturable licence is needed for
  b-roll; never discard a source Bernard hands over for lack of one. Aerial and street footage of a place comes first from independent creators (drone, walks, residents) on YouTube, not from one newscast (Bernard, 2026-11-16: «no dependas solamente de N+»); `.claude/rules/private/fondo-de-lamina-sin-letras.md`. Images are illustrative
  in both regimes — never imply a pictured person, place or company did what the narration
  denounces; a listing or a realtor's video is labelled «Ilustración» and never shows price,
  agent or anything that identifies a private person.

Enforced by the same hook: curl/wget from Wikimedia's file hosts to anywhere but
`picturelock/gallery/` is blocked.

## Run locally

### picturelock (CLI)

```bash
cd picturelock
uv sync
uv run picturelock run --input ./recordings/ --output ./build/
```

Subcommands (each is idempotent — safe to re-run):
`run · concat · keyframes · script · mix-audio · transcribe · split-take · loudnorm · burn-subtitles · assemble`

Resume from a stage: `uv run picturelock run --from keyframes`.

### recorder (web app)

```bash
cd recorder
npm install
npm run dev
# http://localhost:3670/
```

## Conventions

- **`uv`, not pip/poetry.** `pyproject.toml` is canonical; `uv.lock` is
  committed. Don't introduce a competing lockfile.
- **Python 3.14+** — yes, really. New syntax (e.g. PEP 695 generics) is fine.
- **Idempotent stages.** Every picturelock stage skips when its output
  exists and inputs are unchanged (see `ffmpeg_runner.py` for the pattern).
  Don't undo that in a refactor — re-running is a load-bearing UX promise.
- **No inline scripts in the recorder build.** Strict-CSP iframe hosting
  blows up otherwise. `vite build` already emits external `./assets/*.js`;
  don't add `<script>…</script>` to `index.html`.
- **Tailwind v4** (`@import "tailwindcss"`, not the v3 JS config). Theme is
  minimal: `graphite-*` (neutrals) + `primary-*` (accents).
- **React 19** + react-router v6.

## Hard-learned rules baked into the workflow

These come from real demo sessions. Don't ignore them silently when
refactoring or generating new code:

1. **`atempo` is capped at 1.5×.** Faster reads as "panic". Use freeze-
   frames to buy time instead — `mix_audio.py` does this automatically when
   the voiceover runs longer than the video segment.
2. **Build SRT from the SCRIPT, not Whisper.** Whisper mishears proper nouns
   ("nginx" → "engine X", "Grafana" → "graph on a"). Use `gen-srt.mjs <manifest>`
   on the recorded manifest. `picturelock transcribe` is for **QA / similarity
   scoring**, NOT a subtitle source. The one sanctioned use of Whisper in
   captions is **timing**: `mix-audio` cuts the SCRIPT text into chunks and
   times them with Whisper's word timestamps, matched by count, never by string.
   That only works if Whisper hears the right language: never pin `en` on
   non-English narration (it returns gibberish with the wrong word count).
   `transcribe` detects the language once per bundle.
3. **~2.5 words/sec pacing target.** Newscaster pace (4+ wps) sounds rushed.
   The recorder UI flags over-budget phrases — surface that signal, don't
   silence it.
4. **IndexedDB autosave is the safety net.** Don't add a "save" button —
   every blob writes the moment recording stops. A refresh restores state
   by design.
5. **Stopping the RECORDING must never kill the PROCESS (autorecorder).**
   Ending the ffmpeg capture and tearing down the browser are SEPARATE
   operations — never couple them. A long async turn (an agentic product
   that researches/streams for 180–400s before the final state renders) can
   easily outrun the capture window; if tearing down the recorder also closes
   the browser, that in-flight turn is cancelled and the rendered payoff
   vanishes, uncapturable. It's worst when the operator steps away and comes
   back to dead tabs of turns that no longer exist. Use `autorecorder run
   --keep-alive`: ffmpeg stops at the end of the capture window, but the page
   (and its live turn) stays alive ~15 min so a long turn's payoff can be
   watched and captured. A clip's `run(page)` decides what to wait for — a
   bounded live-process window, or the full-turn payoff — but neither shape
   may couple "recording stopped" to "browser closed".
6. **Diagnose the technical blocker BEFORE iterating on content.** A real
   demo session burned ~2 days in a dead loop — re-record → add features →
   ask permission for everything → re-record — chasing a "perfect" clip,
   when the actual blocker was rule #5 (the browser dying mid-turn), not the
   take or the content. When a clip "keeps failing" or "takes too long",
   first check whether the harness is killing the process out from under the
   turn. A tooling bug masquerading as a content problem will loop forever.
7. **Every video carries politician inserts AND at least one animated diagram.**
   ≥3 verified inserts in `sources-<id>.md` (Bernard, 2026-10-18) and ≥1
   `picturelock diagram` spec (`diagrams/<id>-*.json`, skill §2c: flow · versus ·
   bars · bandos · presa3d) referenced as `"video"` in `shots/<id>.json` (Bernard,
   2026-10-29: «así como cada video lleva clips también haz diagramas»). Both are
   requirements before the Arbor take, enforced by
   `.claude/hooks/insertos-antes-de-la-toma.py`, not extras to add if time allows.

## When to invoke what

| Goal | Command |
|---|---|
| **A whole satirical TikTok for PlusvalíaLeaks** (facts → script → stills → music → Arbor → mix → upload) | skill `satirical-tiktok` (`.claude/skills/satirical-tiktok/SKILL.md` + its `scripts/`) — don't rebuild the steps inline |
| Reassemble silent video after re-shooting one clip | `picturelock run` (idempotent — skips unchanged) |
| Re-extract keyframes with a different detector | `picturelock keyframes --detector scene_change\|fixed_interval` |
| Re-draft the timestamped script after recutting | `picturelock script` |
| Mix recorded voiceover onto the silent video | `picturelock transcribe` (word timing) then `picturelock mix-audio [--words-per-chunk 3]` |
| Master the audio (always, before delivery) | `picturelock loudnorm` (-14 LUFS / -1.5 dBTP, peak verified post-AAC) |
| Phone / TikTok render | `picturelock burn-subtitles --tiktok-mode [--layout fill\|fit] [--card "TEXT@START"]` (fill = full screen, default) |
| Soft transitions between clips | `picturelock run --transition fade` (timeline preserved) |
| Cut ONE continuous take (better intonation) into the phrase bundle | `picturelock split-take --take take.mp3 --phrases phrases.json -o voiceover/<id>` |
| Find / fetch images for a video | `picturelock gallery search "<terms>"` first, then `gallery fetch-commons "<query>" --limit 20` (private, gitignored) |
| Real clip of a politician inside the video (insert) | shot with `"clip": {src, from}` → `stills_to_clips.py` → `mix-audio --inserts recordings_<id>/inserts.json` (skill §2b) |
| A tutorial of a screen (captions must not cover it) | `picturelock burn-subtitles ... --band 0A1630`: 1920x1080, the whole picture above a plain band with white captions; music and click sounds from `tutorial_music.py <clip>.events.json` |
| Mid-video title card | `picturelock burn-subtitles ... --card "TEXT@START[+SECONDS]"` |
| Series cover / TikTok thumbnail | `picturelock thumbnail --video build_<id>/<id>-mastered.mp4 --at 3 --title "<CASO>" --stat "<dato verificado>" --stat-caption "<qué · cuándo>" -o build_<id>/<id>-cover.jpg` (use the MASTERED video — the TikTok render has burned captions; text sits in the 3:4 band the profile grid shows) |
| Verify the voice matches the script | `picturelock transcribe` (Whisper similarity report) |
| After QA, show the recorder only the phrases to redo (rest in «Archivadas») | `picturelock qa-to-recorder --voiceover voiceover/<id> --clip <id> --redo 2 --redo 17 [--why "2=…"]` → `recorder/src/voiceover/qa/<id>.json` (spelling-only REVIEWs are not redos) |
| Produce clean subtitles | `node picturelock/gen-srt.mjs <manifest> <out.srt>` |
| Add a new clip to the recorder UI | edit `recorder/src/voiceover/scripts-registry.js` + add `script-<id>.js` |

## Adding a new clip (the README has the full walkthrough)

1. Drop silent MP4 in `picturelock/recordings/` with a sortable prefix (`07-foo.mp4`).
2. `uv run picturelock run` → produces `build/trimmed.mp4` + draft `voiceover_script.md`.
3. Create `recorder/src/voiceover/script-<id>.js` (template: `script-chromedebug.js`).
   Each phrase has `id`, `start`, `end` (seconds), `text`, optional `cue`.
4. Register it in `recorder/src/voiceover/scripts-registry.js`.
5. `npm run dev` → record at `/voiceover/record/<id>`.
6. `uv run picturelock mix-audio --video build/trimmed.mp4 --voiceover voiceover/<id> --output build/final.mp4`.

## Where to look first when investigating a bug

Three layers since 2026-10-28 (Bernard: «ya no es un videopipe… vamos haciendo corpus y
reportajes»). **`corpus/`** is the research by theme: `corpus/casos/<tema>/sources-<id>.md`
(the expediente: Verified / Fragile / Never + Inserts), `corpus/backlog.md` (leads without a
theme), `corpus/series/`, `corpus/fichas/` (see `corpus/README.md`). **`editorial/`** is how
the channel tells it: `comedy-brief.md`, `prompts/astra-guionista.md`, `drafts/<id>.md` (the
coagent's rounds). **`picturelock/`** is the tool plus each video's creation files, keyed by
`<id>` (`script-<id>.js`, `shots/<id>.json`, `cards/<id>.json`, `music/<id>.json`,
`description-<id>.md`, `credits-<id>.md`, and the ignored `recordings_<id>/`,
`voiceover/<id>-demo/`, `build_<id>/`). **`picturelock/VIDEOS.md`** indexes every id with
its status; read it before touching a video. The satire line's scripts live in
`.claude/skills/satirical-tiktok/scripts/`. Phase 2 (planned, `docs/decisions/2026-10-28-corpus-editorial.md`):
`videos/<id>/` one folder per video, `pipeline/` for the scripts, `canal/` for the channel output.

```
picturelock/src/picturelock/
├── cli.py              ← typer entry — every subcommand is wired here
├── pipeline.py         ← Stage orchestrator (Chain of Responsibility)
├── stages/             ← discover · concat · zoom · keyframes · script
├── detectors/          ← scene_change · fixed_interval (Strategy pattern)
├── ffmpeg_runner.py    ← idempotency + filter graph builder
├── split_take.py       ← ONE take → per-phrase bundle (Whisper word timing)
├── mix_audio.py        ← atempo + freeze-frame + inserts + music/SFX buses + script SRT
├── transcribe.py       ← Whisper QA via the Susurro Gateway (NOT a subtitle source)
├── loudnorm.py         ← -14 LUFS / -1.5 dBTP mastering
├── mascot.py / mascot_motion.py ← the talking cat
├── gallery.py          ← private image library (search · fetch-commons · use · credits)
├── cover.py / thumbnail.py / diagram.py
└── srt_tools.py / assemble.py / burn_subtitles.py

recorder/src/
├── App.jsx                       ← routes: `/` index, `/voiceover/record/:clipId`
└── voiceover/
    ├── VoiceoverRecorder.jsx     ← top-level state + script loading
    ├── PhraseCard.jsx            ← per-phrase record/play/approve UI
    ├── usePhraseRecorder.js      ← MediaRecorder hook
    ├── storage.js                ← IndexedDB persistence
    ├── scripts-registry.js       ← clip-id → script module map
    └── script-*.js               ← per-clip phrase data
```

Tests in `picturelock/tests/` — `uv run pytest` (configured in `pyproject.toml`).

## What NOT to do

- **Don't merge picturelock and recorder.** They're meant to be independently
  runnable — picturelock works without a browser, recorder works without
  Python. Keeping them split is a feature, not a coordination tax.
- **Don't replace `uv` with pip** in scripts, docs, or CI. The pinned
  `uv.lock` is the only thing that guarantees Whisper + ffmpeg integrations
  work the same on a clean clone.
- **Don't add a "regenerate everything" button.** Idempotency-per-stage IS
  the regenerate strategy. A nuke-and-rebuild flag invites bypassing the
  cache when something's actually broken.
- **Don't pipe Whisper output into the SRT builder.** See Hard-learned rule
  #2. The script is canonical, the transcript is QA.
- **Don't generate, detect or download music/SFX in videopipe.** That is
  unborn.app's job (see "Music, beats and sound effects" above).
