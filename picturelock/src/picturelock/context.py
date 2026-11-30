from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Forward-only — keeps PipelineContext free of an import cycle with the
    # zoom_config module while still typing the optional ZoomStage outputs.
    from picturelock.zoom_config import ZoomConfig


@dataclass
class Clip:
    path: Path
    duration: float
    label: str

    @classmethod
    def from_path(cls, path: Path, duration: float) -> Clip:
        return cls(path=path, duration=duration, label=path.stem)


@dataclass
class Keyframe:
    clip_label: str
    clip_index: int
    timestamp_in_clip: float
    timestamp_global: float
    image_path: Path


@dataclass
class PipelineContext:
    input_dir: Path
    output_dir: Path
    detector: str = "scene_change"
    # Optional xfade between clips (e.g. "fade", "smoothleft"); None = hard cuts.
    transition: str | None = None
    transition_seconds: float = 0.3
    scene_threshold: float = 0.4
    clips: list[Clip] = field(default_factory=list)
    keyframes: list[Keyframe] = field(default_factory=list)
    concat_output: Path | None = None
    zoom_output: Path | None = None
    zoom_config: "ZoomConfig | None" = None
    log_lines: list[str] = field(default_factory=list)

    @property
    def total_duration(self) -> float:
        return sum(c.duration for c in self.clips)

    @property
    def keyframes_dir(self) -> Path:
        return self.output_dir / "keyframes"

    @property
    def cut_log_path(self) -> Path:
        return self.output_dir / "cut_log.txt"

    @property
    def script_path(self) -> Path:
        return self.output_dir / "voiceover_script.md"

    @property
    def cache_dir(self) -> Path:
        return self.output_dir / ".cache"
