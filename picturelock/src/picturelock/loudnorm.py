"""Two-pass EBU R128 loudness normalization for the final mix.

Why: a TTS voiceover mixed by ``mix-audio`` lands around -26 LUFS. No
platform turns quiet uploads UP (YouTube only attenuates above its ~-14 LUFS
reference; Meta normalizes on-device to an unpublished level; TikTok publishes
nothing), so an unmastered short plays noticeably quieter than the feed around
it. -14 LUFS / -1.5 dBTP is the safe common target.

How (per the loudnorm author's guidance, k.ylo.ph/2016/04/04/loudnorm.html):
  pass 1 measures, pass 2 feeds the measurements back with ``linear=true``.
Speech compression: TTS speech has a ~18 dB peak-to-loudness ratio, more than
the 12.5 dB that -14 LUFS / -1.5 dBTP allows, so uncompressed speech makes
loudnorm fall back to dynamic mode and undershoot (-14.9 vs -14.1 LUFS).
``mix-audio`` compresses the VOICE bus itself, before any music joins, so this
stage is linear by default — compressing the finished mix would squeeze the
voice (the loud part) and shrink the voice-to-bed gap (measured ~9 dB).
``compress=True`` (CLI ``--compress``) runs SPEECH_COMPRESSOR here, in both
passes, for raw material that did not come through mix-audio. Video is
stream-copied.

AAC overshoot: loudnorm's limiter holds the ceiling in PCM, but the lossy AAC
encode can push true peak back up (measured +1.6 dB on broadband noise: -1.5
in the WAV, +0.1 in the .m4a). So the ENCODED file is measured, and if it is
over the ceiling, loudnorm's TP is lowered by the overshoot and the encode
redone. The corrected ceiling is cached with the measurement, keeping re-runs
a no-op.

Idempotent: the pass-1 measurement and the pass-2 encode are both cached on
the input's size/mtime + the filter settings.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

from picturelock.ffmpeg_runner import cached_run, ffmpeg_bin, ffprobe_bin, hash_inputs, run

DEFAULT_TARGET_I = -14.0
DEFAULT_TARGET_TP = -1.5
DEFAULT_TARGET_LRA = 11.0
SPEECH_COMPRESSOR = "acompressor=threshold=-30dB:ratio=4:attack=5:release=120:makeup=8dB"
TP_TOLERANCE = 0.1   # dB over the ceiling tolerated after the AAC encode
MAX_TP_CORRECTIONS = 2

_JSON_BLOCK_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


@dataclass(frozen=True)
class LoudnessTarget:
    integrated: float = DEFAULT_TARGET_I
    true_peak: float = DEFAULT_TARGET_TP
    lra: float = DEFAULT_TARGET_LRA
    compress: bool = False

    def chain(self, tail: str = "") -> str:
        pre = f"{SPEECH_COMPRESSOR}," if self.compress else ""
        return (
            f"{pre}loudnorm=I={self.integrated}:TP={self.true_peak}:LRA={self.lra}"
            f"{tail}"
        )


def parse_loudnorm_json(stderr: str) -> dict[str, str]:
    """Extract the JSON block loudnorm prints (print_format=json) from stderr."""
    m = _JSON_BLOCK_RE.search(stderr)
    if not m:
        raise RuntimeError("loudnorm: no measurement JSON in ffmpeg output")
    return json.loads(m.group(0))


def _require_audio(path: Path) -> None:
    probe = run([
        ffprobe_bin(), "-v", "error", "-select_streams", "a",
        "-show_entries", "stream=index", "-of", "csv=p=0", str(path),
    ])
    if not probe.stdout.strip():
        raise RuntimeError(
            f"loudnorm: {path.name} has no audio stream — nothing to master "
            "(did mix-audio run on it?)"
        )


def measure_loudness(path: Path) -> tuple[float, float]:
    """Integrated loudness (LUFS) and true peak (dBTP) of ``path`` as-is."""
    _require_audio(path)
    result = run([
        ffmpeg_bin(), "-hide_banner", "-nostats",
        "-i", str(path),
        "-af", "loudnorm=print_format=json",
        "-vn", "-f", "null", "-",
    ])
    m = parse_loudnorm_json(result.stderr)
    return float(m["input_i"]), float(m["input_tp"])


def _measure(
    video_path: Path, target: LoudnessTarget, cache_path: Path,
) -> tuple[dict[str, str], float]:
    """Pass 1 (cached): loudnorm's measurement + the effective TP ceiling."""
    key = hash_inputs([video_path], extra=target.chain())
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if cached.get("key") == key:
            return cached["measured"], cached.get("tp_ceiling", target.true_peak)
    result = run([
        ffmpeg_bin(), "-hide_banner", "-nostats",
        "-i", str(video_path),
        "-af", target.chain(":print_format=json"),
        "-vn", "-f", "null", "-",
    ])
    measured = parse_loudnorm_json(result.stderr)
    _save_measurement(cache_path, key, measured, target.true_peak)
    return measured, target.true_peak


