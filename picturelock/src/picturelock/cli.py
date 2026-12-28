from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

if sys.platform == "win32":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

from picturelock.assemble import assemble_videos
from picturelock.burn_subtitles import (
    DEFAULT_DEVICE, DEFAULT_HOOK_SECONDS, DEVICE_SIZES, LANDSCAPE, TARGETS, burn_subtitles,
    LAYOUTS, band_canvas, parse_card, parse_cover, tiktok_canvas, youtube_canvas,
)
from picturelock.context import PipelineContext
from picturelock.ffmpeg_runner import probe_duration
from picturelock.loudnorm import LoudnessTarget, loudnorm, measure_loudness
from picturelock.mix_audio import (
    DEFAULT_MUSIC_BELOW_VOICE, DEFAULT_SFX_BELOW_VOICE, WORDS_PER_CHUNK, emit_srt_for_voiceover,
    load_inserts, mix_audio,
)
from picturelock.pipeline import Pipeline
from picturelock import gallery
from picturelock.split_take import load_phrases, split_take
from picturelock.srt_tools import combine_srts_for_concat
from picturelock.transcribe import transcribe_voiceover, verdict
from picturelock.stages import (
    ConcatStage,
    DiscoverStage,
    KeyframesStage,
    ScriptStage,
)

app = typer.Typer(
    help="Picture-locked voiceover pipeline for silent screencast clips.",
    no_args_is_help=True,
)
console = Console()


InputOpt = Annotated[
    Path,
    typer.Option(
        "--input", "-i",
        help="Folder containing input .mp4 clips (sorted alphabetically).",
        exists=True, file_okay=False, dir_okay=True,
    ),
]
OutputOpt = Annotated[
    Path,
    typer.Option(
        "--output", "-o",
        help="Folder to write trimmed.mp4, keyframes/, cut_log.txt, voiceover_script.md.",
    ),
]
TransitionOpt = Annotated[
    str | None,
    typer.Option(
        "--transition",
        help="xfade transition between clips (fade, smoothleft, slideup, "
        "circleopen, ... see `ffmpeg -h filter=xfade`). Timeline is preserved. "
        "Default: hard cuts (stream-copy when clips match).",
    ),
]
TransitionSecondsOpt = Annotated[
    float,
    typer.Option("--transition-seconds", min=0.05, help="Transition length."),
]
DetectorOpt = Annotated[
    str,
    typer.Option(
        "--detector",
        help="Keyframe detector strategy: 'scene_change' or 'fixed_interval'.",
    ),
]
# A UI screen recording scores 0.03-0.06 per change, far under the 0.4 a camera cut does.
SceneThresholdOpt = Annotated[
    float,
    typer.Option(
        "--scene-threshold",
        help="scene_change cutoff (0-1). 0.4 for edited video; ~0.03 for screen recordings.",
    ),
]


def _summary(ctx: PipelineContext) -> None:
    table = Table(title="picturelock summary")
    table.add_column("step")
    table.add_column("result")
    for line in ctx.log_lines:
        if ":" in line and not line.startswith("  "):
            step, result = line.split(":", 1)
            table.add_row(step.strip(), result.strip())
        elif line.startswith("  "):
            table.add_row("", line.strip())
        else:
            parts = line.split(" ", 1)
            table.add_row(parts[0], parts[1] if len(parts) > 1 else "")
    console.print(table)


@app.command()
def run(
    input: InputOpt,
    output: OutputOpt,
    detector: DetectorOpt = "scene_change",
    scene_threshold: SceneThresholdOpt = 0.4,
    from_stage: Annotated[str | None, typer.Option("--from")] = None,
    to_stage: Annotated[str | None, typer.Option("--to")] = None,
    transition: TransitionOpt = None,
    transition_seconds: TransitionSecondsOpt = 0.3,
) -> None:
    """Run the full pipeline: discover → concat → keyframes → script."""
    ctx = PipelineContext(
        input_dir=input.resolve(),
        output_dir=output.resolve(),
        detector=detector,
        transition=transition,
        transition_seconds=transition_seconds,
        scene_threshold=scene_threshold,
    )
    Pipeline.default().run(ctx, from_stage=from_stage, to_stage=to_stage)
    _summary(ctx)


@app.command()
def concat(
    input: InputOpt,
    output: OutputOpt,
    transition: TransitionOpt = None,
    transition_seconds: TransitionSecondsOpt = 0.3,
) -> None:
    """Run only discover + concat."""
    ctx = PipelineContext(
        input_dir=input.resolve(),
        output_dir=output.resolve(),
        transition=transition,
        transition_seconds=transition_seconds,
    )
    Pipeline([DiscoverStage(), ConcatStage()]).run(ctx)
    _summary(ctx)


@app.command()
def keyframes(
    input: InputOpt,
    output: OutputOpt,
    detector: DetectorOpt = "scene_change",
    scene_threshold: SceneThresholdOpt = 0.4,
) -> None:
    """Run discover + keyframes (skips concat)."""
    ctx = PipelineContext(
        input_dir=input.resolve(),
        output_dir=output.resolve(),
        detector=detector,
        scene_threshold=scene_threshold,
    )
    Pipeline([DiscoverStage(), KeyframesStage()]).run(ctx)
    _summary(ctx)


