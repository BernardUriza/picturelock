"""SRT parsing + combining utilities.

Used by assemble to merge per-clip SRTs into a single demo SRT with timestamps
offset to the concatenated timeline (accounting for crossfade overlap).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from picturelock.ffmpeg_runner import probe_duration


@dataclass
class SrtEntry:
    start: float  # seconds
    end: float    # seconds
    text: str


_TIMESTAMP_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)


def _parse_timestamp(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _format_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0
    total_ms = int(round(seconds * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_srt(srt_path: Path) -> list[SrtEntry]:
    """Minimal SRT parser. Handles standard `index / timestamp --> timestamp /
    text / blank-line` blocks. Tolerant of trailing whitespace and CRLFs.
    """
    if not srt_path.is_file():
        return []
    text = srt_path.read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\r?\n\r?\n", text.strip())
    entries: list[SrtEntry] = []
    for block in blocks:
        lines = [ln.rstrip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        # Skip the numeric index if present (lines[0] is digits)
        idx = 1 if lines[0].strip().isdigit() else 0
        m = _TIMESTAMP_RE.search(lines[idx])
        if not m:
            continue
        start = _parse_timestamp(m.group(1), m.group(2), m.group(3), m.group(4))
        end = _parse_timestamp(m.group(5), m.group(6), m.group(7), m.group(8))
        body = "\n".join(lines[idx + 1:]).strip()
        if not body:
            continue
        entries.append(SrtEntry(start=start, end=end, text=body))
    return entries


def write_srt(entries: Sequence[SrtEntry], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for i, entry in enumerate(entries, start=1):
        lines.append(str(i))
        lines.append(
            f"{_format_timestamp(entry.start)} --> {_format_timestamp(entry.end)}"
        )
        lines.append(entry.text)
        lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def combine_srts_for_concat(
    *,
    video_paths: Sequence[Path],
    output_path: Path,
    crossfade_seconds: float = 0.5,
) -> Path:
    """For each video, look for a sibling .srt and merge them into one SRT
    aligned to the concatenated timeline (with crossfade overlap accounted for).

    Offset for clip i = sum(duration_j for j < i) - crossfade * i

    Returns the path to the combined SRT. Missing SRTs are silently skipped.
    """
    cumulative_offset = 0.0
    combined: list[SrtEntry] = []

    for i, video in enumerate(video_paths):
        if i > 0:
            # subsequent clips start crossfade earlier than their predecessor's end
            cumulative_offset -= crossfade_seconds

        srt_path = video.with_suffix(".srt")
        entries = parse_srt(srt_path)
        for e in entries:
            combined.append(SrtEntry(
                start=e.start + cumulative_offset,
                end=e.end + cumulative_offset,
                text=e.text,
            ))

        cumulative_offset += probe_duration(video)

    if not combined:
        raise RuntimeError(
            "no SRT entries found for any input video. "
            "Run picturelock mix-audio (which emits .srt sidecars) first."
        )

    return write_srt(combined, output_path)
