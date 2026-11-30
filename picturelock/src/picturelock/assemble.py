"""Assemble multiple final-with-voiceover MP4s into a single demo file.

Pro-grade version:
- xfade between clips (default 0.5s fade) for smooth transitions instead of hard cuts.
- Audio normalization: highpass (80 Hz rumble cut) + afftdn (FFT denoise) +
  loudnorm (-16 LUFS, -1.5 dBTP) so every clip lands at the same perceived
  volume regardless of mic distance / room treatment per take.
- Auto-detects resolution mismatch and normalizes to 1920x1080 with pad.

Designed for the final step of the picture-locked workflow: you process each
clip independently with `picturelock mix-audio`, then `assemble` stitches the
final-with-voiceover MP4s into a demo.mp4 with consistent audio and smooth
visual transitions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from picturelock.ffmpeg_runner import (
    ffmpeg_bin,
    probe_duration,
    run,
    streams_uniform,
)

TARGET_WIDTH = 1920
TARGET_HEIGHT = 1080
TARGET_FPS = 30

# Audio cleanup chain. Order matters:
#   highpass at 80 Hz removes room rumble / desk thumps
#   afftdn nf=-25 removes white/pink noise floor
#   loudnorm normalizes integrated loudness across clips
AUDIO_CLEANUP_CHAIN = "highpass=f=80,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11"


def assemble_videos(
    *,
    inputs: Sequence[Path],
    output: Path,
    crossfade_seconds: float = 0.5,
    normalize_audio: bool = True,
) -> Path:
    if len(inputs) < 2:
        raise RuntimeError(
            f"assemble needs at least 2 input MP4s, got {len(inputs)}"
        )
    for p in inputs:
        if not p.is_file():
            raise RuntimeError(f"input not found: {p}")

    output.parent.mkdir(parents=True, exist_ok=True)

    fancy = crossfade_seconds > 0 or normalize_audio
    if not fancy and streams_uniform(list(inputs)):
        _concat_copy(inputs, output)
    else:
        _concat_with_transitions(
            inputs,
            output,
            crossfade_seconds=crossfade_seconds,
            normalize_audio=normalize_audio,
        )
    return output


def _concat_copy(inputs: Sequence[Path], output: Path) -> None:
    """Fast path: all inputs share params and no transitions, just demux+remux."""
    list_path = output.parent / f"{output.stem}.concat.txt"
    list_path.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in inputs) + "\n",
        encoding="utf-8",
    )
    args = [
        ffmpeg_bin(),
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_path),
        "-c", "copy",
        str(output),
    ]
    run(args)


def _video_prep_chain(input_index: int, label: str) -> str:
    """Scale+pad+fps normalization for a single input video stream."""
    return (
        f"[{input_index}:v]"
        f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={TARGET_WIDTH}:{TARGET_HEIGHT}:(ow-iw)/2:(oh-ih)/2:black,"
        f"setsar=1,fps={TARGET_FPS}"
        f"[{label}]"
    )


def _audio_prep_chain(input_index: int, label: str, normalize: bool) -> str:
    chain = AUDIO_CLEANUP_CHAIN if normalize else "anull"
    return f"[{input_index}:a]{chain}[{label}]"


def _concat_with_transitions(
    inputs: Sequence[Path],
    output: Path,
    *,
    crossfade_seconds: float,
    normalize_audio: bool,
) -> None:
    """Per-input normalization + xfade/acrossfade chain.

    The xfade filter needs each consecutive pair fused individually with an
    `offset` measured into the FIRST input of that pair. After fusion the
    chain duration grows by `dur_next - crossfade_seconds`, which we track
    in `cumulative` to compute the next offset.
    """
    durations = [probe_duration(p) for p in inputs]
    if crossfade_seconds > 0 and min(durations) <= crossfade_seconds:
        raise RuntimeError(
            f"crossfade_seconds ({crossfade_seconds}) exceeds the shortest "
            f"clip duration ({min(durations):.2f}s). Lower --crossfade or "
            f"record a longer clip."
        )

    args: list[str] = [ffmpeg_bin(), "-y"]
    for p in inputs:
        args.extend(["-i", str(p)])

    n = len(inputs)
    filter_parts: list[str] = []

    # Per-input prep (video + audio)
    for i in range(n):
        filter_parts.append(_video_prep_chain(i, f"v{i}p"))
        filter_parts.append(_audio_prep_chain(i, f"a{i}p", normalize_audio))

    # Sequential xfade / acrossfade chain
    cumulative = durations[0]
    prev_v = "v0p"
    prev_a = "a0p"
    for i in range(1, n):
        v_out = f"vx{i}"
        a_out = f"ax{i}"
        offset = cumulative - crossfade_seconds

        if crossfade_seconds > 0:
            filter_parts.append(
                f"[{prev_v}][v{i}p]"
                f"xfade=transition=fade:duration={crossfade_seconds:.3f}:"
                f"offset={offset:.3f}"
                f"[{v_out}]"
            )
            filter_parts.append(
                f"[{prev_a}][a{i}p]"
                f"acrossfade=d={crossfade_seconds:.3f}"
                f"[{a_out}]"
            )
            cumulative += durations[i] - crossfade_seconds
        else:
            filter_parts.append(
                f"[{prev_v}][v{i}p]concat=n=2:v=1:a=0[{v_out}]"
            )
            filter_parts.append(
                f"[{prev_a}][a{i}p]concat=n=2:v=0:a=1[{a_out}]"
            )
            cumulative += durations[i]

        prev_v = v_out
        prev_a = a_out

    args.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", f"[{prev_v}]",
        "-map", f"[{prev_a}]",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        str(output),
    ])
    run(args)