@app.command()
def script(
    input: InputOpt,
    output: OutputOpt,
    detector: DetectorOpt = "scene_change",
) -> None:
    """Generate cut_log.txt and voiceover_script.md only (requires existing keyframes)."""
    ctx = PipelineContext(
        input_dir=input.resolve(),
        output_dir=output.resolve(),
        detector=detector,
    )
    Pipeline([DiscoverStage(), KeyframesStage(), ScriptStage()]).run(ctx)
    _summary(ctx)


@app.command(name="mix-audio")
def mix_audio_cmd(
    video: Annotated[
        Path,
        typer.Option(
            "--video",
            help="Silent source video (typically build/trimmed.mp4).",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ],
    voiceover: Annotated[
        Path,
        typer.Option(
            "--voiceover",
            help="Folder containing the unzipped voiceover bundle (manifest.json + audio files).",
            exists=True, file_okay=False, dir_okay=True,
        ),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output", "-o",
            help="Output MP4 with the voiceover mixed in.",
        ),
    ],
    no_speed: Annotated[
        bool,
        typer.Option(
            "--no-speed",
            help="Disable automatic atempo speedup. Without this, audios longer than their budget are sped up (pitch preserved) to fit the slot.",
        ),
    ] = False,
    words_per_chunk: Annotated[
        int,
        typer.Option(
            "--words-per-chunk",
            min=1,
            help="Max words per subtitle cue in the emitted SRT (3 for TikTok-style "
            "1-3 word captions). Timing comes from phrase-NN.transcript.json when "
            "`picturelock transcribe` ran first; otherwise it is spread evenly.",
        ),
    ] = WORDS_PER_CHUNK,
    music: Annotated[
        Path | None,
        typer.Option(
            "--music",
            help="Music bed rendered by the unborn.app pipeline (`cli.py sculpture`). "
            "Ducked under the voice and trimmed to the timeline.",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ] = None,
    music_below_voice: Annotated[
        float,
        typer.Option(
            "--music-below-voice",
            help="How many LU the bed sits under the narration before ducking "
            "(measured, so it holds for any bed).",
        ),
    ] = DEFAULT_MUSIC_BELOW_VOICE,
    inserts: Annotated[
        Path | None,
        typer.Option(
            "--inserts",
            help="JSON list of real source clips placed between phrases: "
            '[{"audio": "<file>", "start": s, "end": e}] (seconds in --video; audio relative '
            "to the json). Each plays its own audio leveled to the narration; the bed goes "
            "silent under it. Written by stills_to_clips.py for shots with a \"clip\".",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ] = None,
    sfx: Annotated[
        Path | None,
        typer.Option(
            "--sfx",
            help="SFX stem (cut hits + foley) rendered by unborn on the bed's grid "
            "(music_from_shots.py --sfx-out). Its own bus: never ducked under the voice.",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ] = None,
    sfx_below_voice: Annotated[
        float,
        typer.Option("--sfx-below-voice", help="How many LU the SFX stem sits under the narration."),
    ] = DEFAULT_SFX_BELOW_VOICE,
    raw_voice: Annotated[
        bool,
        typer.Option("--raw-voice", help="Arbor's voice untouched: one linear gain, no compressor or limiter."),
    ] = False,
    voice_ceiling: Annotated[
        float | None,
        typer.Option("--voice-ceiling", help="With --raw-voice: peak limiter ceiling in dBFS (voice leveled to -18 LUFS). Off by default."),
    ] = None,
) -> None:
    """Overlay the per-phrase voiceover bundle on the silent video."""
    out = mix_audio(
        video_path=video.resolve(),
        voiceover_dir=voiceover.resolve(),
        output_path=output.resolve(),
        auto_speed=not no_speed,
        words_per_chunk=words_per_chunk,
        music_path=music.resolve() if music else None,
        music_below_voice=music_below_voice,
        inserts=load_inserts(inserts.resolve()) if inserts else (),
        sfx_path=sfx.resolve() if sfx else None,
        sfx_below_voice=sfx_below_voice,
        raw_voice=raw_voice,
        voice_ceiling=voice_ceiling,
    )
    console.print(f"[bold green]wrote[/bold green] {out}")


@app.command(name="transcribe")
def transcribe_cmd(
    voiceover: Annotated[
        Path,
        typer.Option(
            "--voiceover",
            help="Folder containing the unzipped voiceover bundle (manifest.json + audio files).",
            exists=True, file_okay=False, dir_okay=True,
        ),
    ],
    language: Annotated[
        str | None,
        typer.Option(
            "--language",
            help="Spoken language code (en, es, ...). Default: detected once for the whole bundle.",
        ),
    ] = None,
    qa_only: Annotated[
        bool,
        typer.Option("--qa-only", help="Hear the CURRENT audio (run it after retempo) and write only "
                     "qa-report.md; exit 1 when a phrase lost words. Transcripts and SRT untouched."),
    ] = False,
) -> None:
    """Transcribe each phrase with Whisper, emit SRT subtitles + QA diff report."""
    result = transcribe_voiceover(
        voiceover_dir=voiceover.resolve(),
        language=language,
        qa_only=qa_only,
    )
    if qa_only:
        bad = {pid: v for pid, t in result["phrases"].items()
               if (v := verdict(t)).startswith(("RE-RECORD", "REVIEW (lost"))}
        for pid, v in sorted(bad.items()):
            console.print(f"  [bold red]phrase {pid:02d}[/bold red] {v}")
        console.print(f"[dim]inspect: {result['qa_report']}[/dim]")
        if bad:
            console.print(f"[bold red]{len(bad)} phrase(s) lost words[/bold red]: listen, then patch the take")
            raise typer.Exit(1)
        console.print(f"[bold green]ok[/bold green] · {len(result['phrases'])} phrases say the whole script")
        return
    console.print(
        f"[bold green]done[/bold green] · wrote "
        f"{result['json_count']} per-phrase transcripts ({result['language']}), "
        f"[cyan]{result['srt'].name}[/cyan], "
        f"[cyan]{result['qa_report'].name}[/cyan]"
    )
    console.print(f"[dim]inspect: {result['qa_report']}[/dim]")


@app.command(name="qa-to-recorder")
def qa_to_recorder_cmd(
    voiceover: Annotated[
        Path,
        typer.Option("--voiceover", help="Bundle folder holding qa-report.md (run `transcribe` first).",
                     exists=True, file_okay=False, dir_okay=True),
    ],
    clip: Annotated[str, typer.Option("--clip", help="Recorder clip id (scripts-registry.js key).")],
    redo: Annotated[
        list[int] | None,
        typer.Option("--redo", help="Phrase id to re-record (repeatable). The decision: spelling-only "
                     "losses («30» for «treinta») are not redos. Omitted: propose RE-RECORD + lost-word rows."),
    ] = None,
    why: Annotated[
        list[str] | None,
        typer.Option("--why", help="ID=reason shown on the card (repeatable). Default: heard vs expected."),
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Default: recorder/src/voiceover/qa/<clip>.json"),
    ] = None,
) -> None:
    """Write the recorder's QA file: «Por grabar» = the redo phrases, «Archivadas» = the rest."""
    from picturelock.qa_to_recorder import parse_why, write_qa_file

    path, payload, changed = write_qa_file(voiceover.resolve(), clip, redo, parse_why(why or []), out)
    if redo is None:
        console.print("[yellow]no --redo given: proposing the RE-RECORD and lost-word rows; "
                      "listen and pass --redo to decide[/yellow]")
    for r in payload["redo"]:
        console.print(f"  [bold]phrase {r['id']:02d}[/bold] {r['why']}")
    state = "wrote" if changed else "unchanged"
    console.print(f"[bold green]{state}[/bold green] {path} · {len(payload['redo'])} to re-record, rest archived")


gallery_app =typer.Typer(help="Private local image gallery (gitignored): every fetched image stays, indexed.")
app.add_typer(gallery_app, name="gallery")


def _print_records(rows) -> None:
    for rec in rows:
        used = f" used:{','.join(rec.used_in)}" if rec.used_in else ""
        console.print(f"  {rec.id}  {rec.width}x{rec.height}  {rec.license:<12} {rec.title[:70]}{used}")


@gallery_app.command("fetch-commons")
def gallery_fetch_cmd(
    query: Annotated[str, typer.Argument(help="Commons search terms.")],
    limit: Annotated[int, typer.Option("--limit", min=1, max=50)] = 20,
    tags: Annotated[str, typer.Option("--tags", help="Comma-separated extra tags.")] = "",
    min_height: Annotated[int, typer.Option("--min-height")] = gallery.MIN_HEIGHT,
) -> None:
    """Fetch EVERY usable hit for a query into the gallery (the surplus is the point)."""
    rows = gallery.fetch_commons(query, limit=limit, tags=[x for x in tags.split(",") if x], min_height=min_height)
    _print_records(rec for rec, _ in rows)
    console.print(f"[bold green]{sum(new for _, new in rows)} new[/bold green] / {len(rows)} kept · gallery: {len(gallery.load())} images")


@gallery_app.command("add-commons")
def gallery_add_cmd(
    title: Annotated[str, typer.Argument(help='Commons file title, e.g. "Ordos city.jpg".')],
    tags: Annotated[str, typer.Option("--tags")] = "",
) -> None:
    """Add one specific Commons file."""
    rec, new = gallery.add_commons(title, tags=[x for x in tags.split(",") if x])
    _print_records([rec])
    console.print("[bold green]added[/bold green]" if new else "already in gallery (tags merged)")


@gallery_app.command("search")
def gallery_search_cmd(
    terms: Annotated[str, typer.Argument(help="Words to match against tags, title and query.")],
    min_height: Annotated[int, typer.Option("--min-height")] = 0,
    top: Annotated[int, typer.Option("--top")] = 20,
) -> None:
    """Search the local gallery BEFORE searching the web."""
    hits = gallery.search(terms, min_height=min_height)[:top]
    _print_records(rec for _, rec in hits)
    console.print(f"{len(hits)} match(es) · gallery: {len(gallery.load())} images · dir: {gallery.gallery_dir()}")


@gallery_app.command("use")
def gallery_use_cmd(
    ids: Annotated[list[str], typer.Argument(help="Image ids.")],
    video: Annotated[str, typer.Option("--video", help="Video / clip id that used them.")],
) -> None:
    """Record which video used which images."""
    _print_records(gallery.mark_used(ids, video))


@gallery_app.command("credits")
def gallery_credits_cmd(ids: Annotated[list[str], typer.Argument(help="Image ids.")]) -> None:
    """Credit lines (title — author — licence — page) for a video's images."""
    console.print(gallery.credits(ids), markup=False)


@gallery_app.command("stats")
def gallery_stats_cmd() -> None:
    """How big the library is and how much of it has been used."""
    rows = gallery.load()
    used = sum(bool(r.used_in) for r in rows)
    console.print(f"{len(rows)} images · {used} used in a video · {len(rows) - used} in reserve · dir: {gallery.gallery_dir()}")


@app.command(name="split-take")
def split_take_cmd(
    take: Annotated[
        Path,
        typer.Option("--take", help="ONE continuous voiceover take of the whole script.",
                     exists=True, file_okay=True, dir_okay=False),
    ],
    phrases: Annotated[
        Path,
        typer.Option("--phrases", help='JSON: {"phrases": [{id, start, end, text}]} or a bare list '
                     "(start/end = each phrase's slot on the video).",
                     exists=True, file_okay=True, dir_okay=False),
    ],
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Voiceover bundle dir to write (mix-audio input)."),
    ] = None,
    language: Annotated[
        str | None, typer.Option("--language", help="Spoken language. Default: detected."),
    ] = None,
    keep: Annotated[
        str | None,
        typer.Option("--keep", help="PATCH: comma list of phrase ids to take from this (short) "
                     "take; --phrases lists exactly what it read (those ids + context)."),
    ] = None,
    into: Annotated[
        Path | None,
        typer.Option("--into", help="PATCH: the existing bundle the kept phrases are merged into."),
    ] = None,
) -> None:
    """Cut one continuous take into the per-phrase bundle (better intonation
    than synthesizing sentence by sentence). With --keep/--into, patch only
    those phrases of an existing bundle from a short take."""
    if keep is None and into is not None:
        raise typer.BadParameter("--into needs --keep (the ids this take replaces)")
    if keep is not None:
        bundle = into or output
        if bundle is None:
            raise typer.BadParameter("--keep needs --into <existing bundle>")
        keep_ids = [int(x) for x in keep.split(",") if x.strip()]
    else:
        if output is None:
            raise typer.BadParameter("--output is required")
        bundle, keep_ids = output, None
    manifest = split_take(
        take_path=take.resolve(),
        phrases=load_phrases(phrases),
        output_dir=bundle.resolve(),
        language=language,
        keep_ids=keep_ids,
    )
    data = json.loads(manifest.read_text(encoding="utf-8"))
    for p in data["phrases"]:
        budget = p["end"] - p["start"]
        flag = "  ⚠ over budget" if p["recordedDurationSeconds"] > budget else ""
        console.print(f"  phrase {p['id']:>2}: {p['recordedDurationSeconds']:.2f}s / {budget:.2f}s{flag}")
    if keep_ids is not None:
        console.print(f"[bold green]patched[/bold green] phrase(s) {keep_ids} -> {manifest.parent} "
                      "(REVIEW: listen to the seams; then regrid --keep-fitting)")
    else:
        console.print(f"[bold green]split[/bold green] {len(data['phrases'])} phrases -> {manifest.parent}")


@app.command(name="assemble")
def assemble_cmd(
    inputs: Annotated[
        list[Path],
        typer.Option(
            "--input", "-i",
            help="Final-with-voiceover MP4 to include (pass once per clip, in order).",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output", "-o",
            help="Output MP4 (the final demo).",
        ),
    ],
    crossfade: Annotated[
        float,
        typer.Option(
            "--crossfade",
            help="Seconds of crossfade between clips. 0 = hard cuts. Default 0.5s gives smooth pro transitions.",
        ),
    ] = 0.5,
    no_audio_cleanup: Annotated[
        bool,
        typer.Option(
            "--no-audio-cleanup",
            help="Skip audio normalization (highpass 80Hz + afftdn denoise + loudnorm -16 LUFS). On by default — leveles every clip to the same perceived volume.",
        ),
    ] = False,
) -> None:
    """Concatenate clips into one demo MP4 with pro transitions + clean audio.

    Default behavior:
      - Crossfade 0.5s between every pair of clips (smooth, not hard cuts).
      - Per-clip audio cleanup: 80 Hz highpass to drop room rumble, FFT
        denoiser to lift the noise floor, EBU R128 loudnorm to -16 LUFS so
        every clip lands at the same perceived volume.
      - Resolution mismatch auto-normalized to 1920x1080 with pad-to-fit.

    Use --crossfade 0 for hard cuts, --no-audio-cleanup to preserve takes
    as-recorded.
    """
    out = assemble_videos(
        inputs=[p.resolve() for p in inputs],
        output=output.resolve(),
        crossfade_seconds=crossfade,
        normalize_audio=not no_audio_cleanup,
    )
    console.print(
        f"[bold green]assembled[/bold green] {len(inputs)} clip(s) -> {out} "
        f"(crossfade={crossfade}s, audio_cleanup={'on' if not no_audio_cleanup else 'off'})"
    )


@app.command(name="emit-srt")
def emit_srt_cmd(
    voiceover: Annotated[
        Path,
        typer.Option(
            "--voiceover",
            help="Folder containing the unzipped voiceover bundle (manifest.json + audio).",
            exists=True, file_okay=False, dir_okay=True,
        ),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output", "-o",
            help="Output .srt path (typically alongside final-with-voiceover.mp4).",
        ),
    ],
    words_per_chunk: Annotated[
        int,
        typer.Option("--words-per-chunk", min=1, help="Max words per subtitle cue."),
    ] = WORDS_PER_CHUNK,
) -> None:
    """Emit a clean SRT for a voiceover bundle without re-mixing audio."""
    out = emit_srt_for_voiceover(
        voiceover_dir=voiceover.resolve(),
        output_path=output.resolve(),
        words_per_chunk=words_per_chunk,
    )
    console.print(f"[bold green]wrote[/bold green] {out}")


@app.command(name="combine-srts")
def combine_srts_cmd(
    inputs: Annotated[
        list[Path],
        typer.Option(
            "--input", "-i",
            help="Video MP4 with a sibling .srt (pass once per clip, in order).",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output", "-o",
            help="Combined .srt output path.",
        ),
    ],
    crossfade: Annotated[
        float,
        typer.Option(
            "--crossfade",
            help="Crossfade seconds used during assemble.",
        ),
    ] = 0.5,
) -> None:
    """Merge per-clip SRTs into one SRT for the concatenated demo timeline."""
    out = combine_srts_for_concat(
        video_paths=[p.resolve() for p in inputs],
        output_path=output.resolve(),
        crossfade_seconds=crossfade,
    )
    console.print(f"[bold green]combined {len(inputs)} SRT(s)[/bold green] -> {out}")


@app.command(name="burn-subtitles")
def burn_subtitles_cmd(
    video: Annotated[
        Path,
        typer.Option(
            "--video",
            help="Input MP4 (typically final-with-voiceover.mp4).",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ],
    subtitles: Annotated[
        Path,
        typer.Option(
            "--subtitles", "-s",
            help="SRT to burn in (typically final-with-voiceover.srt emitted by mix-audio).",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output", "-o",
            help="Output MP4 with subtitles burned into the video pixels.",
        ),
    ],
    tiktok_mode: Annotated[
        bool,
        typer.Option(
            "--tiktok-mode",
            help="Vertical phone output: the video fitted whole over a blurred "
            "copy of itself, big subtitles in the band below it.",
        ),
    ] = False,
    size: Annotated[
        str | None,
        typer.Option(
            "--size",
            help=f"Phone canvas for --tiktok-mode: WxH (e.g. 1080x1920) or a "
            f"preset ({', '.join(DEVICE_SIZES)}). Default: {DEFAULT_DEVICE}.",
        ),
    ] = None,
    layout: Annotated[
        str,
        typer.Option(
            "--layout",
            help=f"--tiktok-mode picture layout: {' | '.join(LAYOUTS)}. fill = cover the "
            "whole screen, captions on the picture (default); fit = whole source over a "
            "blurred copy, captions below (screen captures).",
        ),
    ] = "fill",
    hook: Annotated[
        str | None,
        typer.Option(
            "--hook",
            help="Big boxed hook line centered on the content for the first "
            "seconds (the core message belongs in the first 3 s).",
        ),
    ] = None,
    hook_seconds: Annotated[
        float,
        typer.Option("--hook-seconds", min=0.5, help="How long the hook stays up."),
    ] = DEFAULT_HOOK_SECONDS,
    card: Annotated[
        list[str] | None,
        typer.Option(
            "--card",
            help='Extra boxed line mid-video, repeatable: "TEXT@START[+SECONDS]" '
            '(e.g. "¿Y qué más?@9.167"). Same look as --hook.',
        ),
    ] = None,
    target: Annotated[
        str | None,
        typer.Option(
            "--target",
            help=f"Render for a platform: {' | '.join(TARGETS)}. Sets the canvas and encode: "
            "tiktok/reel are vertical (--tiktok-mode; reel = Meta Reels spec: 1080x1920, closed "
            "GOP, stereo AAC 48 kHz, 3-90 s); youtube = 1920x1080, captions on the picture, "
            "YouTube's recommended upload encode.",
        ),
    ] = None,
    band: Annotated[
        str | None,
        typer.Option(
            "--band",
            help="Tutorial layout, 1920x1080: the whole picture above a plain band of this colour "
            "(six hex digits, e.g. 0A1630) with the captions in white inside it.",
        ),
    ] = None,
    cover: Annotated[
        str | None,
        typer.Option(
            "--cover",
            help='Designed opening still over the first seconds: "IMAGE[@SECONDS]" (default '
            "1.2 s; `picturelock cover` makes it at this canvas size). Overlaid on top of "
            "everything; the timeline does not move.",
        ),
    ] = None,
) -> None:
    """Burn an SRT into a video so subtitles display in any player."""
    encode: tuple[str, ...] = ()
    if target is not None:
        if target not in TARGETS:
            raise typer.BadParameter(f"one of {list(TARGETS)}", param_hint="--target")
        if size is not None:
            raise typer.BadParameter("--target sets the canvas; drop --size", param_hint="--size")
        t = TARGETS[target]
        encode = t.encode
        if not t.landscape:
            tiktok_mode, size = True, t.size
        seconds = probe_duration(video)
        if (t.min_seconds and seconds < t.min_seconds) or (t.max_seconds and seconds > t.max_seconds):
            raise typer.BadParameter(
                f"{video.name} lasts {seconds:.2f} s; {target} takes {t.min_seconds}-{t.max_seconds} s",
                param_hint="--video")
    if size is not None and not tiktok_mode:
        raise typer.BadParameter("--size only applies with --tiktok-mode", param_hint="--size")
    try:
        cards = [parse_card(spec) for spec in card or []]
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--card") from exc
    try:
        cover_spec = parse_cover(cover) if cover else None
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cover") from exc
    canvas = youtube_canvas() if target is not None and TARGETS[target].landscape else LANDSCAPE
    if band is not None:
        if tiktok_mode or target is not None:
            raise typer.BadParameter("--band is its own layout; drop --tiktok-mode / --target", param_hint="--band")
        try:
            canvas = band_canvas(band)
        except ValueError as exc:
            raise typer.BadParameter(str(exc), param_hint="--band") from exc
    if tiktok_mode:
        try:
            canvas = tiktok_canvas(size or DEFAULT_DEVICE, layout)
        except ValueError as exc:
            raise typer.BadParameter(str(exc), param_hint="--size") from exc
    out = burn_subtitles(
        video_path=video.resolve(),
        subtitles_path=subtitles.resolve(),
        output_path=output.resolve(),
        canvas=canvas,
        hook=hook,
        hook_seconds=hook_seconds,
        cards=cards,
        encode=encode,
        cover=cover_spec,
    )
    console.print(
        f"[bold green]subtitles burned[/bold green] ({canvas.width}x{canvas.height}) -> {out}"
    )


@app.command(name="cover")
def cover_cmd(
    title: Annotated[str, typer.Option("--title", help="The accusation, 3-7 words (upper-cased).")],
    output: Annotated[Path, typer.Option("--output", "-o", help="Output JPEG.")],
    stat: Annotated[str, typer.Option("--stat", help="The payoff number, e.g. 20%. Only verified facts.")] = "",
    stat_caption: Annotated[str, typer.Option("--stat-caption", help='What + source, e.g. "del recibo · Congreso, jul-2026".')] = "",
    kicker: Annotated[str, typer.Option("--kicker", help="Small line above the title (place · date).")] = "",
    brand: Annotated[str, typer.Option("--brand", help="Channel tag at the top.")] = "PlusvalíaLeaks",
    look: Annotated[str, typer.Option("--look", help="expediente | tabloide | cartel.")] = "expediente",
    background: Annotated[Path | None, typer.Option("--background", help="Illustration behind the type (stylised AI art, never photoreal).", exists=True, dir_okay=False)] = None,
    video: Annotated[Path | None, typer.Option("--video", help="Or: take the frame of this video at --at.", exists=True, dir_okay=False)] = None,
    at: Annotated[float, typer.Option("--at", help="Frame time in seconds for --video.")] = 3.0,
    target: Annotated[str | None, typer.Option("--target", help="Size the cover to a vertical render target (tiktok | reel).")] = None,
    size: Annotated[str, typer.Option("--size", help="WxH when no --target.")] = "1080x1920",
    text_top: Annotated[float, typer.Option("--text-top", help="Top of the type column, fraction of the height.")] = 0.11,
    text_bottom: Annotated[float, typer.Option("--text-bottom", help="Bottom of the type column (lower it to keep the art's subject clear).")] = 0.64,
) -> None:
    """Shorts cover frame: the designed first frame (thumbnail + hook), 9:16, Shorts safe zones."""
    from picturelock.burn_subtitles import parse_size
    from picturelock.cover import LOOKS, CoverText, render_cover, target_size
    if look not in LOOKS:
        raise typer.BadParameter(f"one of {list(LOOKS)}", param_hint="--look")
    if (background is None) == (video is None):
        raise typer.BadParameter("give --background or --video (one of them)")
    try:
        dims = target_size(target) if target else parse_size(size)
    except (KeyError, ValueError) as exc:
        raise typer.BadParameter(str(exc), param_hint="--target/--size") from exc
    ran = render_cover(text=CoverText(title=title, stat=stat, stat_caption=stat_caption, kicker=kicker, brand=brand),
                       output=output, size=dims, look=look, background=background, video=video, at=at,
                       text_top=text_top, text_bottom=text_bottom)
    console.print(f"[green]{'wrote' if ran else 'unchanged'}[/green] {output} ({dims[0]}x{dims[1]})")


@app.command(name="thumbnail")
def thumbnail_cmd(
    video: Annotated[Path, typer.Option("--video", help="Rendered video to take the frame from.", exists=True, dir_okay=False)],
    title: Annotated[str, typer.Option("--title", help="Case title, e.g. TULUM.")],
    output: Annotated[Path, typer.Option("--output", "-o", help="Output JPEG.")],
    at: Annotated[float, typer.Option("--at", help="Frame time in seconds (pick one without a card on it).")] = 3.0,
    stat: Annotated[str, typer.Option("--stat", help="Big number, e.g. -47.6%. Only verified facts.")] = "",
    stat_caption: Annotated[str, typer.Option("--stat-caption", help="One line under the stat (what + when).")] = "",
    brand: Annotated[str, typer.Option("--brand", help="Channel tag at the top.")] = "PlusvalíaLeaks",
    footer: Annotated[str, typer.Option("--footer", help="Bottom strip; empty to drop it.")] = "RECIBOS EN LA DESCRIPCIÓN",
) -> None:
    """Series cover: a frame + the case-file template, text inside the 3:4 grid band."""
    from picturelock.thumbnail import ThumbnailText, render_thumbnail
    out = render_thumbnail(video=video, at=at, output=output,
                           text=ThumbnailText(title=title, stat=stat, stat_caption=stat_caption, brand=brand, footer=footer))
    console.print(f"[green]wrote[/green] {out}")


@app.command(name="loudnorm")
def loudnorm_cmd(
    video: Annotated[
        Path,
        typer.Option(
            "--video",
            help="MP4 whose audio to master (typically the mix-audio output).",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ],
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Output MP4 (video stream-copied)."),
    ],
    target: Annotated[
        float,
        typer.Option("--target", help="Integrated loudness, LUFS."),
    ] = LoudnessTarget.integrated,
    true_peak: Annotated[
        float,
        typer.Option("--true-peak", help="True-peak ceiling, dBTP."),
    ] = LoudnessTarget.true_peak,
    compress: Annotated[
        bool,
        typer.Option(
            "--compress",
            help="Run the speech compressor before loudnorm. Only for raw speech "
            "that did not come through mix-audio (which already levels the voice "
            "bus); on a mix with music it would shrink the voice-to-bed gap.",
        ),
    ] = False,
) -> None:
    """Two-pass EBU R128 loudness normalization (default -14 LUFS / -1.5 dBTP)."""
    before_i, _ = measure_loudness(video.resolve())
    out = loudnorm(
        video_path=video.resolve(),
        output_path=output.resolve(),
        target=LoudnessTarget(integrated=target, true_peak=true_peak, compress=compress),
    )
    after_i, after_tp = measure_loudness(out)
    console.print(
        f"[bold green]loudness[/bold green] {before_i:.1f} LUFS -> "
        f"{after_i:.1f} LUFS / {after_tp:.1f} dBTP (target {target}) -> {out}"
    )


@app.command(name="diagram")
def diagram_cmd(
    spec: Annotated[Path, typer.Argument(help="Diagram spec JSON (picturelock/diagrams/<name>.json).", exists=True, dir_okay=False)],
    output_dir: Annotated[Path, typer.Option("--output-dir", "-o", help="Where <name>-<format>.mp4 goes.")] = Path("build_diagrams"),
    fmt: Annotated[list[str] | None, typer.Option("--format", "-f", help="youtube | short | phone; repeat. Default: the spec's formats.")] = None,
    still: Annotated[float | None, typer.Option("--still", help="Write ONE frame at this second as PNG instead of the MP4.")] = None,
    force: Annotated[bool, typer.Option("--force", help="Re-render even if the sidecar hash matches.")] = False,
) -> None:
    """Animated explainer diagram -> MP4 shot(s), a whole number of beats, frame-exact."""
    from picturelock.diagram import DiagramError, load_spec, render_diagram, render_still
    try:
        d = load_spec(spec)
        if still is not None:
            for f in fmt or d.formats:
                out = render_still(d, f, still, output_dir / f"{d.name}-{f}-{still:g}s.png")
                console.print(f"[green]wrote[/green] {out}")
            return
        render_diagram(d, output_dir, fmt, force=force, log=console.print)
    except DiagramError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)


@app.command(name="mascot")
def mascot_cmd(
    video: Annotated[
        Path,
        typer.Option("--video", help="Video to put the mascot on (typically <id>-mastered.mp4).",
                     exists=True, file_okay=True, dir_okay=False),
    ],
    voiceover: Annotated[
        Path,
        typer.Option("--voiceover", help="Voice bundle: manifest slots + per-phrase transcripts "
                     "(run `transcribe` first).", exists=True, file_okay=False, dir_okay=True),
    ],
    cards: Annotated[
        Path,
        typer.Option("--cards", help='cards/<id>.json; its "mascot" key lists the phrase groups '
                     'the cat speaks, e.g. {"phrases": [[0, 1], [5, 6], [28]]}, and optional '
                     '"faces": {"6": "wide@3", "28": "deadpan", "9": "laugh@4"} (wide | squint '
                     '| laugh from word k, deadpan after the phrase) and '
                     '"character": "parraleak" (default "cat").',
                     exists=True, file_okay=True, dir_okay=False),
    ],
    output: Annotated[Path, typer.Option("--output", "-o", help="Output MP4 (audio copied).")],
    character: Annotated[
        str | None,
        typer.Option("--character", help='Who is on screen: cat | parraleak (the budgie). Default: '
                     'the cards file\'s "mascot": {"character": ...}, else the cat.'),
    ] = None,
    geometry: Annotated[
        Path | None,
        typer.Option("--geometry", help="The drawing's geometry, next to its PNG (default: the "
                     "character's, mascot/cat.json or mascot/parraleak/parraleak.json).",
                     exists=True, file_okay=True, dir_okay=False),
    ] = None,
    shots: Annotated[
        Path | None,
        typer.Option("--shots", help='shots/<id>.json: the cat stays off every shot marked '
                     '"receipt": true (documents, web receipts, frame insets, diagrams) and every '
                     'insert, and watches the inserts marked "cat": "watch" from the free band.',
                     exists=True, file_okay=True, dir_okay=False),
    ] = None,
) -> None:
    """The channel's mascot (the cat, or the budgie) speaks the chosen phrases from a bottom corner."""
    from picturelock.mascot import CHARACTERS, receipt_spans, render_mascot, watch_spans
    spec = json.loads(cards.read_text()).get("mascot") or {}
    character = character or spec.get("character") or "cat"
    if character not in CHARACTERS:
        raise typer.BadParameter(f"{character!r}: expected one of {', '.join(CHARACTERS)}",
                                 param_hint="--character")
    geometry = geometry or CHARACTERS[character]
    if not geometry.is_file():
        raise typer.BadParameter(f"{geometry} does not exist", param_hint="--geometry")
    shot_doc = json.loads(shots.read_text()) if shots else None
    watch = watch_spans(shot_doc) if shot_doc else []
    if not spec.get("phrases") and not watch:
        raise typer.BadParameter('no "mascot": {"phrases": [[...], ...]} in the cards file '
                                 '(nor a "cat": "watch" insert in --shots)', param_hint="--cards")
    out = render_mascot(video=video.resolve(), voiceover=voiceover.resolve(),
                        groups=spec.get("phrases", []), geometry=geometry.resolve(),
                        output=output.resolve(), faces=spec.get("faces"),
                        blocked=receipt_spans(shot_doc) if shot_doc else None, watch=watch,
                        character=character)
    console.print(f"[bold green]mascot[/bold green] {len(spec.get('phrases', []))} appearances"
                  f"{f' + {len(watch)} watched memes' if watch else ''} -> {out}")


@app.command(name="parrot")
def parrot_cmd(
    voice: Annotated[Path, typer.Option("--voice", help="Voice file the budgie speaks (mp3/wav).",
                                        exists=True, file_okay=True, dir_okay=False)],
    output: Annotated[Path, typer.Option("--output", "-o", help="Output MP4, 1080x1920, with the voice.")],
    geometry: Annotated[
        Path,
        typer.Option("--geometry", help="The drawing's geometry (parraleak.json next to the PNG).",
                     exists=True, file_okay=True, dir_okay=False),
    ] = Path("mascot/parraleak/parraleak.json"),
) -> None:
    """Parraleak, the channel's budgie, speaks a voice file: the whole beak lifts on each heard word."""
    from picturelock.parrot import render_parrot
    r = render_parrot(voice.resolve(), geometry.resolve(), output.resolve())
    console.print(f"[bold green]parrot[/bold green] {r['frames']} frames, {r['seconds']:.2f} s, "
                  f"beak open {r['beak_open']}, {r['words']} words -> {output}")


@app.command(name="zoom")
def zoom_cmd(
    input: Annotated[
        Path,
        typer.Option(
            "--input", "-i",
            help="Source video (typically build/trimmed.mp4 from a prior `picturelock run`).",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ],
    beats: Annotated[
        Path,
        typer.Option(
            "--beats",
            help="zoom_beats.yaml describing each punch-in (t0/t1/zoom/cx/cy).",
            exists=True, file_okay=True, dir_okay=False,
        ),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output", "-o",
            help="Output MP4 with smooth punch-in zooms applied.",
        ),
    ],
) -> None:
    """Apply smooth punch-in zooms to a video from a zoom_beats.yaml.

    Standalone counterpart to the in-pipeline ZoomStage — same filter,
    same validation, but takes any video file rather than a PipelineContext.
    Useful when you want to add zooms to an already-finished cut without
    re-running discover/concat.

    The source video is never modified; the output is always written to the
    --output path.
    """
    from picturelock.ffmpeg_runner import ffmpeg_bin, probe_video, run
    from picturelock.zoom_config import (
        ZoomConfigError,
        load_zoom_config,
        validate_targets_in_frame,
    )
    from picturelock.zoom_filter import build_zoom_filter, zoom_encode_args

    try:
        config = load_zoom_config(beats.resolve())
    except ZoomConfigError as exc:
        console.print(f"[bold red]✗ {beats.name}:[/bold red] {exc}")
        raise typer.Exit(code=2)

    probe = probe_video(input.resolve())
    width = config.input_width or probe["width"]
    height = config.input_height or probe["height"]

    try:
        validate_targets_in_frame(config.beats, width, height)
    except ZoomConfigError as exc:
        console.print(f"[bold red]✗ {exc}[/bold red] (frame {width}x{height})")
        raise typer.Exit(code=2)

    filter_chain = build_zoom_filter(config.beats, width=width, height=height)
    filter_script = output.parent / f".{output.name}.zoom_filter.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    filter_script.write_text(filter_chain, encoding="utf-8")

    args = zoom_encode_args(
        ffmpeg_bin(), input.resolve(), filter_script, output.resolve()
    )
    run(args)
    filter_script.unlink(missing_ok=True)
    console.print(
        f"[bold green]zoomed[/bold green] {len(config.beats)} beat(s) "
        f"-> {output.resolve()}"
    )


if __name__ == "__main__":
    app()
