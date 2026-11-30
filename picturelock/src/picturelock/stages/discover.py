from __future__ import annotations

from picturelock.context import Clip, PipelineContext
from picturelock.ffmpeg_runner import probe_duration
from picturelock.stages._base import Stage


class DiscoverStage(Stage):
    name = "discover"

    def run(self, ctx: PipelineContext) -> PipelineContext:
        if not ctx.input_dir.is_dir():
            raise RuntimeError(f"input_dir is not a directory: {ctx.input_dir}")

        # Accept the autorecorder's native .mov alongside .mp4 — the sibling tool
        # emits QuickTime .mov via AVFoundation, and forcing a manual transcode
        # before picturelock can see a clip is the friction this removes.
        video_suffixes = {".mp4", ".mov", ".m4v", ".webm"}
        clips = sorted(
            p for p in ctx.input_dir.iterdir() if p.suffix.lower() in video_suffixes
        )
        if not clips:
            raise RuntimeError(
                f"no video clips ({', '.join(sorted(video_suffixes))}) found in {ctx.input_dir}"
            )

        ctx.clips = [Clip.from_path(p, probe_duration(p)) for p in clips]
        ctx.log_lines.append(f"discovered {len(ctx.clips)} clip(s)")
        for clip in ctx.clips:
            ctx.log_lines.append(f"  {clip.label}: {clip.duration:.2f}s")
        return ctx
