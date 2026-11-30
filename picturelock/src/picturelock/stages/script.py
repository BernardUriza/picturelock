from __future__ import annotations

import re
from pathlib import Path

from picturelock.context import PipelineContext
from picturelock.stages._base import Stage

_TODO_PLACEHOLDER = "> _TODO: narration for this segment._"
_VO_HEADER_RE = re.compile(
    r"^##\s+Segment\s+\d+\s*[·•°\.]\s*`(?P<label>[^`]+)`",
    re.MULTILINE,
)
_VO_BLOCK_RE = re.compile(
    r"\*\*Voiceover \(write here\):\*\*\s*\n+(?P<body>.+?)(?=\n---\s*$|\n##\s+Segment|\Z)",
    re.DOTALL | re.MULTILINE,
)


def _format_time(seconds: float) -> str:
    total = int(round(seconds))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


class ScriptStage(Stage):
    name = "script"

    def run(self, ctx: PipelineContext) -> PipelineContext:
        ctx.output_dir.mkdir(parents=True, exist_ok=True)
        existing = self._read_existing_narration(ctx.script_path)
        self._write_cut_log(ctx)
        self._write_voiceover_script(ctx, existing)
        preserved = sum(1 for label in existing if label in {c.label for c in ctx.clips})
        ctx.log_lines.append(
            f"script -> {ctx.cut_log_path.name}, {ctx.script_path.name} "
            f"(preserved {preserved} narration block(s))"
        )
        return ctx

    @staticmethod
    def _read_existing_narration(script_path: Path) -> dict[str, str]:
        if not script_path.exists():
            return {}
        text = script_path.read_text(encoding="utf-8")
        sections = re.split(r"^---\s*$", text, flags=re.MULTILINE)
        narrations: dict[str, str] = {}
        for section in sections:
            header = _VO_HEADER_RE.search(section)
            if not header:
                continue
            label = header.group("label")
            body = _VO_BLOCK_RE.search(section)
            if not body:
                continue
            text_block = body.group("body").strip()
            if not text_block or "TODO: narration" in text_block:
                continue
            narrations[label] = text_block
        return narrations

    def _write_cut_log(self, ctx: PipelineContext) -> None:
        lines: list[str] = []
        lines.append("# picturelock cut log")
        lines.append(f"# total duration: {_format_time(ctx.total_duration)}")
        lines.append(f"# clips: {len(ctx.clips)}")
        lines.append(f"# keyframes: {len(ctx.keyframes)}")
        lines.append("")
        lines.append("## SEGMENTS")
        lines.append(f"{'#':>3}  {'start':>6}  {'end':>6}  {'dur':>6}  label")
        cumulative = 0.0
        for i, clip in enumerate(ctx.clips, start=1):
            start = cumulative
            end = cumulative + clip.duration
            lines.append(
                f"{i:>3}  {_format_time(start):>6}  {_format_time(end):>6}  "
                f"{_format_time(clip.duration):>6}  {clip.label}"
            )
            cumulative = end

        if ctx.keyframes:
            lines.append("")
            lines.append("## KEYFRAMES (global timestamp -> file)")
            for kf in ctx.keyframes:
                rel = kf.image_path.name
                lines.append(
                    f"  [{_format_time(kf.timestamp_global)}]  {rel}  "
                    f"(clip {kf.clip_index} @ {_format_time(kf.timestamp_in_clip)})"
                )
        ctx.cut_log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _write_voiceover_script(
        self,
        ctx: PipelineContext,
        existing: dict[str, str],
    ) -> None:
        lines: list[str] = []
        lines.append("# Voiceover Script")
        lines.append("")
        lines.append(
            f"Total runtime: **{_format_time(ctx.total_duration)}** | "
            f"{len(ctx.clips)} segments | {len(ctx.keyframes)} keyframes"
        )
        lines.append("")
        lines.append(
            "Read each section while the matching segment plays. "
            "Pace yourself to fit inside the listed duration; if you run long, "
            "either trim words or re-record the clip a few seconds longer."
        )
        lines.append("")
        lines.append(
            "_Editing this file is safe: re-running picturelock preserves any "
            "narration block that is not the TODO placeholder, matching by "
            "segment label (the clip filename without extension)._"
        )
        lines.append("")

        cumulative = 0.0
        for i, clip in enumerate(ctx.clips, start=1):
            start = cumulative
            end = cumulative + clip.duration
            lines.append("---")
            lines.append("")
            lines.append(
                f"## Segment {i:02d} . `{clip.label}` "
                f"`[{_format_time(start)} - {_format_time(end)}]` "
                f"(duration: {_format_time(clip.duration)})"
            )
            lines.append("")

            clip_keyframes = [kf for kf in ctx.keyframes if kf.clip_index == i]
            if clip_keyframes:
                lines.append("**Keyframes (visual cues):**")
                for kf in clip_keyframes:
                    rel = kf.image_path.relative_to(ctx.output_dir).as_posix()
                    lines.append(
                        f"- `[{_format_time(kf.timestamp_global)}]` `{rel}`"
                    )
                lines.append("")

            # Zoom cues for this segment. Each beat sits on the global timeline
            # (cumulative across clips); we list every beat that overlaps the
            # current segment so the narrator knows when the camera is going to
            # punch in and what the on-screen focus is.
            if ctx.zoom_config is not None:
                overlapping = [
                    b for b in ctx.zoom_config.beats
                    if b.t1 > start and b.t0 < end
                ]
                if overlapping:
                    lines.append("**Zoom cues (visual focus):**")
                    for b in overlapping:
                        label = f" — _{b.label}_" if b.label else ""
                        lines.append(
                            f"- `[{_format_time(b.t0)} - {_format_time(b.t1)}]` "
                            f"zoom {b.zoom:.2f}× → ({int(b.cx)}, {int(b.cy)}){label}"
                        )
                    lines.append("")

            lines.append("**Voiceover (write here):**")
            lines.append("")
            narration = existing.get(clip.label, _TODO_PLACEHOLDER)
            lines.append(narration)
            lines.append("")
            cumulative = end

        ctx.script_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
