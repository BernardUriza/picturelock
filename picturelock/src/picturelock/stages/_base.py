from __future__ import annotations

from abc import ABC, abstractmethod

from picturelock.context import PipelineContext


class Stage(ABC):
    name: str = ""

    @abstractmethod
    def run(self, ctx: PipelineContext) -> PipelineContext: ...