def _save_measurement(cache_path: Path, key: str, measured: dict[str, str], tp_ceiling: float) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps({"key": key, "measured": measured, "tp_ceiling": tp_ceiling}, indent=2),
        encoding="utf-8",
    )


def _encode(
    video_path: Path, output_path: Path, target: LoudnessTarget,
    measured: dict[str, str], tp_ceiling: float, cache_dir: Path,
) -> bool:
    """Pass 2 (cached): linear normalization against the pass-1 measurement."""
    second_pass = replace(target, true_peak=tp_ceiling).chain(
        f":measured_I={measured['input_i']}"
        f":measured_TP={measured['input_tp']}"
        f":measured_LRA={measured['input_lra']}"
        f":measured_thresh={measured['input_thresh']}"
        f":offset={measured['target_offset']}"
        ":linear=true"
    )
    args = [
        ffmpeg_bin(), "-y",
        "-i", str(video_path),
        "-af", second_pass,
        # loudnorm resamples to 192 kHz internally; pin a delivery rate.
        "-ar", "48000",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        str(output_path),
    ]
    return cached_run(
        args,
        inputs=[video_path],
        output=output_path,
        cache_dir=cache_dir,
        cache_key=f"loudnorm-{output_path.stem}",
    )


def loudnorm(
    *,
    video_path: Path,
    output_path: Path,
    target: LoudnessTarget = LoudnessTarget(),
) -> Path:
    """Normalize the audio of ``video_path`` to ``target``, true peak verified
    on the encoded output."""
    if not video_path.is_file():
        raise RuntimeError(f"video not found: {video_path}")
    _require_audio(video_path)
    cache_dir = output_path.parent / ".cache"
    measurement_path = cache_dir / f"loudnorm-{output_path.stem}.json"
    measured, tp_ceiling = _measure(video_path, target, measurement_path)

    if float(measured["input_i"]) == float("-inf"):
        # Digital silence (e.g. a --dry-run voiceover): nothing to normalize,
        # and loudnorm rejects measured_I=-inf. Pass the file through.
        cached_run(
            [ffmpeg_bin(), "-y", "-i", str(video_path), "-c", "copy", str(output_path)],
            inputs=[video_path],
            output=output_path,
            cache_dir=cache_dir,
            cache_key=f"loudnorm-{output_path.stem}",
        )
        return output_path

    executed = _encode(video_path, output_path, target, measured, tp_ceiling, cache_dir)
    for _ in range(MAX_TP_CORRECTIONS):
        if not executed:
            break
        _, encoded_tp = measure_loudness(output_path)
        overshoot = encoded_tp - target.true_peak
        if overshoot <= TP_TOLERANCE:
            break
        tp_ceiling = round(tp_ceiling - overshoot - TP_TOLERANCE, 2)
        key = hash_inputs([video_path], extra=target.chain())
        _save_measurement(measurement_path, key, measured, tp_ceiling)
        executed = _encode(video_path, output_path, target, measured, tp_ceiling, cache_dir)
    return output_path
