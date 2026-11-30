from __future__ import annotations

from picturelock.context import PipelineContext
from picturelock.ffmpeg_runner import (
    cached_run,
    ffmpeg_bin,
    probe_video,
    streams_uniform,
)
from picturelock.stages._base import Stage

TARGET_FPS = 30


class ConcatStage(Stage):
    """Concatenate every input clip into one trimmed.mp4.

    Strategy:
      - If every input has identical video stream params (w, h, fps, pix_fmt),
        use the cheap concat demuxer with -c copy (no re-encode, ~instant).
      - If inputs differ (Game Bar tends to capture different window sizes
        across recording sessions), fall back to filter_complex with
        scale+pad+fps normalization, then re-encode with libx264. The target
        geometry is the FIRST clip's (sort order = the project's framing), so a
        vertical project stays vertical instead of being boxed into 1920x1080.
      - With ``ctx.transition`` set, clips are always normalized and joined by
        an xfade chain. The timeline does NOT shrink: every clip but the last
        is padded by the transition length with its own frozen last frame, and
        the xfade eats exactly that padding — each clip still STARTS at its
        original cumulative offset, so cut_log and script timestamps hold.

    The expensive path is the safe default for "I grabbed two clips back-to-back
    and the second one ended up at a different window size."
    """

    name = "concat"

    def run(self, ctx: PipelineContext) -> PipelineContext:
        if not ctx.clips:
            raise RuntimeError("concat: no clips in context (run discover first)")

        ctx.output_dir.mkdir(parents=True, exist_ok=True)
        output = ctx.output_dir / "trimmed.mp4"
        clip_paths = [clip.path for clip in ctx.clips]

        if not ctx.transition and streams_uniform(clip_paths):
            executed = self._concat_copy(ctx, clip_paths, output)
            mode = "stream-copy"
        else:
            first = probe_video(clip_paths[0])
            width, height = first["width"] // 2 * 2, first["height"] // 2 * 2
            executed = self._concat_normalize(ctx, clip_paths, output, width, height)
            mode = f"normalized to {width}x{height}"
            if ctx.transition and len(clip_paths) > 1:
                mode += f", {ctx.transition} {ctx.transition_seconds}s transitions"

        ctx.concat_output = output
        ctx.log_lines.append(
            f"concat -> {output.name} ({'rebuilt' if executed else 'cached'}, {mode})"
        )
        return ctx

    def _concat_copy(
        self,
        ctx: PipelineContext,
        clip_paths: list,
        output,
    ) -> bool:
        list_path = ctx.cache_dir / "concat_list.txt"
        list_path.parent.mkdir(parents=True, exist_ok=True)
        lines = [f"file '{p.resolve().as_posix()}'" for p in clip_paths]
        new_content = "\n".join(lines) + "\n"
        if not list_path.exists() or list_path.read_text(encoding="utf-8") != new_content:
            list_path.write_text(new_content, encoding="utf-8")

        args = [
            ffmpeg_bin(),
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_path),
            "-c", "copy",
            str(output),
        ]
        return cached_run(
            args,
            inputs=clip_paths,
            output=output,
            cache_dir=ctx.cache_dir,
            # One sentinel for both modes: the args are part of the hash, so
            # switching copy <-> normalize/transition always invalidates.
            cache_key="concat",
        )

    def _concat_normalize(
        self,
        ctx: PipelineContext,
        clip_paths: list,
        output,
        width: int,
        height: int,
    ) -> bool:
        """Scale + pad each input to width x height, normalize
        fps, then concat via filter_complex. Audio is concatenated too (silent
        recordings carry an empty audio track Game Bar still emits)."""
        inputs: list[str] = []
        for p in clip_paths:
            inputs.extend(["-i", str(p)])

        filter_parts: list[str] = []
        video_labels: list[str] = []
        xfade = bool(ctx.transition) and len(clip_paths) > 1
        d = ctx.transition_seconds
        last = len(clip_paths) - 1
        for i in range(len(clip_paths)):
            v_label = f"v{i}"
            # Every segment is forced to EXACTLY its timeline length: clip.duration
            # is the container duration (cut_log, keyframes and the script all
            # count on it), which exceeds the video stream when a recording's
            # audio outlasts its picture. Without this, xfade offsets overshot
            # the real video and whole clips were silently dropped. Clone-pad
            # then trim; clips k < last also carry the transition's tail.
            seg = ctx.clips[i].duration + (d if xfade and i < last else 0.0)
            # Trim by FRAME COUNT, not by a rounded duration: `trim=duration=4.167`
            # keeps the frame at pts 4.1667, so every clip whose length rounds UP
            # (5 beats at 72 BPM = 125 frames) gained a frame and cuts drifted off
            # the music grid.
            frames = round(seg * TARGET_FPS)
            filter_parts.append(
                f"[{i}:v]scale={width}:{height}:"
                f"force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,"
                # xfade needs identical format + timebase on both inputs.
                f"setsar=1,fps={TARGET_FPS},format=yuv420p,settb=AVTB,"
                f"tpad=stop_mode=clone:stop_duration={seg:.3f},"
                f"trim=end_frame={frames},setpts=PTS-STARTPTS[{v_label}]"
            )
            video_labels.append(f"[{v_label}]")
        if xfade:
            # offset_k = original start of clip k; the padded tail of clip k-1
            # covers the transition, so the joined length == sum of durations.
            prev, offset = "[v0]", 0.0
            for k in range(1, len(clip_paths)):
                offset += ctx.clips[k - 1].duration
                out = "[vout]" if k == last else f"[x{k}]"
                filter_parts.append(
                    f"{prev}[v{k}]xfade=transition={ctx.transition}:"
                    f"duration={d}:offset={offset:.3f}{out}"
                )
                prev = out
        else:
            filter_parts.append(
                f"{''.join(video_labels)}concat=n={len(clip_paths)}:v=1:a=0[vout]"
            )
        filter_complex = ";".join(filter_parts)

        args = [
            ffmpeg_bin(),
            "-y",
            *inputs,
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-an",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-preset", "fast",
            "-crf", "23",
            str(output),
        ]
        return cached_run(
            args,
            inputs=clip_paths,
            output=output,
            cache_dir=ctx.cache_dir,
            # One sentinel for both modes: the args are part of the hash, so
            # switching copy <-> normalize/transition always invalidates.
            cache_key="concat",
        )
