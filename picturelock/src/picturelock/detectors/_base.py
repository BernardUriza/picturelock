from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class KeyframeDetector(ABC):
    name: str = ""

    @abstractmethod
    def extract(
        self,
        *,
        clip_path: Path,
        clip_duration: float,
        output_dir: Path,
        prefix: str,
    ) -> list[tuple[float, Path]]:
        """Return list of (timestamp_in_clip_seconds, image_path)."""
