from __future__ import annotations

from pathlib import Path

from picturelock.detectors._base import KeyframeDetector
from picturelock.ffmpeg_runner import ffmpeg_bin, run


class SceneChangeDetector(KeyframeDetector):
    name = "scene_change"

    def __init__(self, threshold: float = 0.4) -> None:
        self.threshold = threshold

    def extract(
        self,
        *,
        clip_path: Path,
        clip_duration: float,
        output_dir: Path,
        prefix: str,
    ) -> list[tuple[float, Path]]:
        output_dir.mkdir(parents=True, exist_ok=True)

        args = [
            ffmpeg_bin(),
            "-y",
            "-i", str(clip_path),
            "-vf", f"select='gt(scene,{self.threshold})',showinfo",
            "-vsync", "vfr",
            "-frame_pts", "1",
            str(output_dir / f"{prefix}_%04d.png"),
        ]

        result = run(args, check=False)
        produced = sorted(output_dir.glob(f"{prefix}_*.png"))

        if not produced:
            return self._fallback_first_frame(
                clip_path=clip_path,
                output_dir=output_dir,
                prefix=prefix,
            )

        timestamps = self._parse_timestamps(result.stderr, clip_duration)
        if len(timestamps) < len(produced):
            timestamps += [0.0] * (len(produced) - len(timestamps))
        return list(zip(timestamps, produced, strict=False))

    def _fallback_first_frame(
        self,
        *,
        clip_path: Path,
        output_dir: Path,
        prefix: str,
    ) -> list[tuple[float, Path]]:
        out = output_dir / f"{prefix}_0001.png"
        args = [
            ffmpeg_bin(),
            "-y",
            "-i", str(clip_path),
            "-frames:v", "1",
            str(out),
        ]
        run(args)
        return [(0.0, out)]

    @staticmethod
    def _parse_timestamps(stderr: str, clip_duration: float) -> list[float]:
        stamps: list[float] = []
        for line in stderr.splitlines():
            if "showinfo" in line and "pts_time:" in line:
                idx = line.find("pts_time:")
                tail = line[idx + len("pts_time:"):]
                token = tail.split()[0]
                try:
                    value = float(token)
                except ValueError:
                    continue
                if 0 <= value <= clip_duration + 1:
                    stamps.append(value)
        return stamps
