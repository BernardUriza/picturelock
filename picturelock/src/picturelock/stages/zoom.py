"""ZoomStage — apply smooth punch-in zooms to the concatenated video.

Runs after ConcatStage. Reads ``zoom_beats.yaml`` (output_dir first, then
input_dir). If neither has it, this stage is a no-op — picturelock pipelines
without zoom remain unaffected. If the YAML is present, produces
``trimmed_zoomed.mp4`` alongside the existing ``trimmed.mp4`` master, which
stays untouched (the picture-locked / vo-able original is preserved by
contract — never modified in-place).

The filter graph is built by :func:`picturelock.zoom_filter.build_zoom_filter`;
this stage owns the I/O, validation, and ffmpeg invocation only.
"""

from __future__ import annotations

from pathlib import Path

from picturelock.context import PipelineContext
from picturelock.ffmpeg_runner import cached_run, ffmpeg_bin, probe_video
from picturelock.stages._base import Stage
from picturelock.zoom_config import (
    ZoomConfigError,
    load_zoom_config,
    validate_targets_in_frame,
)
from picturelock.zoom_filter import build_zoom_filter, zoom_encode_args


class ZoomStage(Stage):
    """Optional Stage: apply punch-in zooms per ``zoom_beats.yaml``.

    Skip behavior is the safe default — without a YAML, every existing
    picturelock workflow keeps producing the same outputs it always did.
    """

    name = "zoom"

    def run(self, ctx: PipelineContext) -> PipelineContext:
        yaml_path = _locate_yaml(ctx)
        if yaml_path is None:
            ctx.log_lines.append("zoom -> skipped (no zoom_beats.yaml found)")
            return ctx

        if ctx.concat_output is None or not ctx.concat_output.exists():
            raise RuntimeError(
                "zoom: input trimmed.mp4 is missing — run concat first"
            )

        try:
            config = load_zoom_config(yaml_path)
        except ZoomConfigError as exc:
            raise RuntimeError(f"zoom: {exc}") from exc

        input_path = ctx.concat_output
        probe = probe_video(input_path)
        width = config.input_width or probe["width"]
        height = config.input_height or probe["height"]

        # Re-validate now that we know the actual frame size — the YAML may
        # have omitted input_width/input_height, in which case cx/cy bounds
        # weren't checked at load time.
        try:
            validate_targets_in_frame(config.beats, width, height)
        except ZoomConfigError as exc:
            raise RuntimeError(
                f"zoom: {exc} (probed from {input_path.name})"
            ) from exc

        # Stash so ScriptStage can surface labels as voiceover cues without
        # re-reading the YAML.
        ctx.zoom_config = config

        filter_chain = build_zoom_filter(config.beats, width=width, height=height)
        filter_script = ctx.cache_dir / "zoom_filter.txt"
        filter_script.parent.mkdir(parents=True, exist_ok=True)
        filter_script.write_text(filter_chain, encoding="utf-8")

        output = ctx.output_dir / "trimmed_zoomed.mp4"
        args = zoom_encode_args(ffmpeg_bin(), input_path, filter_script, output)
        executed = cached_run(
            args,
            inputs=[input_path, yaml_path],
            output=output,
            cache_dir=ctx.cache_dir,
            cache_key="zoom-v1",
        )

        ctx.zoom_output = output
        ctx.log_lines.append(
            f"zoom -> {output.name} ({'rebuilt' if executed else 'cached'}, "
            f"{len(config.beats)} beat(s))"
        )
        return ctx


def _locate_yaml(ctx: PipelineContext) -> Path | None:
    """Return the path to ``zoom_beats.yaml`` if present, else ``None``.

    Lookup order: ``output_dir/zoom_beats.yaml`` first (the user has been
    iterating on it next to the build), then ``input_dir/zoom_beats.yaml``
    (the user keeps it with the recordings).
    """
    for candidate in (
        ctx.output_dir / "zoom_beats.yaml",
        ctx.input_dir / "zoom_beats.yaml",
    ):
        if candidate.exists():
            return candidate
    return None
