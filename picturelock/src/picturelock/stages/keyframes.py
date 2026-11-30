from __future__ import annotations

from picturelock.context import Keyframe, PipelineContext
from picturelock.detectors import get_detector
from picturelock.stages._base import Stage


class KeyframesStage(Stage):
    name = "keyframes"

    def run(self, ctx: PipelineContext) -> PipelineContext:
        if not ctx.clips:
            raise RuntimeError("keyframes: no clips in context (run discover first)")

        detector = get_detector(ctx.detector, ctx.scene_threshold)
        ctx.keyframes_dir.mkdir(parents=True, exist_ok=True)

        cumulative = 0.0
        for index, clip in enumerate(ctx.clips, start=1):
            prefix = f"{index:02d}_{clip.label}"
            extracted = detector.extract(
                clip_path=clip.path,
                clip_duration=clip.duration,
                output_dir=ctx.keyframes_dir,
                prefix=prefix,
            )
            for ts_in_clip, image_path in extracted:
                ctx.keyframes.append(Keyframe(
                    clip_label=clip.label,
                    clip_index=index,
                    timestamp_in_clip=ts_in_clip,
                    timestamp_global=cumulative + ts_in_clip,
                    image_path=image_path,
                ))
            cumulative += clip.duration

        ctx.log_lines.append(
            f"keyframes ({ctx.detector}) → {len(ctx.keyframes)} image(s)"
        )
        return ctx
