from __future__ import annotations

from pathlib import Path

from picturelock.detectors._base import KeyframeDetector
from picturelock.ffmpeg_runner import ffmpeg_bin, run


class FixedIntervalDetector(KeyframeDetector):
    name = "fixed_interval"

    def __init__(self, interval_seconds: float = 5.0) -> None:
        self.interval_seconds = interval_seconds

    def extract(
        self,
        *,
        clip_path: Path,
        clip_duration: float,
        output_dir: Path,
        prefix: str,
    ) -> list[tuple[float, Path]]:
        output_dir.mkdir(parents=True, exist_ok=True)

        timestamps: list[float] = []
        t = 0.0
        while t < clip_duration:
            timestamps.append(t)
            t += self.interval_seconds

        results: list[tuple[float, Path]] = []
        for i, stamp in enumerate(timestamps, start=1):
            out = output_dir / f"{prefix}_{i:04d}.png"
            args = [
                ffmpeg_bin(),
                "-y",
                "-ss", f"{stamp:.3f}",
                "-i", str(clip_path),
                "-frames:v", "1",
                str(out),
            ]
            run(args)
            results.append((stamp, out))
        return results
