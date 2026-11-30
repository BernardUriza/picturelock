from __future__ import annotations

from rich.console import Console

from picturelock.context import PipelineContext
from picturelock.stages._base import Stage

console = Console()


class Pipeline:
    def __init__(self, stages: list[Stage]):
        self.stages = stages

    def run(
        self,
        ctx: PipelineContext,
        *,
        from_stage: str | None = None,
        to_stage: str | None = None,
    ) -> PipelineContext:
        active = from_stage is None
        for stage in self.stages:
            if not active and stage.name == from_stage:
                active = True
            if not active:
                console.print(f"[dim]-> skip {stage.name}[/dim]")
                continue
            console.print(f"[bold cyan]-> {stage.name}[/bold cyan]")
            ctx = stage.run(ctx)
            if to_stage is not None and stage.name == to_stage:
                break
        return ctx

    @classmethod
    def default(cls) -> Pipeline:
        # ZoomStage runs after concat (it needs trimmed.mp4) and before script
        # (ScriptStage reads ctx.zoom_config to surface beat labels as voiceover
        # cues). It writes trimmed_zoomed.mp4 alongside the untouched master;
        # KeyframesStage still samples trimmed.mp4, not the zoomed cut. Without a
        # zoom_beats.yaml the stage is a no-op skip, so this order is safe for
        # the existing workflow.
        from picturelock.stages import (
            ConcatStage,
            DiscoverStage,
            KeyframesStage,
            ScriptStage,
            ZoomStage,
        )
        return cls([
            DiscoverStage(),
            ConcatStage(),
            ZoomStage(),
            KeyframesStage(),
            ScriptStage(),
        ])
